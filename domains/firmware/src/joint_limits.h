/*
 * joint_limits.h — 单腿 3-DOF 关节常量 / IK 约束 / jerk 限幅
 *
 * 任务:LF-FW-1(`shared/plan-leg-lf-v2.md`)
 * 锚点:
 *   - 几何 / clamp     → mechanical/specs/leg-geometry.yaml v1.0(v2.0 待 LF-MECH-1)
 *   - jerk / V_bus     → firmware/output/ik-constraints-spec/ik_constraints.md DEC-07
 *   - 角度约定         → firmware/algo/ik_3dof.py §0(干净版,与 leg-geometry 文字描述一致)
 *   - CAN 节点 / ID 段 → shared/decision-leg-ik-task-split.md §6
 *
 * !!! 一致性约束 !!!
 * 本文件与 firmware/algo/ik_3dof.py 头部常量必须一一对应。改一处必须同步两处,
 * 否则 250 Hz 主循环的"主控 IK(Python 仿真) ↔ 子 MCU FOC(C 实现)"会跑出
 * 不同的关节限位/速度,导致控制环抖动甚至越限。
 *
 * !!! TODO 标记 !!!
 * 带 [TBD-MECH-V2] 的常量等 mechanical leg-geometry.yaml v2.0(LF-MECH-1, 5/26)
 * 落地后回填实测值;当前用占位。
 * 带 [TBD-BENCH] 的常量等 v2 单腿台架上电后波形实测校准(LF-FW-5)。
 */
#ifndef ROBOT_DOG_FW_JOINT_LIMITS_H
#define ROBOT_DOG_FW_JOINT_LIMITS_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ════════════════════════════════════════════════════════════
 * 1. 几何常量(腿坐标系,见 ik_3dof.py §0)
 * ════════════════════════════════════════════════════════════ */
#define LEN_FEMUR_MM                80.0f
#define LEN_TIBIA_MM                70.0f

/* hip_abduction pivot 到 hip_pitch pivot 的 Y 方向偏移
 * v1: 共轴(无 abd 段);v2 实物 [TBD-MECH-V2] */
#define OFFSET_ABD_TO_PITCH_MM      0.0f   /* [TBD-MECH-V2] */

/* 工作空间(矢状面投影后) */
#define WORKSPACE_OUTER_RADIUS_MM   150.0f   /* L1 + L2 */
#define WORKSPACE_INNER_RADIUS_MM   10.0f    /* |L1 - L2| */
#define WORKSPACE_PROJ_EPS_MM       0.5f


/* ════════════════════════════════════════════════════════════
 * 2. 关节角 clamp(deg,与 leg-geometry.yaml v1.0 一致)
 * ════════════════════════════════════════════════════════════ */
#define HIP_PITCH_MIN_DEG           60.0f
#define HIP_PITCH_MAX_DEG           120.0f

#define KNEE_MIN_DEG                5.0f
#define KNEE_MAX_DEG                88.0f

/* hip_abduction:±25° 占位;v2.0 spec 回填 */
#define HIP_ABD_MIN_DEG             (-25.0f)   /* [TBD-MECH-V2] */
#define HIP_ABD_MAX_DEG             ( 25.0f)   /* [TBD-MECH-V2] */


/* ════════════════════════════════════════════════════════════
 * 3. 单步速度限位(IK 单步 ω·dt clamp,见 OPEN-03 §7.5 第 2 条)
 * ════════════════════════════════════════════════════════════
 * 主控 IK 在每个 250 Hz tick 末做同比缩放:|Δq| ≤ ω_max · dt
 * 子 MCU 位置环的速度保护阈值必须 ≥ 主控 ω_max × 1.2(防 double-clamp,
 * 见 OPEN-03 §7.5 第 2 条);见下面 LEG_SUB_*_OMEGA_MAX_DPS。
 */
#define OMEGA_HIP_ABD_MAX_DPS       200.0f   /* [TBD-BENCH] BLDC v2 阶段复核到 ~600°/s */
#define OMEGA_HIP_PITCH_MAX_DPS     200.0f   /* [TBD-BENCH] */
#define OMEGA_KNEE_MAX_DPS          200.0f   /* [TBD-BENCH] */

#define CONTROL_LOOP_HZ             250.0f
#define CONTROL_LOOP_DT_S           (1.0f / CONTROL_LOOP_HZ)   /* 0.004 s */

/* 子 MCU 位置环速度保护(1.2× 主控,留迟滞窗) */
#define LEG_SUB_HIP_ABD_OMEGA_MAX_DPS    (OMEGA_HIP_ABD_MAX_DPS   * 1.2f)
#define LEG_SUB_HIP_PITCH_OMEGA_MAX_DPS  (OMEGA_HIP_PITCH_MAX_DPS * 1.2f)
#define LEG_SUB_KNEE_OMEGA_MAX_DPS       (OMEGA_KNEE_MAX_DPS      * 1.2f)


/* ════════════════════════════════════════════════════════════
 * 4. Jerk 限幅(DEC-07,ik_constraints §2)
 * ════════════════════════════════════════════════════════════
 * 由笛卡尔规划层(主控)做真 jerk 整形(S-curve / minimum-jerk)。
 * IK 末端的"单步 ω·dt clamp"(§3)是硬安全门,与本节 jerk 不重叠。
 * 三级降级见 §5。
 */
#define JERK_PER_JOINT_MAX_RAD_S3   14000.0f   /* 单关节,母线压降反推 + 50% 余量 [TBD-BENCH] */
#define JERK_AGG_12J_MAX_RAD_S3     50000.0f   /* 12 关节 RSS 聚合上限 [TBD-BENCH] */
#define JERK_LIMIT_WINDOW_MS        10         /* 滑窗判定周期 */

