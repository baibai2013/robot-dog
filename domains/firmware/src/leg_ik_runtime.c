/*
 * leg_ik_runtime.c — 主控本地 3-DOF IK + 三级 jerk 降级(L1/L2/L3)
 *
 * 任务:LF-FW-4(`shared/plan-leg-lf-v2.md`,deadline 2026-06-12)
 * 锚点:
 *   - 算法     → firmware/algo/ik_3dof.py(干净约定:φ_femur=hip_pitch,front-branch)
 *   - 三级降级 → firmware/output/ik-constraints-spec/ik_constraints.md §2.3
 *               + simulation/output/ik-interface-design/hysteresis.md(LF-ALGO-1 已落 enter/exit)
 *   - 常量     → joint_limits.h
 *   - CAN      → firmware/specs/can-fd-frames.md
 *   - 任务划分 → shared/decision-leg-ik-task-split.md(主控做 IK+jerk 限幅,子 MCU 只做 FOC)
 *
 * 调用方:主控 250 Hz 控制循环,每 tick 调用 leg_ik_runtime_tick(...)。
 * 数据通路:
 *   笛卡尔目标 (x,y,z) ──┐
 *   上一周期 q          ─┼─→ ik_3dof 解析 ──→ joint clamp ──→ jerk-limit (单步 ω·dt)
 *                        │                                       │
 *                        │     ┌───── L1 单关节软限幅(80% 阈值)
 *                        │     ├───── L2 整腿 RSS 缩放(100% 阈值)
 *                        │     └───── L3 V_bus < 4.7V 冻结 200ms
 *                        ↓
 *                       q_cmd → 0x100 CAN 命令帧 → 子 MCU FOC
 *
 * 约定:
 *   - 角度量纲一律 deg(舵机角,与 ik_3dof.py / joint_limits.h 一致)
 *   - 角速度 deg/s,jerk 内部计算用 rad/s³ 与 spec/常量对齐
 *   - 时间戳 32-bit tick @ 250 Hz(主控全局)
 */
#include "joint_limits.h"

#include <math.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>


/* ════════════════════════════════════════════════════════════
 * 1. HAL 边界(由 LF-FW-3 子 MCU 选型后实例化)
 * ════════════════════════════════════════════════════════════ */
extern uint16_t hal_vbus_mv_read(void);                 /* ADC 任务 1 kHz 异步刷新,主控读最新值 */
extern void     hal_can_send_joint_cmd(uint8_t leg_id,
                                       const uint8_t *frame16,
                                       uint32_t ts);
extern uint32_t hal_get_master_tick(void);              /* 250 Hz 全局 tick */


/* ════════════════════════════════════════════════════════════
 * 2. IK 求解器 — ik_3dof.py 的 C 镜像(只解析路径,DLS 留 LF-FW-4 v2 接入)
 * ════════════════════════════════════════════════════════════ */
typedef struct {
    float        hip_abd_deg;
    float        hip_pitch_deg;
    float        knee_deg;
    ik_status_t  status;
    uint32_t     flags;
    float        residual_mm;
    float        sigma_min_mm_per_rad;
} ik3_result_t;

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline float saclamp(float c, float lo, float hi, bool *clamped) {
    if (c < lo) { *clamped = true; return lo; }
    if (c > hi) { *clamped = true; return hi; }
    *clamped = false;
    return c;
}

static void planar_2dof_fk(float hip_pitch_deg, float knee_deg,
                           float *x, float *y) {
    float phi_f = hip_pitch_deg            * (float)(M_PI / 180.0);
    float phi_t = (hip_pitch_deg + knee_deg) * (float)(M_PI / 180.0);
    *x = LEN_FEMUR_MM * cosf(phi_f) + LEN_TIBIA_MM * cosf(phi_t);
    *y = LEN_FEMUR_MM * sinf(phi_f) + LEN_TIBIA_MM * sinf(phi_t);
}

static float planar_2dof_sigma_min(float knee_servo_deg) {
    float knee_inner = (180.0f - knee_servo_deg) * (float)(M_PI / 180.0);
    return (LEN_FEMUR_MM * LEN_TIBIA_MM) * fabsf(sinf(knee_inner))
           / (LEN_FEMUR_MM + LEN_TIBIA_MM);
}

