/*
 * leg_ik.c — 单腿 3-DOF 解析解 IK / FK 实现
 *
 * 算法(与 firmware/algo/ik_3dof.py 对齐,front-branch 解):
 *   ① hip_abduction 去耦:在 YZ 平面求 q_abd = atan2(z, y),把 yz 范数当矢状面 y 轴。
 *   ② 矢状面 2-DOF 解析:余弦定理求 knee_inner,front-branch 取 hip = α - β。
 *      工作空间投影:超外径 / 进死区时,等比缩放 (x, l_yz) 到边界 ± eps。
 *   ③ joint clamp:三关节按软限位 [min, max] 截断。
 *   ④ 奇异检测:σ_min ≈ L1·L2·|sin(knee_inner)| / (L1+L2),小于阈值打 flag。
 *   ⑤ FK 反算残差。
 *
 * 性能预估:
 *   - 主路径用 sqrtf / atan2f / acosf / cosf / sinf 各 1~2 次。
 *   - Cortex-M4F (FPU) @168 MHz:整体 ~5–10µs;Cortex-M7F @400 MHz:~1–3µs。
 *   - 满足 task f6e6db77 单腿 < 20µs 目标,实测见 output/leg-ik-impl/test-report.md。
 */
#include "leg_ik.h"

#include <math.h>
#include <string.h>

#ifndef M_PI
#  define M_PI 3.14159265358979323846
#endif

#define DEG_TO_RAD ((float)(M_PI / 180.0))
#define RAD_TO_DEG ((float)(180.0 / M_PI))

/* ────────────────────────────────────────────────
 * 内部小工具
 * ──────────────────────────────────────────────── */

static inline float ik_clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

/* 带回报的 clamp:c 落在 [lo,hi] 内不变,越界截断且 *clamped=true。 */
static inline float ik_clampf_flag(float c, float lo, float hi, bool *clamped) {
    if (c < lo) { *clamped = true; return lo; }
    if (c > hi) { *clamped = true; return hi; }
    *clamped = false;
    return c;
}

static inline bool ik_isfinite3(float a, float b, float c) {
    return isfinite(a) && isfinite(b) && isfinite(c);
}


/* ────────────────────────────────────────────────
 * σ_min:矢状面 2-link 雅可比最小奇异值估计
 * 公式:σ_min ≈ L1·L2·|sin(θ_knee_inner)| / (L1+L2)
 * 其中 knee_inner = 180° - knee_servo
 * ──────────────────────────────────────────────── */
float leg_ik_sigma_min_2dof(float theta_knee_deg) {
    float knee_inner_rad = (180.0f - theta_knee_deg) * DEG_TO_RAD;
    return (LEG_IK_LEN_FEMUR_MM * LEG_IK_LEN_TIBIA_MM)
         * fabsf(sinf(knee_inner_rad))
         / (LEG_IK_LEN_FEMUR_MM + LEG_IK_LEN_TIBIA_MM);
}


/* ────────────────────────────────────────────────
 * 矢状面 2-DOF 正解:(thigh, knee) → (x, l_yz)
 * φ_femur = thigh_servo;φ_tibia = thigh_servo + knee_servo
 * ──────────────────────────────────────────────── */
static void planar_fk(float thigh_deg, float knee_deg, float *x, float *l_yz) {
    float phi_f = thigh_deg                * DEG_TO_RAD;
    float phi_t = (thigh_deg + knee_deg)   * DEG_TO_RAD;
    *x    = LEG_IK_LEN_FEMUR_MM * cosf(phi_f) + LEG_IK_LEN_TIBIA_MM * cosf(phi_t);
    *l_yz = LEG_IK_LEN_FEMUR_MM * sinf(phi_f) + LEG_IK_LEN_TIBIA_MM * sinf(phi_t);
}


/* ────────────────────────────────────────────────
 * 矢状面 2-DOF 反解:(x, l_yz) → (thigh, knee, flags)
 * 越界自动投影,front-branch 解。
 * ──────────────────────────────────────────────── */