/* 单腿(3 关节)聚合上限:从 12 关节 50000 RSS 按 sqrt(3/12) = 1/2 拆,
 * 单腿配额 25000 rad/s³。三级降级 L2 在主控按腿做。 */
#define JERK_AGG_PER_LEG_MAX_RAD_S3 25000.0f


/* ════════════════════════════════════════════════════════════
 * 5. 三级降级阈值(L1 软限幅 / L2 RSS 缩放 / L3 V_bus 冻结)
 * ════════════════════════════════════════════════════════════ */
/* L1 软限幅触发:单关节 jerk > 80% 上限 */
#define JERK_L1_TRIGGER_RATIO       0.80f

/* L2 聚合限幅触发:12 关节 RSS > 100% JERK_AGG_12J_MAX */
#define JERK_L2_TRIGGER_RATIO       1.00f

/* L3 浪涌保护触发:V_bus 实测下降 > 阈值
 * 12V→5V Buck,5V 母线下限 4.7V(MG996R),裕度 0.2V → 阈值 300mV
 * v2 阶段切 BLDC + 24V 主母线后,阈值与电源电压一起复核 */
#define JERK_BUS_VSAG_LIMIT_MV      300        /* [TBD-BENCH] */
#define JERK_L3_HOLD_MS             200        /* L3 触发后冻结时长,然后斜坡恢复 */


/* ════════════════════════════════════════════════════════════
 * 6. IK 滞回 / DLS(为 LF-FW-4 的 dls_solver 准备)
 * ════════════════════════════════════════════════════════════ */
#define IK_SIGMA_ENTER_MM_PER_RAD   5.0f
#define IK_SIGMA_EXIT_MM_PER_RAD    9.0f
#define IK_DLS_LAMBDA_MAX           0.1f
#define IK_DLS_MAX_ITER             20
#define IK_DLS_TOL_MM               0.5f


/* ════════════════════════════════════════════════════════════
 * 7. CAN 节点 / ID 段(决策见 OPEN-03 §6)
 * ════════════════════════════════════════════════════════════ */
#define CAN_NODE_MASTER             0x10
#define CAN_NODE_LEG_FL             0x20
#define CAN_NODE_LEG_FR             0x21
#define CAN_NODE_LEG_RL             0x22
#define CAN_NODE_LEG_RR             0x23

/* CAN ID 段(详细帧定义见 firmware/specs/can-fd-frames.md) */
#define CAN_ID_BASE_JOINT_CMD       0x100   /* 0x100-0x1FF 主→子 关节命令 */
#define CAN_ID_BASE_JOINT_STATE     0x200   /* 0x200-0x2FF 子→主 关节状态 */
#define CAN_ID_BASE_CTRL_CMD        0x300   /* 0x300-0x3FF 主→子 模式/标定 */
#define CAN_ID_BASE_FAULT           0x400   /* 0x400-0x4FF 子→主 错误/事件 */
#define CAN_ID_BASE_RESERVED        0x500   /* 0x500-0x5FF 预留(IK 下放等) */


/* ════════════════════════════════════════════════════════════
 * 8. 工具宏
 * ════════════════════════════════════════════════════════════ */
#define CLAMP_F(v, lo, hi)   ((v) < (lo) ? (lo) : ((v) > (hi) ? (hi) : (v)))

/* 单步速度增量上界(deg) */
#define DELTA_HIP_ABD_MAX_DEG    (OMEGA_HIP_ABD_MAX_DPS   * CONTROL_LOOP_DT_S)
#define DELTA_HIP_PITCH_MAX_DEG  (OMEGA_HIP_PITCH_MAX_DPS * CONTROL_LOOP_DT_S)
#define DELTA_KNEE_MAX_DEG       (OMEGA_KNEE_MAX_DPS      * CONTROL_LOOP_DT_S)


/* ════════════════════════════════════════════════════════════
 * 9. IK 状态码(C 端等价,与 ik_3dof.py IKStatus 对齐)
 * ════════════════════════════════════════════════════════════ */
typedef enum {
    IK_OK              = 0,
    IK_OK_DLS          = 1,
    IK_OK_CLAMPED      = 2,
    IK_OK_JERK_LIMITED = 3,
    IK_OUT_OF_REACH    = 4,
    IK_DLS_DIVERGED    = 5,
    IK_INTERNAL_ERROR  = 6,
} ik_status_t;

typedef enum {
    IK_FLAG_NONE                = 0,
    IK_FLAG_JOINT_CLAMPED       = 1u << 0,
    IK_FLAG_JERK_LIMITED        = 1u << 1,
    IK_FLAG_DLS_USED            = 1u << 2,
    IK_FLAG_WORKSPACE_PROJECTED = 1u << 3,
    IK_FLAG_HYSTERESIS_HOLD     = 1u << 4,
    IK_FLAG_SOLVER_FALLBACK     = 1u << 5,
    IK_FLAG_ABDUCTION_CLAMPED   = 1u << 6,
} ik_flags_t;

typedef enum {
    JERK_LEVEL_NONE = 0,
    JERK_LEVEL_L1   = 1,   /* 单关节软限幅 */
    JERK_LEVEL_L2   = 2,   /* 聚合 RSS 缩放 */
    JERK_LEVEL_L3   = 3,   /* V_bus 冻结 */
} jerk_degrade_level_t;


#ifdef __cplusplus
}
#endif

#endif  /* ROBOT_DOG_FW_JOINT_LIMITS_H */