/* 矢状面 2-DOF 反解(front-branch),自动做工作空间投影。 */
static void planar_2dof_ik(float x, float y,
                           float *hip_pitch_out, float *knee_out,
                           uint32_t *flags_inout) {
    float tx_orig = x, ty_orig = y;
    (void)tx_orig; (void)ty_orig;

    float d = sqrtf(x*x + y*y);
    const float eps   = WORKSPACE_PROJ_EPS_MM;
    const float outer = WORKSPACE_OUTER_RADIUS_MM;
    const float inner = WORKSPACE_INNER_RADIUS_MM;

    if (d > outer - eps) {
        float s = (outer - eps) / fmaxf(d, 1e-9f);
        x *= s; y *= s; d = outer - eps;
        *flags_inout |= IK_FLAG_WORKSPACE_PROJECTED;
    } else if (d < inner + eps) {
        if (d < 1e-6f) { x = 0.0f; y = inner + eps; }
        else {
            float s = (inner + eps) / d;
            x *= s; y *= s;
        }
        d = inner + eps;
        *flags_inout |= IK_FLAG_WORKSPACE_PROJECTED;
    }

    const float L1 = LEN_FEMUR_MM, L2 = LEN_TIBIA_MM;
    float cos_knee_inner = (L1*L1 + L2*L2 - d*d) / (2.0f * L1 * L2);
    cos_knee_inner = clampf(cos_knee_inner, -1.0f, 1.0f);
    float knee_inner = acosf(cos_knee_inner);
    *knee_out = 180.0f - knee_inner * (float)(180.0 / M_PI);

    float alpha = atan2f(y, x);
    float cos_beta = (L1*L1 + d*d - L2*L2) / (2.0f * L1 * fmaxf(d, 1e-9f));
    cos_beta = clampf(cos_beta, -1.0f, 1.0f);
    float beta = acosf(cos_beta);
    *hip_pitch_out = (alpha - beta) * (float)(180.0 / M_PI);
}

/* 3-DOF 解析:abd 去耦 + 矢状面 2-DOF。 */
static ik3_result_t ik3_solve_analytic(float tx, float ty, float tz) {
    ik3_result_t r;
    memset(&r, 0, sizeof(r));
    r.status = IK_OK;

    if (!isfinite(tx) || !isfinite(ty) || !isfinite(tz)) {
        r.status = IK_INTERNAL_ERROR;
        return r;
    }

    /* ① abd 去耦 */
    float yz_norm = sqrtf(ty*ty + tz*tz);
    float l_yz, q_abd_raw_deg;
    if (yz_norm < 1e-6f) { q_abd_raw_deg = 0.0f; l_yz = 0.0f; }
    else {
        q_abd_raw_deg = atan2f(tz, ty) * (float)(180.0 / M_PI);
        l_yz = yz_norm - OFFSET_ABD_TO_PITCH_MM;
    }

    /* ② 矢状面 2-DOF */
    uint32_t flags = IK_FLAG_NONE;
    float hp_a, kn_a;
    planar_2dof_ik(tx, l_yz, &hp_a, &kn_a, &flags);

    r.hip_abd_deg            = q_abd_raw_deg;
    r.hip_pitch_deg          = hp_a;
    r.knee_deg               = kn_a;
    r.flags                  = flags;
    r.sigma_min_mm_per_rad   = planar_2dof_sigma_min(kn_a);
    return r;
}


/* ════════════════════════════════════════════════════════════
 * 3. 三级 jerk 降级状态机
 * ════════════════════════════════════════════════════════════
 * 来自 LF-ALGO-1 hysteresis.md 的 enter/exit 阈值 + dwell tick
 * (250 Hz tick;dwell 单位 = tick 数)。
 *
 *   L1: per-joint jerk > 11200 rad/s³ 进入,< 8400 退出
 *   L2: 12-joint RSS  > 50000 进入,< 35000 退出
 *   L3: V_bus 实测     < 4700 mV 进入,> 4900 mV 退出
 *
 * dwell:
 *   L1 enter dwell = 3 tick(防瞬时尖峰),exit dwell = 5 tick(防迟滞过早退出)
 *   L2 enter dwell = 2,exit dwell = 8
 *   L3 enter dwell = 1(立即),exit dwell = 50(200 ms 斜坡)
 *
 * 锁出窗(防止 demote→promote 振荡):
 *   L1 → L0 后 50 tick 内禁止再升;L2 → L1/L0 后 50;L3 → L2/L1/L0 后 125
 *
 * 顶层 max 合成:active_level = max(L1_active, L2_active, L3_active)
 */

