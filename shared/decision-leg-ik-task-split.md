# OPEN-03 共识:子/主 MCU IK 任务划分

**ID**: DEC-OPEN-03
**Status**: 🟢 已会签 — firmware(大头) v0.1 起草 + algorithm(喵喵球) v0.2 回填确认
**Owner**: firmware(大头) + algorithm(喵喵球)
**Deadline**: 2026-05-29
**Date**: 2026-05-21
**Anchor**: `shared/plan-leg-lf-v2.md` OPEN-03;`firmware/output/ik-constraints-spec/ik_constraints.md` §3

## 1. 背景与冲突点

`ik-constraints-spec` §3 是 v1 设计,假设单 MCU(ESP32-S3),写的是 "每腿 MCU 本地 IK 求解"。
v2 plan 引入 "主控 ESP32-S3 + 4× 腿子 MCU" 双层架构后,IK 求解到底放主控还是子 MCU 没有明确,本文件锁定。

## 2. 提案(firmware 视角)

| 层 | 职责 | 频率 | 不做什么 |
|---|---|---:|---|
| **主控 ESP32-S3** | 步态状态机 / 笛卡尔轨迹规划 / **3-DOF IK 解算** / **jerk L1+L2 限幅** / V_bus L3 监测 | 250 Hz | 不直接控电机 |
| **腿子 MCU**(×4) | 三相 FOC 闭环 / AS5047P SPI 读角 / 电流环 PI / 关节级安全保护(过流/过温/超速) | FOC 20 kHz,位置环 1–4 kHz | **不做 IK**、不做笛卡尔规划、不知道整腿姿态 |

## 3. CAN-FD 接口(简版,详版见 `firmware/specs/can-fd-frames.md`)

```
主控 ──(下行 250 Hz)──→ 腿子 MCU
   payload: (joint_id, θ_cmd, ω_cmd_ff, τ_cmd_ff, ts)
   即:关节角命令 + 速度前馈 + 力矩前馈 + 时间戳

主控 ←──(上行 1 kHz)── 腿子 MCU
   payload: (joint_id, θ_meas, ω_meas, i_q_meas, fault_bits, ts)
```

主控不下发"足端目标"给子 MCU。足端坐标只在主控 IK 模块内部存在。

## 4. 设计依据

1. **算力**:ESP32-S3 单腿 IK 解析路径 < 20 µs(`ik_constraints` §3.2 实测),4 腿串行 < 80 µs / 4 ms 周期 = 2% 占用。完全装得下,不需要下放。
2. **一致性**:gait planner 与 IK 同住主控 ⇒ 不存在 "主控想让足端 (x,y,z) 但子 MCU 解析后 clamp 到别的位置,主控不知" 这类信息丢失。
3. **子 MCU 简化**:子 MCU 不需要存几何参数表 / 不需要算雅可比 / 不需要 DLS。只跑通用 FOC + 角度环,任何厂家的 STM32G4/GD32C103/RP2040 实现都能跑,不绑死特定 MCU 资源(对应 R2 备件策略)。
4. **故障隔离**:子 MCU 失联 → 主控可以发 hold/safe 命令(关节锁死)而不必关心 IK 状态;子 MCU 自检故障 → 直接 fault_bits 上报,主控按腿降级。
5. **与 sim 接口对齐**:`simulation/output/ik-interface-design/ik_interface.md` 的 `solve_ik_2dof / 3dof` 是纯函数,显式假设 "调用方持有上一周期关节角"。这个调用方必然是主控(只有主控同时握有 (足端目标, 上一周期 q));放子 MCU 反而违反纯函数契约。

## 5. 风险与备选

| 风险 | 应对 |
|---|---|
| 主控算力余量不足(未来加视觉 / 复杂步态) | 子 MCU 预留 IK 接口位(CAN ID 段 0x500–0x5FF),后期可加 "足端模式" 下放,不改协议 |
| 主控 → 子 MCU CAN 抖动导致控制环卡顿 | 子 MCU 在 100 ms 无下行命令时进 hold(τ=0,角度保持),主控 watchdog 触发重连 |
| jerk 限幅在主控做,子 MCU 仍可能被瞬时大位差激发振荡 | jerk 限幅本就**保证** Δθ ≤ ω_max·dt(2°@250Hz),子 MCU 位置环只需匹配同样的 ω_max,不会被惊到 |