static void planar_ik(float x, float l_yz,
                      float *thigh_out, float *knee_out, uint32_t *flags) {
    const float eps   = LEG_IK_WORKSPACE_EPS_MM;
    const float outer = LEG_IK_OUTER_RADIUS_MM;
    const float inner = LEG_IK_INNER_RADIUS_MM;
    const float L1    = LEG_IK_LEN_FEMUR_MM;
    const float L2    = LEG_IK_LEN_TIBIA_MM;

    float d = sqrtf(x * x + l_yz * l_yz);

    /* ── 工作空间投影 ── */
    if (d > outer - eps) {
        float s = (outer - eps) / (d > 1e-9f ? d : 1e-9f);
        x    *= s;
        l_yz *= s;
        d     = outer - eps;
        *flags |= LEG_IK_FLAG_WORKSPACE_OUTER;
    } else if (d < inner + eps) {
        if (d < 1e-6f) {
            /* 目标几乎在原点 — 没法定向投影,沿 +Y(矢状面 +l_yz)投到内径 */
            x    = 0.0f;
            l_yz = inner + eps;
        } else {
            float s = (inner + eps) / d;
            x    *= s;
            l_yz *= s;
        }
        d = inner + eps;
        *flags |= LEG_IK_FLAG_WORKSPACE_INNER;
    }

    /* ── 余弦定理:knee_inner = acos((L1²+L2²-d²)/(2·L1·L2)) ── */
    float cos_knee_inner = (L1 * L1 + L2 * L2 - d * d) / (2.0f * L1 * L2);
    cos_knee_inner = ik_clampf(cos_knee_inner, -1.0f, 1.0f);
    float knee_inner = acosf(cos_knee_inner);
    *knee_out = 180.0f - knee_inner * RAD_TO_DEG;

    /* ── front-branch:thigh = α - β ── */
    float alpha    = atan2f(l_yz, x);
    float cos_beta = (L1 * L1 + d * d - L2 * L2) / (2.0f * L1 * (d > 1e-9f ? d : 1e-9f));
    cos_beta = ik_clampf(cos_beta, -1.0f, 1.0f);
    float beta     = acosf(cos_beta);
    *thigh_out = (alpha - beta) * RAD_TO_DEG;
}


/* ════════════════════════════════════════════════════════════
 * 主求解器
 * ════════════════════════════════════════════════════════════ */