#define L1_ENTER_RAD_S3       11200.0f
#define L1_EXIT_RAD_S3         8400.0f
#define L1_ENTER_DWELL_TICK   3
#define L1_EXIT_DWELL_TICK    5
#define L1_LOCKOUT_TICK       50

#define L2_ENTER_RAD_S3       50000.0f
#define L2_EXIT_RAD_S3        35000.0f
#define L2_ENTER_DWELL_TICK   2
#define L2_EXIT_DWELL_TICK    8
#define L2_LOCKOUT_TICK       50

#define L3_ENTER_VBUS_MV      4700
#define L3_EXIT_VBUS_MV       4900
#define L3_ENTER_DWELL_TICK   1
#define L3_EXIT_DWELL_TICK    50
#define L3_LOCKOUT_TICK       125

typedef struct {
    bool     active;
    uint16_t enter_count;     /* 连续满足 enter 条件的 tick 数 */
    uint16_t exit_count;      /* 连续满足 exit  条件的 tick 数 */
    uint16_t lockout_count;   /* 退出后剩余的禁升 tick 数 */
} degrade_level_t;

static struct {
    degrade_level_t l1, l2, l3;
} g_degrade;

static void degrade_init(void) {
    memset(&g_degrade, 0, sizeof(g_degrade));
}

/* 进入 / 退出 / 锁出 通用更新逻辑 */
static void update_level(degrade_level_t *lvl,
                         bool enter_cond, bool exit_cond,
                         uint16_t enter_dwell, uint16_t exit_dwell,
                         uint16_t lockout) {
    if (lvl->lockout_count > 0) lvl->lockout_count--;

    if (lvl->active) {
        lvl->enter_count = 0;
        if (exit_cond) {
            if (++lvl->exit_count >= exit_dwell) {
                lvl->active = false;
                lvl->exit_count = 0;
                lvl->lockout_count = lockout;
            }
        } else {
            lvl->exit_count = 0;
        }
    } else {
        lvl->exit_count = 0;
        if (enter_cond && lvl->lockout_count == 0) {
            if (++lvl->enter_count >= enter_dwell) {
                lvl->active = true;
                lvl->enter_count = 0;
            }
        } else {
            lvl->enter_count = 0;
        }
    }
}

/* 给定 (q_cmd, q_prev, dt),估算单关节 jerk 在 rad/s³。
 * 简化:用三次差分 ((q_cmd - q_prev) - (q_prev - q_prev2)) / dt^3。
 * 这里只保留两 tick 历史就够 — jerk 整形精细计算放笛卡尔规划层(OPEN-03 §7.5)。
 */
static float estimate_joint_jerk(float q_cmd, float q_prev, float q_prev2, float dt_s) {
    float a_now  = (q_cmd  - q_prev)  / dt_s;     /* deg/s */
    float a_prev = (q_prev - q_prev2) / dt_s;
    float jerk_dps3 = (a_now - a_prev) / dt_s;    /* deg/s³ */
    return jerk_dps3 * (float)(M_PI / 180.0);     /* rad/s³ */
}


/* ════════════════════════════════════════════════════════════
 * 4. Runtime 状态(每腿一份)
 * ════════════════════════════════════════════════════════════ */
typedef struct {
    uint8_t  leg_id;                  /* 0=FL, 1=FR, 2=RL, 3=RR */
    uint8_t  cmd_seq;                 /* 命令帧 seq */
    uint8_t  cmd_mode;                /* 0=POS, 1=POS_FF, 2=HOLD, 3=DISABLE */

    float    q_cmd[3];                /* 上一周期下发的 (abd, pitch, knee) deg */
    float    q_prev[3];               /* 再上一周期 */
    float    q_meas[3];               /* 子 MCU 0x200 状态帧最新值 */
    uint32_t last_state_ts;           /* 子 MCU 状态帧时间戳 */

    float    target_xyz[3];           /* 当前笛卡尔目标(已经被笛卡尔规划层 jerk 整形) */
    bool     hold_due_to_l3;          /* L3 触发期间冻结目标 */
} leg_runtime_t;

static leg_runtime_t g_legs[4];


/* ════════════════════════════════════════════════════════════
 * 5. 帧打包(0x100 关节命令)
 * ════════════════════════════════════════════════════════════ */
static int16_t pack_angle_q01(float deg) {
    float v = deg * 100.0f;
    if (v >  32000.0f) v =  32000.0f;
    if (v < -32000.0f) v = -32000.0f;
    return (int16_t)lrintf(v);
}