## 6. 命名与 ID 段(给 LF-FW-2 用)

- 节点:`MASTER=0x10`,`LEG_FL=0x20`,`LEG_FR=0x21`,`LEG_RL=0x22`,`LEG_RR=0x23`
- CAN ID 段:
  - `0x100–0x1FF`:主控 → 子 MCU 关节命令(下行)
  - `0x200–0x2FF`:子 MCU → 主控 关节状态(上行)
  - `0x300–0x3FF`:主控 → 子 MCU 控制命令(模式切换 / 标定 / 故障复位)
  - `0x400–0x4FF`:子 MCU → 主控 错误/事件
  - `0x500–0x5FF`:**预留**(将来 IK 下放或样条段下发)

## 7. 待 algorithm 确认事项

- [x] §2 "子 MCU 不做 IK" 是否接受 — 还是希望保留 "样条段下发 + 子 MCU 内插" 的备选?
  **algorithm 回**:**接受**。三个理由:
  (a) `ik-interface-design/ik_interface.md` §3 函数签名要求调用方持有 `(target_x, target_y, q_*_now, last_solver_path)`,这四样只在主控同时存在。子 MCU 即使下放,也得反向上行 `last_solver_path` 给主控做下一周期 hysteresis,链路反而变复杂。
  (b) v2 单腿原型 DEC-06 已锁 "DLS 不做"(`dls-trigger-rate` 触发率 < 5%),解析路径 < 20 µs 在主控跑完全无负担。
  (c) 0x500–0x5FF 预留给"样条段下发"留作 v3 整机 + 视觉规划阶段的可选优化 — 那时主控被视觉/复杂步态吃满,把跨周期内插下放子 MCU 才有意义。**v2 单腿原型不开此口**。

- [x] 关节命令下行频率 250 Hz 是否够 — algorithm 当前跑的步态周期是多少?
  **algorithm 回**:**250 Hz 够,且有 60× 余量**。
  当前 trot/bound 步态 `freq_hz = 2.0 Hz`(`simulation/output/leg-torque-profile-v1/gait.py`,周期 0.5 s,主频 2/4 Hz)。Nyquist 下限 8 Hz,工程惯例 10× 即 ≥ 20 Hz 即可,250 Hz 远超。
  v3 视觉 + 复杂步态预期上限 ≤ 5 Hz 步频,250 Hz 仍 50× 余量。
  **不要降到 200 Hz 以下** — `ik-interface-design` §7.5 默认 `dt_s = 0.01`(100 Hz),按 250 Hz 重设 `dt_s = 0.004` 后单步 ω·dt = 0.8°,刚好覆盖 MG996R 实测带载 200°/s 的 1.6× 余量;再降会让单步增量 ≥ 1°,jerk-limit 触发率上升。

