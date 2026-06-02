# LF-FW-5 DoD-3:sim 同步 real 同一组足端轨迹,关节角 RMSE < 1°

**口径**:`shared/plan-leg-lf-v2.md §10.3 DoD-3`
**Owner**: firmware (小布丁) + simulation (喵喵球)联合
**前置依赖**:`LF-FW-6` calibration_hash 必须在两端一致(否则 sim/real 标定零位差异本身就 > 1°)
**Status**: methodology v0.1 — 实测数据待 7075 件回件(~6/12)+ AS5047P 标定完成后跑

---

## 1. 验收口径

> sim 同步 real 同一组足端轨迹,关节角 RMSE < 1°(依赖 §10.2 calibration_hash 完成)

含义解析:
- **"同一组足端轨迹"** = 一段确定性的脚尖目标序列 `(x_i, y_i, z_i)`,sim 和 real 同时回放。
- **"关节角"** = `(hip_abd, hip_pitch, knee)` × 时间序列,sim 用 PyBullet 推、real 用 AS5047P 反馈。
- **"RMSE < 1°"** = 三关节 RMSE 各自 < 1°(per-joint),不是合成 RMSE。
- **"依赖 calibration_hash"** = sim 加载 yaml 必须与 real 烤进固件的 hash 一致;不一致则零位偏差混进 RMSE,本指标失效。

---

## 2. 轨迹设计

LF-FW-5 台架 e2e 跑通的"站立 → 抬腿 → 收腿 5 周期"基础上,叠加一组**确定性**轨迹:

| 段 | 时长 | 足端轨迹 | 触发的 DoF |
|---|---|---|---|
| 站立保持 | 2 s | `(0, 130, 0)` 恒定 | 全静止,基线 |
| 矢状面前后摆 | 2 s | `x = 50·sin(2π·t)`,y=130, z=0 | 仅 hip_pitch + knee |
| 冠状面外摆 | 2 s | x=0, y=130, `z = 30·sin(2π·t)` | 仅 hip_abduction |
| 圆形轨迹 | 2 s | x=40·cos, y=130-20·sin, z=20·sin | 三关节联动 |
| 抬腿收腿 | 2 s | y 从 130 → 80 → 130 | 关节角大幅变化 |

总 10 秒 × 250Hz = 2500 采样点。

数据集冻结为 `output/LF-FW-5/trajectory_2500.json`,sim 和 real 都吃这一份。

---

## 3. 数据采集

### 3.1 real(台架)

- AS5047P × 3 通过 SPI 读 14-bit 角度 → 解算成 deg → 与 IK 命令时间对齐
- 采样率 250 Hz(与控制环同频)
- 落到 `output/LF-FW-5/real_joint_log.csv`,字段 `t_ms, hip_abd_cmd, hip_abd_meas, hip_pitch_cmd, hip_pitch_meas, knee_cmd, knee_meas`

### 3.2 sim(LF-ALGO-4)

- PyBullet 加载 `simulation/models/leg_left_v2.urdf`(LF-ALGO-2 产物,与 yaml 同源)
- 主动施加同样 trajectory_2500.json 的足端目标,记录每 tick 的 sim 关节角
- 落 `simulation/output/LF-ALGO-4-leg-bench/sim_joint_log.csv`,字段同上

### 3.3 时间对齐

两端日志时间戳必须毫秒级对齐:
- 共用同一份 trajectory_2500.json + 共用 tick 计数器(0..2499)
- 不依赖物理时钟,而是 tick index — sim 跑得多快无所谓,只比同一 tick 的关节角

---

## 4. RMSE 计算

```python
# output/LF-FW-5/compute_rmse.py(待落)
import math, csv

real = load("real_joint_log.csv")
sim  = load("sim_joint_log.csv")
assert len(real) == len(sim) == 2500

for j in ("hip_abd", "hip_pitch", "knee"):
    diffs = [r[j+"_meas"] - s[j+"_meas"] for r, s in zip(real, sim)]
    rmse = math.sqrt(sum(d*d for d in diffs) / len(diffs))
    print(f"{j} RMSE = {rmse:.3f} deg")

# verdict: 三个 RMSE 必须都 < 1.0,有一个超就 FAIL
```

输出 `output/LF-FW-5/dod3_report.json`:

```json
{
  "n_samples": 2500,
  "rmse_deg": {
    "hip_abd":   0.42,
    "hip_pitch": 0.71,
    "knee":      0.58
  },
  "verdict": "PASS",
  "calibration_hash_used": "0e38892daf925a22..."
}
```

---

## 5. 当前阻塞

- **B1**:7075-T6 件未到位(LF-MECH-5 deadline 6/12)→ 台架物理腿不存在
- **B2**:AS5047P 磁铁压入孔同轴度 ≤ 0.25mm 是 spec 要求,实际打样件需复验
- **B3**:LF-ALGO-4 PyBullet 仿真未跑(deadline 6/12)
- **B4**:LF-FW-6 calibration_hash 链路未联调(本任务前置)

按时序:6/05 LF-FW-6 cal_hash 通信打通 → 6/12 7075 件回 + LF-ALGO-4 sim ready → 6/13~6/16 同步采样 → 6/18 出 dod3_report.json。

---

## 6. RMSE 不达标的处理预案

| 单关节 RMSE | 可能原因 | 应对 |
|---|---|---|
| 1° ~ 2° | AS5047P 标定零位偏差,FOC 闭环响应延迟 | 重新过 cal_hash 流程 + 检查 FOC PI 增益 |
| > 2° | 几何参数错(L1/L2 与 sim 不一致),或 abductor 偏置 OFFSET_ABD_TO_PITCH_MM 还没回填 | 回查 leg-geometry.yaml 和 ik_3dof.py 常量(本任务定为 0,LF-MECH-1 已落 25mm,需更新) |
| > 5° | 角度系约定不一致(舵机角 vs 电机角混用) | 走 ECO,sim 与 firmware 必须用同一份角度系 |

> **注**:当前 `firmware/algo/ik_3dof.py:65` 的 `OFFSET_ABD_TO_PITCH_MM = 0.0` 是占位,正确值是 leg-geometry.yaml v2.0 的 `links.hip_abductor.length_mm = 25`。
> LF-FW-1(deadline 5/29)落 IK 常量时必须把这条同步过去,否则 DoD-3 RMSE 会被这 25mm 占位错误污染。
> **已记入 LF-FW-1 我自己的 todo**。

---

## 7. 变更记录
- 2026-05-21 v0.1 firmware 起草。实测数据待联调期(6/13~6/16)回填。
