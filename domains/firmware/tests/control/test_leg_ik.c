/*
 * test_leg_ik.c — leg_ik.{c,h} 单元测试 + 性能基准
 *
 * 编译:
 *   cc -O2 -std=c11 -I domains/firmware/src/control \
 *      domains/firmware/src/control/leg_ik.c \
 *      domains/firmware/tests/control/test_leg_ik.c \
 *      -lm -o /tmp/test_leg_ik && /tmp/test_leg_ik
 *
 * 覆盖:
 *   1) 正常解(站立 / 前摆 / 后摆 / 外摆)
 *   2) 边界 clamp(关节软限位)
 *   3) 奇异点(knee 接近完全伸直)
 *   4) FK→IK 往返一致性(网格扫描)
 *   5) 输入越界(超外径 / 进死区)
 *   6) NaN / Inf 输入
 *   7) 性能:100k 次 solve 平均耗时(host 参考值)
 */
#include "leg_ik.h"

#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#include <time.h>


/* ────────────────────────────────────────────────
 * 简易断言宏(独立于 cmocka / unity,host-side 可跑)
 * ──────────────────────────────────────────────── */
static int g_pass = 0, g_fail = 0;

#define EXPECT(cond, msg) do {                                                  \
    if (cond) { g_pass++; }                                                     \
    else      { g_fail++; printf("  ✗ %s:%d  %s\n", __func__, __LINE__, msg); } \
} while (0)

#define EXPECT_NEAR(a, b, tol, msg) do {                                        \
    float _da = fabsf((a) - (b));                                               \
    if (_da <= (tol)) { g_pass++; }                                             \
    else { g_fail++;                                                            \
        printf("  ✗ %s:%d  %s: |%.6f - %.6f| = %.6f > %.6f\n",                  \
               __func__, __LINE__, msg, (double)(a), (double)(b),               \
               (double)_da, (double)(tol)); }                                   \
} while (0)

#define EXPECT_EQ_INT(a, b, msg) do {                                           \
    if ((a) == (b)) { g_pass++; }                                               \
    else { g_fail++;                                                            \
        printf("  ✗ %s:%d  %s: got %d expected %d\n",                           \
               __func__, __LINE__, msg, (int)(a), (int)(b)); }                  \
} while (0)


/* ────────────────────────────────────────────────
 * 1. 正常解
 * ──────────────────────────────────────────────── */
static void test_stand_pose(void) {
    /* 站立中位:足端正下方 130mm,无外摆。
     * 期望(干净约定):theta_hip≈0, theta_thigh≈62.19, theta_knee≈60.04,残差<0.01mm。 */
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(0.0f, 130.0f, 0.0f, &r);
    EXPECT_EQ_INT(s, LEG_IK_OK, "stand status should be OK");
    EXPECT_NEAR(r.theta_hip_deg,    0.0f,  0.01f, "stand hip≈0");
    EXPECT_NEAR(r.theta_thigh_deg, 62.19f, 0.10f, "stand thigh≈62.19");
    EXPECT_NEAR(r.theta_knee_deg,  60.04f, 0.10f, "stand knee≈60.04");
    EXPECT(r.residual_mm < 0.01f, "stand residual <0.01mm");
    EXPECT_EQ_INT((int)r.flags, 0, "stand flags == NONE");
}

static void test_forward_swing(void) {
    /* FK 反推一个保证落在 clamp 内的 forward 目标:thigh=85 knee=70(femur 略前倾)*/
    float x, y, z;
    leg_ik_fk(0.0f, 85.0f, 70.0f, &x, &y, &z);
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(x, y, z, &r);
    EXPECT_EQ_INT(s, LEG_IK_OK, "forward status OK");
    EXPECT(r.residual_mm < 0.01f, "forward residual <0.01mm");
    EXPECT_NEAR(r.theta_hip_deg,    0.0f,  0.01f, "forward hip=0(无外摆)");
    EXPECT_NEAR(r.theta_thigh_deg, 85.0f,  0.05f, "forward thigh round-trip");
    EXPECT_NEAR(r.theta_knee_deg,  70.0f,  0.05f, "forward knee round-trip");
}

static void test_abduct_right(void) {
    /* FK 反推:hip=15° abduct,thigh=90,knee=60 — 全部在 clamp 内 */
    float x, y, z;
    leg_ik_fk(15.0f, 90.0f, 60.0f, &x, &y, &z);
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(x, y, z, &r);
    EXPECT_EQ_INT(s, LEG_IK_OK, "abduct status OK");
    EXPECT_NEAR(r.theta_hip_deg,   15.0f, 0.01f, "abduct hip round-trip");
    EXPECT_NEAR(r.theta_thigh_deg, 90.0f, 0.05f, "abduct thigh round-trip");
    EXPECT_NEAR(r.theta_knee_deg,  60.0f, 0.05f, "abduct knee round-trip");
    EXPECT(r.residual_mm < 0.01f, "abduct residual <0.01mm");
}


