/*
 * leg_ik.h — 单腿 3-DOF 解析解 IK / FK 模块(纯函数,无运行时状态)
 *
 * 任务:LF-FW-1(`shared/plan-leg-lf-v2.md`)
 * 锚点:
 *   - 几何 / clamp     → mechanical/specs/leg-geometry.yaml v2.1
 *   - 算法约定         → firmware/algo/ik_3dof.py §0(干净约定:φ_femur=hip_pitch_servo,front-branch)
 *   - 运行时集成       → firmware/src/leg_ik_runtime.c(jerk-limit / CAN 在 runtime 一层做)
 *   - 共享常量         → firmware/src/joint_limits.h(本模块 include 复用,不重复定义)
 *
 * 设计目标:
 *   1. 纯解析解,目标 MCU 单腿求解 < 20µs。
 *   2. 无 malloc / 无运行时状态 / 不抛异常。
 *   3. 输入越界自动 clamp 到工作空间边界并返回 status,杜绝 NaN/Inf。
 *   4. 奇异点(矢状面 2-link 雅可比 σ_min < 阈值)提前截断。
 *   5. 输入校验 isfinite,任何 NaN/Inf 立即返回 INVALID_INPUT。
 *
 * 不做的事(由 leg_ik_runtime.c 负责):
 *   - jerk-limit 单步缩放
 *   - 三级降级(L1/L2/L3)
 *   - DLS 兜底(LF-FW-4)
 *   - CAN 帧打包
 *
 * 坐标系(腿坐标系):
 *   原点 = hip_abduction 旋转中心
 *   +X = 前,+Y = 下,+Z = 右(右手系)
 *
 * 关节角约定(与 ik_3dof.py 一致):
 *   theta_hip_deg   (= hip_abduction)  绕 +X,正向 = 腿向 +Z 外摆,clamp ±25°
 *   theta_thigh_deg (= hip_pitch)      局部矢状面内 femur 与 +X 的夹角
 *                                       0°  ⇔ femur 沿 +X
 *                                       90° ⇔ femur 沿 +Y(竖直,中位附近)
 *                                       clamp [60, 120]
 *   theta_knee_deg  (= knee)           tibia 相对 femur 的转角
 *                                       0°  ⇔ tibia 与 femur 共线(完全伸直,几何奇异)
 *                                       clamp [5, 88](下限即奇异点截断)
 */
#ifndef ROBOT_DOG_FW_LEG_IK_H
#define ROBOT_DOG_FW_LEG_IK_H

#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif


/* ════════════════════════════════════════════════════════════
 * 1. 状态码
 * ════════════════════════════════════════════════════════════
 * 严重度:OK < CLAMPED < PROJECTED < SINGULAR < INVALID_INPUT < INTERNAL_ERROR
 * 多个条件命中时取最严重,详细标志见 leg_ik_result_t.flags。
 */
typedef enum {
    LEG_IK_OK             = 0,    /* 解算正常,目标在工作空间内,关节角未越限 */
    LEG_IK_CLAMPED        = 1,    /* 关节角(任一)越 clamp 限,已截断到限位 */
    LEG_IK_PROJECTED      = 2,    /* 目标越工作空间(超外径或进死区),已投影到边界 */
    LEG_IK_SINGULAR       = 3,    /* σ_min < 阈值,膝盖接近奇异;角度已截断 */
    LEG_IK_INVALID_INPUT  = 4,    /* 输入含 NaN / Inf */
    LEG_IK_INTERNAL_ERROR = 5,    /* 不可达分支(理论上 acos/atan2 域错) */
} leg_ik_status_t;


/* ════════════════════════════════════════════════════════════
 * 2. flags 位段(可同时存在多个)
 * ════════════════════════════════════════════════════════════ */
#define LEG_IK_FLAG_NONE                  0u
#define LEG_IK_FLAG_HIP_CLAMPED           (1u << 0)   /* hip_abduction 越 clamp */
#define LEG_IK_FLAG_THIGH_CLAMPED         (1u << 1)   /* hip_pitch     越 clamp */
#define LEG_IK_FLAG_KNEE_CLAMPED          (1u << 2)   /* knee          越 clamp */
#define LEG_IK_FLAG_WORKSPACE_OUTER       (1u << 3)   /* 超外径,已投影 */
#define LEG_IK_FLAG_WORKSPACE_INNER       (1u << 4)   /* 进死区,已投影 */
#define LEG_IK_FLAG_NEAR_SINGULARITY      (1u << 5)   /* σ_min < 阈值 */


/* ════════════════════════════════════════════════════════════
 * 3. 配置常量(可被 -D 覆盖,默认对齐 leg-geometry.yaml v2.1)
 * ════════════════════════════════════════════════════════════
 * 注:这些常量与 firmware/src/joint_limits.h 重复定义会导致改一处忘改另一处。
 *     本模块若编译进 firmware 主控应直接 include joint_limits.h 复用;
 *     这里给独立可编译的默认值,方便单元测试 host-side 跑。
 */

#ifndef LEG_IK_USE_JOINT_LIMITS_H
/* 几何长度(mm)— leg-geometry.yaml v2.1 §1 */
#  ifndef LEG_IK_LEN_FEMUR_MM
#    define LEG_IK_LEN_FEMUR_MM            80.0f
#  endif
#  ifndef LEG_IK_LEN_TIBIA_MM
#    define LEG_IK_LEN_TIBIA_MM            70.0f
#  endif
#  ifndef LEG_IK_OFFSET_ABD_TO_PITCH_MM
#    define LEG_IK_OFFSET_ABD_TO_PITCH_MM   0.0f      /* v2 共轴假设(hip_abductor.length=25 走 -Z 方向,不在 IK 主链上) */
#  endif