static int8_t pack_omega_q4(float dps) {
    float v = dps * 0.25f;          /* 4 deg/s 量化 */
    if (v >  127.0f) v =  127.0f;
    if (v < -127.0f) v = -127.0f;
    return (int8_t)lrintf(v);
}

static void pack_joint_cmd_frame(uint8_t cmd_seq, uint8_t mode,
                                 float qabd, float qpitch, float qknee,
                                 float wabd, float wpitch, float wknee,
                                 uint8_t torque_packed,
                                 uint32_t ts,
                                 uint8_t out[16]) {
    out[0]  = cmd_seq;
    out[1]  = mode;
    int16_t a = pack_angle_q01(qabd);   memcpy(&out[2],  &a, 2);
    int16_t p = pack_angle_q01(qpitch); memcpy(&out[4],  &p, 2);
    int16_t k = pack_angle_q01(qknee);  memcpy(&out[6],  &k, 2);
    out[8]  = (uint8_t)pack_omega_q4(wabd);
    out[9]  = (uint8_t)pack_omega_q4(wpitch);
    out[10] = (uint8_t)pack_omega_q4(wknee);
    out[11] = torque_packed;
    memcpy(&out[12], &ts, 4);
}


/* ════════════════════════════════════════════════════════════
 * 6. 主入口:每个 250 Hz tick 调一次
 * ════════════════════════════════════════════════════════════ */
void leg_ik_runtime_init(void) {
    degrade_init();
    memset(g_legs, 0, sizeof(g_legs));
    for (int i = 0; i < 4; i++) {
        g_legs[i].leg_id = (uint8_t)i;
        g_legs[i].cmd_mode = 0; /* POSITION */
        /* 初始姿态:站立 (0, 130, 0) — 与 ik_3dof.py 自检对齐 */
        g_legs[i].q_prev[0] = g_legs[i].q_cmd[0] = 0.0f;
        g_legs[i].q_prev[1] = g_legs[i].q_cmd[1] = 62.20f;
        g_legs[i].q_prev[2] = g_legs[i].q_cmd[2] = 60.00f;
    }
}

/* 由笛卡尔规划层调用:更新某腿目标足端位置(已做完 S-curve / minimum-jerk 整形)。 */
void leg_ik_runtime_set_target(uint8_t leg_id, float x, float y, float z) {
    if (leg_id >= 4) return;
    g_legs[leg_id].target_xyz[0] = x;
    g_legs[leg_id].target_xyz[1] = y;
    g_legs[leg_id].target_xyz[2] = z;
}

/* 由 CAN RX ISR 调用:子 MCU 状态帧 0x200 解码后填进来。 */
void leg_ik_runtime_on_state_frame(uint8_t leg_id,
                                   float qabd_meas, float qpitch_meas, float qknee_meas,
                                   uint32_t ts) {
    if (leg_id >= 4) return;
    g_legs[leg_id].q_meas[0] = qabd_meas;
    g_legs[leg_id].q_meas[1] = qpitch_meas;
    g_legs[leg_id].q_meas[2] = qknee_meas;
    g_legs[leg_id].last_state_ts = ts;
}