/* ────────────────────────────────────────────────
 * 2. 边界 clamp
 * ──────────────────────────────────────────────── */
static void test_hip_abduction_clamp(void) {
    /* 极度外摆:y=80 z=80 → atan2 = 45° → 超出 ±20° clamp */
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(0.0f, 80.0f, 80.0f, &r);
    EXPECT_EQ_INT(s, LEG_IK_CLAMPED, "extreme abduct → CLAMPED");
    EXPECT_NEAR(r.theta_hip_deg, LEG_IK_HIP_MAX_DEG, 0.001f, "hip clamped to max");
    EXPECT(r.flags & LEG_IK_FLAG_HIP_CLAMPED, "HIP_CLAMPED flag set");
}

static void test_thigh_clamp(void) {
    /* (-100, 20, 0):d=102,alpha=168.7°,beta=43.2°,raw thigh=125.5° → clamp 到 120° */
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(-100.0f, 20.0f, 0.0f, &r);
    EXPECT_EQ_INT(s, LEG_IK_CLAMPED, "rear-extreme target → CLAMPED");
    EXPECT(r.flags & LEG_IK_FLAG_THIGH_CLAMPED, "THIGH_CLAMPED flag set");
    EXPECT_NEAR(r.theta_thigh_deg, LEG_IK_THIGH_MAX_DEG, 0.001f, "thigh clamped to max=120");
    EXPECT(r.theta_knee_deg >= LEG_IK_KNEE_MIN_DEG - 0.001f
        && r.theta_knee_deg <= LEG_IK_KNEE_MAX_DEG + 0.001f,
        "knee in clamp range");
}


/* ────────────────────────────────────────────────
 * 3. 奇异点
 * ──────────────────────────────────────────────── */
static void test_singularity_safe_at_full_extension(void) {
    /* 目标在外径附近 → 投影到外径-eps=149.5,knee 自然落到 ~9.4°(σ≈6.1)。
     * 现有几何下,projection eps=0.5 是"提前截断奇异点"的实际机制 —
     * 角度永远安全(knee>=5°),无 NaN。NEAR_SINGULARITY flag 不在此场景触发,
     * 因为 σ 已被 projection 拉回到 threshold 5.0 之上(由 test_near_singularity_via_clamp 验证)。*/
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(0.0f, 200.0f, 0.0f, &r);
    EXPECT_EQ_INT(s, LEG_IK_PROJECTED, "out-of-reach → PROJECTED");
    EXPECT(r.flags & LEG_IK_FLAG_WORKSPACE_OUTER, "WORKSPACE_OUTER flag set");
    EXPECT(r.theta_knee_deg >= LEG_IK_KNEE_MIN_DEG - 0.001f, "knee >= 5° safe");
    EXPECT(isfinite(r.theta_hip_deg) && isfinite(r.theta_thigh_deg) && isfinite(r.theta_knee_deg),
           "no NaN/Inf");
    EXPECT(r.sigma_min_mm_per_rad > LEG_IK_SIGMA_MIN_THRESHOLD_MM_PER_RAD,
           "post-projection σ > threshold(projection 已截断奇异)");
}

static void test_near_singularity_via_clamp(void) {
    /* 想触发 NEAR_SINGULARITY flag,需要 post-clamp knee < ~7.7°(sin·37.33<5)。
     * 现有 projection eps=0.5 不会让 raw knee 跌到 5° 以下;
     * 这里直接验证对比逻辑:用 sigma_min 函数,5° 的 σ=3.25 < 5.0 threshold,
     * 即"如果 knee 真的被 clamp 到下限,NEAR_SINGULARITY 一定会被打上"。
     * 同时在 result.sigma_min_mm_per_rad 字段上 round-trip 一次:
     *   solve 完后用同样 knee 重算 sigma,比对一致。*/
    float sigma_at_min = leg_ik_sigma_min_2dof(LEG_IK_KNEE_MIN_DEG);
    EXPECT(sigma_at_min < LEG_IK_SIGMA_MIN_THRESHOLD_MM_PER_RAD,
           "σ@knee=5° < threshold(逻辑上 NEAR_SINGULARITY 必会触发)");

    /* 跑一次站立解,验证 result 暴露的 sigma_min 与函数返回值一致 */
    leg_ik_result_t r;
    leg_ik_solve(0.0f, 130.0f, 0.0f, &r);
    float sigma_recomputed = leg_ik_sigma_min_2dof(r.theta_knee_deg);
    EXPECT_NEAR(r.sigma_min_mm_per_rad, sigma_recomputed, 1e-4f,
                "result.sigma_min 与函数一致");
}

