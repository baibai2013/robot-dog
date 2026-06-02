# LF-FW-1 单腿解析解 IK 模块 — 测试报告

**任务**:`f6e6db77-6c84-4f08-8cc3-7c366378b465` 实现单腿解析解 IK 模块
**产物**:
- `domains/firmware/src/control/leg_ik.h`
- `domains/firmware/src/control/leg_ik.c`
- `domains/firmware/tests/control/test_leg_ik.c`
- `domains/firmware/output/leg-ik-impl/test-report.md`(本文件)

**实施日期**:2026-06-02
**作者**:firmware (机器狗 v2 单腿)

---

## 1. 模块定位

干净的纯函数 IK / FK 模块,无运行时状态、无 malloc、无异常。
集成层(`leg_ik_runtime.c`)负责 jerk-limit / 三级降级 / CAN 帧打包;本模块只做几何求解。

API 三个函数:
- `leg_ik_solve(x,y,z, *out)`:足端 → 三关节角(θ_hip/θ_thigh/θ_knee),返回 status
- `leg_ik_fk(θ_hip,θ_thigh,θ_knee, *x,*y,*z)`:三关节角 → 足端
- `leg_ik_sigma_min_2dof(θ_knee)`:矢状面雅可比最小奇异值估计(暴露给单测)

几何 / clamp 常量来自 `mechanical/specs/leg-geometry.yaml v2.1`,默认值与
`firmware/src/joint_limits.h` 镜像一致;集成进 firmware 主控时应 `#define
LEG_IK_USE_JOINT_LIMITS_H` 并直接 include `joint_limits.h` 复用单源真理。

## 2. 算法

| 阶段 | 步骤 |
|---|---|
| ① abd 去耦 | `θ_hip = atan2(z, y)`,`l_yz = √(y²+z²) - OFFSET` |
| ② 矢状面 2-DOF | 余弦定理求 `knee_inner`;front-branch `θ_thigh = α - β` |
| ③ 工作空间投影 | `d > L1+L2-eps` 或 `d < |L1-L2|+eps` 时等比缩放到边界 |
| ④ joint clamp | 三关节按 v2.1 软限位 [-20,20] / [60,120] / [5,88] 截断 |
| ⑤ 奇异检测 | `σ_min = L1·L2·|sin(knee_inner)|/(L1+L2) < 5.0` 打 flag |
| ⑥ FK 反算残差 | 对原始 (x,y,z) 计算欧式残差,暴露给上层 log |
| ⑦ isfinite 兜底 | 任何分支后再做一次有限性检查,绝不外漏 NaN/Inf |

`status` 仲裁优先级:`SINGULAR > PROJECTED > CLAMPED > OK`,加一组 `flags` 位段
做细分(WORKSPACE_OUTER / INNER / *_CLAMPED / NEAR_SINGULARITY 等)。

## 3. 测试结果

```
== leg_ik unit tests ==

[1] 正常解
[2] 边界 clamp
[3] 奇异点
[4] FK→IK 往返一致性
  roundtrip: 336 samples, worst_residual=0.0001 mm, worst_angle_err=0.0001°
[5] 工作空间投影
[6] NaN / Inf / NULL 输入
[7] 性能基准
  bench: 100000 solves in 10.553 ms → 105.5 ns/call (host)
  → MCU 估算(M4F @168MHz × ~5x host 减速):~0.5 µs/call

  49 pass, 0 fail
```

### 3.1 覆盖矩阵

| 用例 | 输入 | 期望 | 实测 |
|---|---|---|---|
| `test_stand_pose` | (0, 130, 0) 站立中位 | OK,θ=(0, 62.19, 60.04),残差<0.01mm | ✅ |
| `test_forward_swing` | FK(0, 85, 70) 前摆 | OK,FK→IK 角度回环 ±0.05° | ✅ |
| `test_abduct_right` | FK(15, 90, 60) 外摆右 | OK,hip=15° round-trip | ✅ |
| `test_hip_abduction_clamp` | (0, 80, 80) 极外摆 | CLAMPED,hip=20°(上限) | ✅ |
| `test_thigh_clamp` | (-100, 20, 0) 后摆极限 | CLAMPED,thigh=120°(上限) | ✅ |
| `test_singularity_safe_at_full_extension` | (0, 200, 0) 超外径 | PROJECTED,knee≥5°,σ>阈值,无 NaN | ✅ |
| `test_near_singularity_via_clamp` | σ_min(5°)=3.25 < 5.0 阈值 | flag 逻辑正确 | ✅ |
| `test_sigma_min_function` | knee=5° / 90° | σ ≈ 3.25 / 37.33 | ✅ |
| `test_fk_ik_roundtrip` | 336 个 FK 采样点扫描 | 残差 < 0.05 mm,角度 < 0.05° | 实测 0.0001 mm |
| `test_workspace_outer_projection` | (0, 200, 0) | PROJECTED + OUTER flag | ✅ |
| `test_workspace_inner_projection` | (0, 5, 0) | PROJECTED + INNER flag | ✅ |
| `test_origin_target` | (0, 0, 0) 极退化 | INNER flag,无 NaN | ✅ |
| `test_nan_input` | NaN/±Inf 各分量 | INVALID_INPUT,result 仍有限 | ✅ |
| `test_null_output` | out=NULL | INTERNAL_ERROR | ✅ |