/* 主循环 250 Hz tick */
void leg_ik_runtime_tick(void) {
    const float dt = CONTROL_LOOP_DT_S;
    const uint32_t ts = hal_get_master_tick();

    /* ──────── L3:V_bus 监测(整机级,ADC 任务异步刷新)──────── */
    uint16_t vbus = hal_vbus_mv_read();
    bool l3_enter = (vbus < L3_ENTER_VBUS_MV);
    bool l3_exit  = (vbus > L3_EXIT_VBUS_MV);
    update_level(&g_degrade.l3, l3_enter, l3_exit,
                 L3_ENTER_DWELL_TICK, L3_EXIT_DWELL_TICK, L3_LOCKOUT_TICK);

    /* ──────── 解三条腿 IK + L1 单关节软限幅 + 收集 jerk 平方和 ──────── */
    float jerk_per_leg_sumsq = 0.0f;
    float jerk_per_joint_max = 0.0f;
    leg_runtime_t *leg = &g_legs[0];   /* v2 单腿原型只跑 LF;扩多腿时循环 4 次 */

    /* ① IK */
    ik3_result_t r = ik3_solve_analytic(
        leg->target_xyz[0], leg->target_xyz[1], leg->target_xyz[2]
    );

    /* ② joint clamp(三关节)*/
    bool abd_c, pitch_c, knee_c;
    float q_abd_c   = saclamp(r.hip_abd_deg,   HIP_ABD_MIN_DEG,   HIP_ABD_MAX_DEG,   &abd_c);
    float q_pitch_c = saclamp(r.hip_pitch_deg, HIP_PITCH_MIN_DEG, HIP_PITCH_MAX_DEG, &pitch_c);
    float q_knee_c  = saclamp(r.knee_deg,      KNEE_MIN_DEG,      KNEE_MAX_DEG,      &knee_c);
    if (abd_c)             r.flags |= IK_FLAG_ABDUCTION_CLAMPED;
    if (pitch_c || knee_c) r.flags |= IK_FLAG_JOINT_CLAMPED;

    /* ③ jerk-limit:同比缩放(spec ik_interface §7.5)*/
    float d_abd   = q_abd_c   - leg->q_cmd[0];
    float d_pitch = q_pitch_c - leg->q_cmd[1];
    float d_knee  = q_knee_c  - leg->q_cmd[2];

    float scale = 1.0f;
    if (fabsf(d_abd)   > DELTA_HIP_ABD_MAX_DEG)
        scale = fminf(scale, DELTA_HIP_ABD_MAX_DEG   / fmaxf(fabsf(d_abd),   1e-9f));
    if (fabsf(d_pitch) > DELTA_HIP_PITCH_MAX_DEG)
        scale = fminf(scale, DELTA_HIP_PITCH_MAX_DEG / fmaxf(fabsf(d_pitch), 1e-9f));
    if (fabsf(d_knee)  > DELTA_KNEE_MAX_DEG)
        scale = fminf(scale, DELTA_KNEE_MAX_DEG      / fmaxf(fabsf(d_knee),  1e-9f));
    if (scale < 1.0f) r.flags |= IK_FLAG_JERK_LIMITED;

    float q_cmd_new[3] = {
        leg->q_cmd[0] + scale * d_abd,
        leg->q_cmd[1] + scale * d_pitch,
        leg->q_cmd[2] + scale * d_knee,
    };

    /* ④ 估算 jerk(三差分),用于 L1 / L2 判定 */
    for (int j = 0; j < 3; j++) {
        float jerk_rad_s3 = estimate_joint_jerk(
            q_cmd_new[j], leg->q_cmd[j], leg->q_prev[j], dt
        );
        float ja = fabsf(jerk_rad_s3);
        if (ja > jerk_per_joint_max) jerk_per_joint_max = ja;
        jerk_per_leg_sumsq += jerk_rad_s3 * jerk_rad_s3;
    }
    float jerk_per_leg_rss = sqrtf(jerk_per_leg_sumsq);
    /* 12 关节聚合 RSS — 单腿原型期间只 1 腿,直接用单腿 RSS;扩 4 腿时:
     *   agg12_sumsq = Σ jerk_per_leg_sumsq[i]; agg12_rss = sqrt(agg12_sumsq);
     */
    float jerk_agg12_rss = jerk_per_leg_rss;

    /* ⑤ L1 / L2 状态机更新 */
    bool l1_enter = (jerk_per_joint_max > L1_ENTER_RAD_S3);
    bool l1_exit  = (jerk_per_joint_max < L1_EXIT_RAD_S3);
    update_level(&g_degrade.l1, l1_enter, l1_exit,
                 L1_ENTER_DWELL_TICK, L1_EXIT_DWELL_TICK, L1_LOCKOUT_TICK);

    bool l2_enter = (jerk_agg12_rss > L2_ENTER_RAD_S3);
    bool l2_exit  = (jerk_agg12_rss < L2_EXIT_RAD_S3);
    update_level(&g_degrade.l2, l2_enter, l2_exit,
                 L2_ENTER_DWELL_TICK, L2_EXIT_DWELL_TICK, L2_LOCKOUT_TICK);

    /* ⑥ 顶层 max 合成 + 应用降级 */
    jerk_degrade_level_t active = JERK_LEVEL_NONE;
    if (g_degrade.l1.active) active = JERK_LEVEL_L1;
    if (g_degrade.l2.active) active = JERK_LEVEL_L2;
    if (g_degrade.l3.active) active = JERK_LEVEL_L3;

    uint8_t cmd_mode = leg->cmd_mode;
    if (active == JERK_LEVEL_L3) {
        /* L3 浪涌保护:冻结所有关节命令(τ=0,角度保持)*/
        leg->hold_due_to_l3 = true;
        cmd_mode = 2;   /* HOLD */
        q_cmd_new[0] = leg->q_cmd[0];
        q_cmd_new[1] = leg->q_cmd[1];
        q_cmd_new[2] = leg->q_cmd[2];
    } else if (active == JERK_LEVEL_L2) {
        /* L2 RSS 等比缩放(已在 jerk-limit 缩过了,这里再叠 75% 多收一刀)*/
        const float L2_RESCALE = 0.75f;
        for (int j = 0; j < 3; j++) {
            q_cmd_new[j] = leg->q_cmd[j] + (q_cmd_new[j] - leg->q_cmd[j]) * L2_RESCALE;
        }
        if (leg->hold_due_to_l3 && active < JERK_LEVEL_L3) {
            /* L3 退出后斜坡恢复:这里 L2 仍 active,继续观望 */
        } else {
            leg->hold_due_to_l3 = false;
        }
    } else {
        leg->hold_due_to_l3 = false;
    }
    /* L1 软限幅:单关节 jerk 截断由上面 jerk-limit 同比缩已实现,active=L1 仅作为告警 */

    /* ⑦ 历史滚动 + 下发 */
    leg->q_prev[0] = leg->q_cmd[0];
    leg->q_prev[1] = leg->q_cmd[1];
    leg->q_prev[2] = leg->q_cmd[2];
    leg->q_cmd[0]  = q_cmd_new[0];
    leg->q_cmd[1]  = q_cmd_new[1];
    leg->q_cmd[2]  = q_cmd_new[2];

    /* 速度前馈:用本周期 q 差分;τ_ff 暂留 0(OPEN-03 §7 v2 阶段允许)*/
    float w_abd   = (q_cmd_new[0] - leg->q_prev[0]) / dt;
    float w_pitch = (q_cmd_new[1] - leg->q_prev[1]) / dt;
    float w_knee  = (q_cmd_new[2] - leg->q_prev[2]) / dt;

    uint8_t frame[16];
    pack_joint_cmd_frame(
        leg->cmd_seq++, cmd_mode,
        q_cmd_new[0], q_cmd_new[1], q_cmd_new[2],
        w_abd, w_pitch, w_knee,
        0x00,           /* τ_ff_packed = 0(v2 单腿原型)*/
        ts,
        frame
    );
    hal_can_send_joint_cmd(leg->leg_id, frame, ts);

    /* ⑧ 状态导出(供 fault_bits 透传 / log)*/
    /* 这一步在 LF-FW-3 子 MCU 联调时会扩展到回填 0x300 控制帧让子 MCU 透传 */
    (void)r.status; (void)r.flags; (void)active;
}