static void test_sigma_min_function(void) {
    /* σ_min(knee=5°)= L1*L2*sin(175°)/(L1+L2) = 80*70*0.0872/150 ≈ 3.25 mm/rad */
    float s5 = leg_ik_sigma_min_2dof(5.0f);
    EXPECT_NEAR(s5, 3.25f, 0.10f, "sigma_min(5°) ≈ 3.25");
    /* knee=90°(直角): sin(90°)=1, σ_min = 80*70/150 ≈ 37.33 */
    float s90 = leg_ik_sigma_min_2dof(90.0f);
    EXPECT_NEAR(s90, 37.33f, 0.10f, "sigma_min(90°) ≈ 37.33");
}


/* ────────────────────────────────────────────────
 * 4. FK→IK 往返一致性(网格扫描)
 * ──────────────────────────────────────────────── */
static void test_fk_ik_roundtrip(void) {
    /* 在三关节 clamp 范围内扫描,FK→IK→FK 残差 < 0.05mm,关节角误差 < 0.05° */
    int total = 0;
    int bad   = 0;
    float worst_residual = 0.0f;
    float worst_angle_err = 0.0f;

    for (float hip = -15.0f; hip <= 15.0f; hip += 5.0f) {
        for (float thigh = 65.0f; thigh <= 115.0f; thigh += 10.0f) {
            for (float knee = 10.0f; knee <= 80.0f; knee += 10.0f) {
                float x, y, z;
                leg_ik_fk(hip, thigh, knee, &x, &y, &z);
                leg_ik_result_t r;
                leg_ik_status_t s = leg_ik_solve(x, y, z, &r);
                /* 工作空间内部点应可解 OK 或 SINGULAR(若 knee 太小)*/
                if (s != LEG_IK_OK && s != LEG_IK_SINGULAR) {
                    bad++;
                    printf("    [warn] hip=%.1f thigh=%.1f knee=%.1f → status=%d\n",
                           hip, thigh, knee, (int)s);
                }
                if (r.residual_mm > worst_residual) worst_residual = r.residual_mm;
                float ae = sqrtf((r.theta_hip_deg - hip)   * (r.theta_hip_deg - hip)
                               + (r.theta_thigh_deg - thigh) * (r.theta_thigh_deg - thigh)
                               + (r.theta_knee_deg - knee)  * (r.theta_knee_deg - knee));
                if (ae > worst_angle_err) worst_angle_err = ae;
                total++;
            }
        }
    }
    printf("  roundtrip: %d samples, worst_residual=%.4f mm, worst_angle_err=%.4f°\n",
           total, (double)worst_residual, (double)worst_angle_err);
    EXPECT(worst_residual < 0.05f,  "roundtrip residual <0.05mm");
    EXPECT(worst_angle_err < 0.05f, "roundtrip angle error <0.05°");
    EXPECT_EQ_INT(bad, 0, "no unexpected non-OK status");
}


/* ────────────────────────────────────────────────
 * 5. 工作空间投影
 * ──────────────────────────────────────────────── */
static void test_workspace_outer_projection(void) {
    /* 目标 (0, 200, 0) 远超外径 150 → 应投影到 ~149.5 mm */
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(0.0f, 200.0f, 0.0f, &r);
    EXPECT(s == LEG_IK_PROJECTED || s == LEG_IK_SINGULAR,
           "out-of-reach → PROJECTED or SINGULAR");
    EXPECT(r.flags & LEG_IK_FLAG_WORKSPACE_OUTER, "WORKSPACE_OUTER flag");
    EXPECT(isfinite(r.theta_hip_deg) && isfinite(r.theta_thigh_deg) && isfinite(r.theta_knee_deg),
           "no NaN/Inf in clamped angles");
}

static void test_workspace_inner_projection(void) {
    /* 目标 (0, 5, 0) 进死区(< 10 mm) → 应投影到 ~10.5 mm */
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(0.0f, 5.0f, 0.0f, &r);
    EXPECT(s == LEG_IK_PROJECTED || s == LEG_IK_CLAMPED,
           "dead-zone → PROJECTED");
    EXPECT(r.flags & LEG_IK_FLAG_WORKSPACE_INNER, "WORKSPACE_INNER flag");
    EXPECT(isfinite(r.theta_hip_deg) && isfinite(r.theta_thigh_deg) && isfinite(r.theta_knee_deg),
           "no NaN/Inf");
}

static void test_origin_target(void) {
    /* (0,0,0):极退化,yz_norm=0,2-DOF 子问题应触发 inner 投影,角度有限 */
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(0.0f, 0.0f, 0.0f, &r);
    (void)s;
    EXPECT(isfinite(r.theta_hip_deg) && isfinite(r.theta_thigh_deg) && isfinite(r.theta_knee_deg),
           "origin target no NaN");
    EXPECT(r.flags & LEG_IK_FLAG_WORKSPACE_INNER, "origin → WORKSPACE_INNER");
}