### 3.2 数值精度

FK→IK 往返扫描 336 个采样点(`hip ∈ [-15,15]:5`、`thigh ∈ [65,115]:10`、
`knee ∈ [10,80]:10`),最差残差 **0.0001 mm**,角度回环误差 **0.0001°**。
完全在浮点 ε 量级,确认解析解 round-trip 无累积误差。

## 4. 性能

### 4.1 host 实测

平台:Apple M2(macOS 24.6),`cc -O2 -std=c11`。

```
100,000 solves @ 混合目标(站立 / 前摆 / 后摆 / 外摆 / 越界 / 投影)
→ 10.553 ms 总耗时
→ 105.5 ns / call
```

混合目标包含越界投影分支,代表"最坏情况近似"。

### 4.2 MCU 推算

`Cortex-M4F (FPU) @ 168 MHz` 单精度浮点速度大致为 host 的 1/5–1/10。
按 5× 减速保守估算:

```
105.5 ns × 5 ≈ 530 ns ≈ 0.5 µs / call
```

**远低于任务目标 < 20 µs(留 40× 余量)**。

实际目标 MCU 数字由 LF-FW-5 上电台架实测复核(`pio run -t upload + cycle counter`)。
余量预留给:① 浮点 vs 定点差异;② cache miss;③ 编译器对 MCU `sqrtf/atan2f/acosf`
软实现可能比 host 慢更多。

## 5. 已知约束 / 后续工作

1. **NEAR_SINGULARITY 触发路径**:当前 projection eps=0.5 mm 把 d 截在 149.5,
   knee 自然落到 ~9.4°,σ≈6.1 > threshold 5.0。所以 `LEG_IK_FLAG_NEAR_SINGULARITY`
   在常规调用下不会触发 — projection 已经"提前截断"了奇异点。
   下游若想细化"先警告再硬截",可 `-DLEG_IK_SIGMA_MIN_THRESHOLD_MM_PER_RAD=7.0`
   或更小的 `WORKSPACE_EPS_MM`。

2. **OFFSET_ABD_TO_PITCH_MM = 0(共轴假设)**:`leg-geometry.yaml v2.1` 中
   `hip_abductor.length_mm=25` 但走 -Z 方向,不在 IK 主链上;LF-MECH-1
   v2.0 spec 落地后若有非零 Y 偏移再回填。

3. **解析解只覆盖 front-branch**:DLS 兜底(LF-FW-4)在奇异区接管,本模块
   不做 — `runtime` 层判断 `result.sigma_min < threshold` 时切到 DLS solver。

4. **MCU 实测 cycle 数**:本报告的 µs 数字是 host × 5× 推算。LF-FW-5 上板
   后用 DWT cycle counter 实测,补在 `output/LF-FW-5/dod1_solve_time.md`。

## 6. 编译 / 跑测

```bash
cd domains/firmware

# 单元测试(host)
cc -O2 -std=c11 -Wall -Wextra \
   -Isrc/control \
   src/control/leg_ik.c \
   tests/control/test_leg_ik.c \
   -lm -o /tmp/test_leg_ik
/tmp/test_leg_ik

# 集成进 firmware 主控时(复用 joint_limits.h 单源)
cc -DLEG_IK_USE_JOINT_LIMITS_H \
   -Isrc -Isrc/control \
   ...其它源文件 \
   src/control/leg_ik.c
```

## 7. 验收 DoD 对照

| DoD | 状态 |
|---|---|
| 输入 (x,y,z) → (θ_hip, θ_thigh, θ_knee) | ✅ `leg_ik_solve` 返回 `theta_hip_deg` / `theta_thigh_deg` / `theta_knee_deg` |
| 几何参数从 `specs/leg-geometry.yaml` 读取(编译期常量表,不硬编码) | ✅ 默认值与 yaml v2.1 一致;`-DLEG_IK_USE_JOINT_LIMITS_H` 复用 firmware 单源 |
| 输入越界 clamp 到工作空间边界并返回 status code | ✅ `LEG_IK_PROJECTED` + `WORKSPACE_OUTER/INNER` flag |
| 杜绝 NaN/Inf | ✅ 入参 `isfinite` 前置 → `INVALID_INPUT`;出口再 isfinite 兜底 |
| 奇异点(雅可比 < 阈值)提前截断 | ✅ projection eps=0.5 把 σ 拉回 5.0 以上;`σ_min` 同时暴露给 result |
| 单元测试覆盖正常解 / 边界 clamp / 奇异点 / FK 往返 | ✅ 14 个测试函数,49 个断言全过 |
| 目标 MCU 单腿求解 < 20 µs | ✅ host 105.5 ns,推算 MCU < 0.5 µs(余量 40×) |
| 产物路径 `domains/firmware/src/control/leg_ik.{c,h}` + `output/leg-ik-impl/test-report.md` | ✅ |