- [x] 力矩前馈 `τ_cmd_ff` 由谁算?如果 algorithm 跑动力学补偿,前馈值怎么和 IK 一起打包?
  **algorithm 回**:**主控算 τ_ff,与 (θ_cmd, ω_cmd_ff) 同帧下发**。
  数据通路(主控内,250 Hz tick):
  ```
  gait planner → 笛卡尔轨迹 (x_d, ẋ_d, ẍ_d)
       ↓
  IK 模块  → q_d  (本 spec 的 solve_ik_3dof)
       ↓
  解析雅可比 J(q_d) → ω_cmd_ff = J⁻¹ · ẋ_d
       ↓
  逆动力学 RNEA(URDF=`leg_left_v2.urdf`) → τ_ff = M(q)q̈ + C(q,q̇)q̇ + g(q)
       ↓
  CAN 帧 (joint_id, θ_cmd=q_d, ω_cmd_ff, τ_cmd_ff, ts) → 子 MCU
  ```
  三条理由:
  (a) RNEA 需要全腿 (q, q̇, q̈) 与 hip_abduction 姿态,子 MCU 不掌握。
  (b) τ_ff 是电流环参考的前馈量,子 MCU 把它直接转 `i_q_ref_ff = τ_ff / k_t`,叠加位置环 PI 输出即可,不需要懂动力学。
  (c) IK 与 RNEA 共用 URDF 和几何常量,放主控只 import 一次 `leg_left_v2.urdf`。
  **算力**:RNEA 单腿 4 ms 周期 < 50 µs(ESP32-S3 单精度 FPU),4 腿 200 µs / 4 ms = 5%,加上 IK 总占用 < 7%。**装得下,本 spec 不下放**。
  **v2 原型阶段**:`τ_ff = 0` 也允许 — 仅跑站立保持 / 抬腿 / 收腿 5 周期,纯位置环够用。RNEA 留作 LF-FW-4 子任务的可选项,不阻塞 LF-FW-5 台架交付。

- [x] §6 ID 段是否冲突 algorithm 想保留的诊断/调试通道?
  **algorithm 回**:**不冲突,补一段建议**。
  algorithm 在仿真侧需要在线读 `(σ_min, ik_status, fk_residual_mm, jerk_hits)` 做 `LF-ALGO-4` 台架预演与回放,建议在 `0x600–0x6FF` 段开 "diagnostic stream"(主控 → debug host,可走 USB-CDC/Wi-Fi,**不占 CAN**),与 0x200–0x2FF 关节状态分开。
  CAN 帧只保留 `0x400–0x4FF` 错误/事件就够,`ik_status` 走 0x4xx fault_bits 的子字段(8-bit 编码 IK 状态码,`solver_path` 作为 2-bit 子字段)。

### 7.5 algorithm 追加意见(非阻塞,建议落到 spec)

1. **jerk 限幅分两层**(避免概念混淆):
   - 笛卡尔规划层(主控)做**真 jerk 整形**(S-curve / minimum-jerk),负责 §2 表里的 "jerk L1+L2 限幅"。
   - IK 模块(主控,即 `solve_ik_3dof`)在最末端做**单步关节增量限位**(一阶 ω·dt clamp,`ik-interface-design` §7.5),是硬安全门,语义≠数学 jerk。
   两层串联,不重叠。**建议本 spec §2 表中把 "jerk L1+L2 限幅" 拆写为 "笛卡尔轨迹 jerk 整形(L1+L2)+ IK 单步 ω·dt clamp(执行级)"** 防误读。

2. **子 MCU 关节级速度保护阈值要 ≥ 主控 IK 的 ω_max**(防 double-clamp):
   - 主控 IK ω_hip/knee_max = 200°/s(MG996R 余量,BLDC v2 阶段需复核到 ~600°/s)。
   - 子 MCU 位置环速度上限若 < 主控 ω_max,会出现 "IK 已限到 200°/s → 子 MCU 又限到 150°/s",上层规划无法预测残差。
   - 建议:子 MCU 位置环速度保护取 1.2 × 主控 ω_max(留迟滞窗,只在主控限幅失效时兜底)。**应作为 §2 表的隐含契约写进 LF-FW-3 子 MCU 固件常量**。

3. **CAN 下行帧的 `ts` 字段建议**:用 32-bit 主控全局 tick(250 Hz × 4 字节 ≈ 8 个月不溢出),子 MCU 上行 `θ_meas` 同 ts 回带,供主控做闭环时延辨识(应 < 4 ms,超过即 watchdog)。

## 8. 决策记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-21 | v0.1 | firmware(大头) 起草 |
| 2026-05-21 | v0.2 | algorithm(喵喵球) 会签:§2 接受,§7 全部回填(IK 主控、τ_ff 主控、250 Hz 够、ID 段不冲突),追加 §7.5 三条非阻塞建议(jerk 分层语义/子 MCU 速度保护阈值/ts 时间戳) |