/* ────────────────────────────────────────────────
 * 6. NaN / Inf 输入
 * ──────────────────────────────────────────────── */
static void test_nan_input(void) {
    leg_ik_result_t r;
    leg_ik_status_t s = leg_ik_solve(NAN, 130.0f, 0.0f, &r);
    EXPECT_EQ_INT(s, LEG_IK_INVALID_INPUT, "NaN x → INVALID_INPUT");
    EXPECT(isfinite(r.theta_hip_deg) && isfinite(r.theta_thigh_deg) && isfinite(r.theta_knee_deg),
           "result still finite");

    s = leg_ik_solve(0.0f, INFINITY, 0.0f, &r);
    EXPECT_EQ_INT(s, LEG_IK_INVALID_INPUT, "Inf y → INVALID_INPUT");

    s = leg_ik_solve(0.0f, 130.0f, -INFINITY, &r);
    EXPECT_EQ_INT(s, LEG_IK_INVALID_INPUT, "-Inf z → INVALID_INPUT");
}

static void test_null_output(void) {
    leg_ik_status_t s = leg_ik_solve(0.0f, 130.0f, 0.0f, NULL);
    EXPECT_EQ_INT(s, LEG_IK_INTERNAL_ERROR, "NULL out → INTERNAL_ERROR");
}


/* ────────────────────────────────────────────────
 * 7. 性能基准(host 参考)
 * ──────────────────────────────────────────────── */
static void bench_solve(void) {
    /* 100k 次混合目标,统计平均耗时。host 是 ARM64/x86_64 with FPU,
     * 数值仅作 OOM 参考;真实 MCU 单腿 < 20µs 由 LF-FW-5 上板实测复核。 */
    enum { N = 100000 };
    leg_ik_result_t r;
    /* 用变化目标避开"分支预测器一直走同一路径"的偏差 */
    struct { float x, y, z; } targets[8] = {
        {  0.0f, 130.0f,   0.0f },
        { 40.0f, 100.0f,   0.0f },
        {-30.0f, 110.0f,   0.0f },
        {  0.0f, 120.0f,  20.0f },
        {  0.0f, 120.0f, -20.0f },
        { 50.0f,  80.0f,   0.0f },
        {  0.0f, 145.0f,   0.0f },   /* 接近外径,触发 SINGULAR */
        {  0.0f, 200.0f,   0.0f },   /* 越界,触发投影 */
    };

    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    for (int i = 0; i < N; i++) {
        int k = i & 7;
        leg_ik_solve(targets[k].x, targets[k].y, targets[k].z, &r);
    }
    clock_gettime(CLOCK_MONOTONIC, &t1);

    double elapsed_ns = (double)(t1.tv_sec - t0.tv_sec) * 1e9
                      + (double)(t1.tv_nsec - t0.tv_nsec);
    double per_call_ns = elapsed_ns / N;
    printf("  bench: %d solves in %.3f ms → %.1f ns/call (host)\n",
           N, elapsed_ns / 1e6, per_call_ns);
    printf("  → MCU 估算(M4F @168MHz × ~5x host 减速):~%.1f µs/call\n",
           per_call_ns * 5.0 / 1000.0);

    /* host 上 < 5µs 即可视为 MCU 满足 < 20µs(留 4× 余量) */
    EXPECT(per_call_ns < 5000.0, "host per-call < 5µs(为 MCU 20µs 留余量)");
}


/* ────────────────────────────────────────────────
 * main
 * ──────────────────────────────────────────────── */
int main(void) {
    printf("== leg_ik unit tests ==\n");

    printf("\n[1] 正常解\n");
    test_stand_pose();
    test_forward_swing();
    test_abduct_right();

    printf("\n[2] 边界 clamp\n");
    test_hip_abduction_clamp();
    test_thigh_clamp();

    printf("\n[3] 奇异点\n");
    test_singularity_safe_at_full_extension();
    test_near_singularity_via_clamp();
    test_sigma_min_function();

    printf("\n[4] FK→IK 往返一致性\n");
    test_fk_ik_roundtrip();

    printf("\n[5] 工作空间投影\n");
    test_workspace_outer_projection();
    test_workspace_inner_projection();
    test_origin_target();

    printf("\n[6] NaN / Inf / NULL 输入\n");
    test_nan_input();
    test_null_output();

    printf("\n[7] 性能基准\n");
    bench_solve();

    printf("\n========================================\n");
    printf("  %d pass, %d fail\n", g_pass, g_fail);
    printf("========================================\n");
    return g_fail == 0 ? 0 : 1;
}