/* 关节 clamp(deg)— leg-geometry.yaml v2.1 §3 */
#  ifndef LEG_IK_HIP_MIN_DEG
#    define LEG_IK_HIP_MIN_DEG             (-20.0f)   /* hip_abduction 软限,v2 spec ±20 */
#  endif
#  ifndef LEG_IK_HIP_MAX_DEG
#    define LEG_IK_HIP_MAX_DEG             ( 20.0f)
#  endif
#  ifndef LEG_IK_THIGH_MIN_DEG
#    define LEG_IK_THIGH_MIN_DEG           60.0f      /* hip_pitch 用 ik_3dof.py 干净约定 — 站立 90 中位 */
#  endif
#  ifndef LEG_IK_THIGH_MAX_DEG
#    define LEG_IK_THIGH_MAX_DEG           120.0f
#  endif
#  ifndef LEG_IK_KNEE_MIN_DEG
#    define LEG_IK_KNEE_MIN_DEG            5.0f       /* knee 下限 5° = 奇异点截断 */
#  endif
#  ifndef LEG_IK_KNEE_MAX_DEG
#    define LEG_IK_KNEE_MAX_DEG            88.0f
#  endif
#endif /* !LEG_IK_USE_JOINT_LIMITS_H */

/* 工作空间(矢状面投影后,不依赖 abd) */
#define LEG_IK_OUTER_RADIUS_MM   (LEG_IK_LEN_FEMUR_MM + LEG_IK_LEN_TIBIA_MM)   /* 150 */
#define LEG_IK_INNER_RADIUS_MM   ((LEG_IK_LEN_FEMUR_MM > LEG_IK_LEN_TIBIA_MM)  \
                                  ? (LEG_IK_LEN_FEMUR_MM - LEG_IK_LEN_TIBIA_MM) \
                                  : (LEG_IK_LEN_TIBIA_MM - LEG_IK_LEN_FEMUR_MM)) /* 10 */
#define LEG_IK_WORKSPACE_EPS_MM  0.5f

/* 奇异点阈值(σ_min,单位 mm/rad) */
#ifndef LEG_IK_SIGMA_MIN_THRESHOLD_MM_PER_RAD
#  define LEG_IK_SIGMA_MIN_THRESHOLD_MM_PER_RAD  5.0f   /* 与 joint_limits.h IK_SIGMA_ENTER_MM_PER_RAD 对齐 */
#endif


/* ════════════════════════════════════════════════════════════
 * 4. 结果结构
 * ════════════════════════════════════════════════════════════ */
typedef struct {
    float            theta_hip_deg;          /* hip_abduction(绕 +X)*/
    float            theta_thigh_deg;        /* hip_pitch(局部矢状面)*/
    float            theta_knee_deg;         /* knee(局部矢状面)*/
    leg_ik_status_t  status;
    uint32_t         flags;                  /* LEG_IK_FLAG_* 位段组合 */
    float            residual_mm;            /* FK 反算后到原始 (x,y,z) 的欧式残差 */
    float            sigma_min_mm_per_rad;   /* 矢状面 2-link 雅可比最小奇异值 */
} leg_ik_result_t;


/* ════════════════════════════════════════════════════════════
 * 5. API
 * ════════════════════════════════════════════════════════════ */

/* 主求解器:足端目标 (x,y,z) [mm,腿坐标系] → 三关节角。
 *
 * 行为:
 *   - x/y/z 含 NaN/Inf:status = INVALID_INPUT,*out 角度赋 0,flags = NONE。
 *   - 目标越外径(d > L1+L2 - eps)或进死区(d < |L1-L2| + eps):投影到边界,
 *     status = PROJECTED,设 WORKSPACE_OUTER / WORKSPACE_INNER flag。
 *   - 关节解出后越 clamp:截断到限位,status = CLAMPED(若同时 PROJECTED 仍报 PROJECTED),
 *     设 *_CLAMPED flag。
 *   - σ_min < SIGMA_MIN_THRESHOLD:status = SINGULAR,设 NEAR_SINGULARITY flag。
 *   - 一切正常:status = OK,flags = NONE。
 *
 * 永远不返回 NaN/Inf —— 即使输入完全失常,角度也会被 clamp 到限位之内。
 * 调用方可用 status 决定是否继续下发,或把目标点丢回上层做规划层处理。
 *
 * 返回 status,与 out->status 同值(便于 if (leg_ik_solve(...) != LEG_IK_OK) 写法)。
 */
leg_ik_status_t leg_ik_solve(float x_mm, float y_mm, float z_mm,
                             leg_ik_result_t *out);


/* 正运动学:三关节角 → 足端 (x,y,z) [mm,腿坐标系]。
 * 用于:① IK 自检(往返一致性);② 上层估算 swing 高度;③ 残差计算。
 * 不做角度合法性校验,角度可超 clamp(用于扫描分析)。
 */
void leg_ik_fk(float theta_hip_deg, float theta_thigh_deg, float theta_knee_deg,
               float *x_mm, float *y_mm, float *z_mm);


/* 暴露给单元测试的内部工具:矢状面 2-link 雅可比最小奇异值估计。 */
float leg_ik_sigma_min_2dof(float theta_knee_deg);


#ifdef __cplusplus
}
#endif

#endif  /* ROBOT_DOG_FW_LEG_IK_H */