/* ════════════════════════════════════════════════════════════
 * 7. 简易自检桩(主控启动时调一次,不上电也能跑)
 * ════════════════════════════════════════════════════════════ */
#ifdef LEG_IK_RUNTIME_SELFTEST
#include <stdio.h>

static uint16_t test_vbus = 5000;
static uint32_t test_tick = 0;

uint16_t hal_vbus_mv_read(void)             { return test_vbus; }
uint32_t hal_get_master_tick(void)          { return test_tick++; }
void     hal_can_send_joint_cmd(uint8_t id, const uint8_t *f, uint32_t ts) {
    (void)id; (void)f; (void)ts;
}

int main(void) {
    leg_ik_runtime_init();

    /* 站立:目标 (0, 130, 0) → 期望 q = (0, 62.20, 60.00) */
    leg_ik_runtime_set_target(0, 0.0f, 130.0f, 0.0f);

    for (int i = 0; i < 500; i++) leg_ik_runtime_tick();
    printf("after 500 ticks @ stand: q=(%.2f, %.2f, %.2f)\n",
           g_legs[0].q_cmd[0], g_legs[0].q_cmd[1], g_legs[0].q_cmd[2]);

    /* 模拟 V_bus 跌:连续 5 tick < 4700 mV 应触发 L3 */
    test_vbus = 4500;
    for (int i = 0; i < 10; i++) leg_ik_runtime_tick();
    printf("after V_bus drop: L3.active=%d  q=(%.2f, %.2f, %.2f)\n",
           g_degrade.l3.active,
           g_legs[0].q_cmd[0], g_legs[0].q_cmd[1], g_legs[0].q_cmd[2]);

    /* 恢复 */
    test_vbus = 5000;
    for (int i = 0; i < 100; i++) leg_ik_runtime_tick();
    printf("after V_bus recover (100 tick): L3.active=%d\n", g_degrade.l3.active);

    return 0;
}
#endif