leg_ik_status_t leg_ik_solve(float x, float y, float z, leg_ik_result_t *out) {
    /* 0. 输入校验 */
    if (out == NULL) return LEG_IK_INTERNAL_ERROR;
    memset(out, 0, sizeof(*out));
    if (!ik_isfinite3(x, y, z)) {
        out->status = LEG_IK_INVALID_INPUT;
        return LEG_IK_INVALID_INPUT;
    }

    uint32_t flags = LEG_IK_FLAG_NONE;

    /* 1. hip_abduction 去耦 */
    float yz_norm = sqrtf(y * y + z * z);
    float q_abd_raw_deg;
    float l_yz;
    if (yz_norm < 1e-6f) {
        /* 退化:足端在 X 轴上,2-DOF 子问题会触发 inner 投影 */
        q_abd_raw_deg = 0.0f;
        l_yz          = 0.0f;
    } else {
        q_abd_raw_deg = atan2f(z, y) * RAD_TO_DEG;
        l_yz          = yz_norm - LEG_IK_OFFSET_ABD_TO_PITCH_MM;
    }

    /* 2. 矢状面 2-DOF 反解 */
    float thigh_a, knee_a;
    planar_ik(x, l_yz, &thigh_a, &knee_a, &flags);

    /* 3. 三关节 clamp */
    bool hip_c, thigh_c, knee_c;
    float theta_hip   = ik_clampf_flag(q_abd_raw_deg, LEG_IK_HIP_MIN_DEG,   LEG_IK_HIP_MAX_DEG,   &hip_c);
    float theta_thigh = ik_clampf_flag(thigh_a,       LEG_IK_THIGH_MIN_DEG, LEG_IK_THIGH_MAX_DEG, &thigh_c);
    float theta_knee  = ik_clampf_flag(knee_a,        LEG_IK_KNEE_MIN_DEG,  LEG_IK_KNEE_MAX_DEG,  &knee_c);
    if (hip_c)   flags |= LEG_IK_FLAG_HIP_CLAMPED;
    if (thigh_c) flags |= LEG_IK_FLAG_THIGH_CLAMPED;
    if (knee_c)  flags |= LEG_IK_FLAG_KNEE_CLAMPED;

    /* 4. 奇异检测(基于 clamp 后的 knee 值) */
    float sigma_min = leg_ik_sigma_min_2dof(theta_knee);
    if (sigma_min < LEG_IK_SIGMA_MIN_THRESHOLD_MM_PER_RAD) {
        flags |= LEG_IK_FLAG_NEAR_SINGULARITY;
    }

    /* 5. FK 反算残差(对原始目标,非投影后) */
    float fx_planar, l_yz_actual;
    planar_fk(theta_thigh, theta_knee, &fx_planar, &l_yz_actual);
    float yz_actual = l_yz_actual + LEG_IK_OFFSET_ABD_TO_PITCH_MM;
    float abd_rad   = theta_hip * DEG_TO_RAD;
    float fy = yz_actual * cosf(abd_rad);
    float fz = yz_actual * sinf(abd_rad);
    float dx = fx_planar - x, dy = fy - y, dz = fz - z;
    float residual = sqrtf(dx * dx + dy * dy + dz * dz);

    /* 6. status 仲裁(严重度从高到低)*/
    leg_ik_status_t status;
    if (flags & LEG_IK_FLAG_NEAR_SINGULARITY) {
        status = LEG_IK_SINGULAR;
    } else if (flags & (LEG_IK_FLAG_WORKSPACE_OUTER | LEG_IK_FLAG_WORKSPACE_INNER)) {
        status = LEG_IK_PROJECTED;
    } else if (flags & (LEG_IK_FLAG_HIP_CLAMPED | LEG_IK_FLAG_THIGH_CLAMPED | LEG_IK_FLAG_KNEE_CLAMPED)) {
        status = LEG_IK_CLAMPED;
    } else {
        status = LEG_IK_OK;
    }

    /* 7. 防御性 isfinite 兜底:即使前面有数值意外,也不外漏 NaN/Inf */
    if (!isfinite(theta_hip))   theta_hip   = 0.0f;
    if (!isfinite(theta_thigh)) theta_thigh = (LEG_IK_THIGH_MIN_DEG + LEG_IK_THIGH_MAX_DEG) * 0.5f;
    if (!isfinite(theta_knee))  theta_knee  = LEG_IK_KNEE_MIN_DEG;
    if (!isfinite(residual))    residual    = 0.0f;
    if (!isfinite(sigma_min))   sigma_min   = 0.0f;

    out->theta_hip_deg        = theta_hip;
    out->theta_thigh_deg      = theta_thigh;
    out->theta_knee_deg       = theta_knee;
    out->status               = status;
    out->flags                = flags;
    out->residual_mm          = residual;
    out->sigma_min_mm_per_rad = sigma_min;
    return status;
}


/* ════════════════════════════════════════════════════════════
 * 正运动学:三关节角 → 足端 (x, y, z)
 * ════════════════════════════════════════════════════════════ */
void leg_ik_fk(float theta_hip_deg, float theta_thigh_deg, float theta_knee_deg,
               float *x_mm, float *y_mm, float *z_mm) {
    float fx, l_yz_planar;
    planar_fk(theta_thigh_deg, theta_knee_deg, &fx, &l_yz_planar);
    float yz = l_yz_planar + LEG_IK_OFFSET_ABD_TO_PITCH_MM;
    float abd_rad = theta_hip_deg * DEG_TO_RAD;
    if (x_mm) *x_mm = fx;
    if (y_mm) *y_mm = yz * cosf(abd_rad);
    if (z_mm) *z_mm = yz * sinf(abd_rad);
}
