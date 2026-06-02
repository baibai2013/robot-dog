# CAN-FD 帧格式规范 — 主控 ↔ 腿子 MCU

**Spec ID**: `can-fd-frames-v1`
**Owner**: firmware(大头)
**Date**: 2026-05-21
**Task**: LF-FW-2(`shared/plan-leg-lf-v2.md`,deadline 2026-06-02)
**Status**: 🟡 v1 draft — 等 hardware LF-HW-1 子 MCU 选型(5/29)后冻结电气参数;协议层已与 algorithm 会签
**会签**:
  - firmware(大头) — 起草
  - algorithm(喵喵球) — `shared/decision-leg-ik-task-split.md` v0.2 已会签

## 0. 范围与非目标

本 spec 定义 **主控 ESP32-S3 ↔ 4× 腿子 MCU** 的 CAN-FD 物理/链路/应用层帧格式,
覆盖任务划分(OPEN-03 已锁):

| 链路 | 内容 | 频率 |
|---|---|---:|
| 主控 → 腿子 MCU | 关节命令(θ_cmd / ω_ff / τ_ff)、模式切换、标定 | 250 Hz / 突发 |
| 腿子 MCU → 主控 | 关节状态(θ_meas / ω_meas / i_q / fault)、错误事件 | 1 kHz / 异步 |

**不在本 spec**:
- ❌ 主控 ↔ 上位机(Wi-Fi / USB-CDC / debug stream),走 `0x600–0x6FF` diagnostic 段(见 OPEN-03 §7),不占 CAN。
- ❌ 主控 ↔ 主控间多机协调,本机只单 master。
- ❌ FOC 内部寄存器协议(子 MCU 内部 SPI/UART 调试口)。

## 1. 物理 / 链路层

| 项 | 值 | 备注 |
|---|---|---|
| 协议 | **CAN-FD ISO 11898-1:2015** | 不向后兼容 Classic CAN |
| 仲裁段速率 | 1 Mbps | 与经典 CAN 兼容,所有 SOF / 仲裁 ID / RTR 段都按 1 Mbps |
| 数据段速率 | **2 Mbps** | FD 加速段,数据段 + CRC + ACK 全部 |
| 帧格式 | FD,CAN ID 11-bit(标准帧) | 11-bit ID 提供 2048 个 ID,本 spec 只用 0x100–0x6FF;不需要 29-bit |
| 数据长度 | DLC ∈ {0,1,…,8,12,16,20,24,32,48,**64**} | FD 最大 64B;本 spec 默认每帧 ≤ 8B(便于跨 Classic 网关调试),长帧用于标定/参数表 |
| 收发器 | **TCAN1042HV-Q1**(主控)+ 子 MCU 板载 | `electronics/output/encoder-can-eval/` 推荐 |
| 终端电阻 | 总线两端 120 Ω | 4 腿菊花链拓扑,主控在一端,RR 腿在另一端 |
| 总线长度 | < 1.5 m(整机布线) | 2 Mbps 数据段下 derate 系数 0.6,留余量 |
| Bit timing | 仲裁段 SP=80%,数据段 SP=70% | 所有节点同 |
| 链路负载预算 | < 30%(留 70% 突发余量) | 计算见 §6 |

## 2. 节点 ID 与角色

(与 `shared/decision-leg-ik-task-split.md` §6 一致,这里是 CAN ID 段不是 node ID,但保留命名映射)

| 节点 | Node ID | 角色 |
|---|---:|---|
| MASTER | 0x10 | 主控 ESP32-S3 — IK / 步态 / jerk 限幅 / V_bus 监测 |
| LEG_FL | 0x20 | 左前腿子 MCU(本 spec 主对象) |
| LEG_FR | 0x21 | 右前腿子 MCU |
| LEG_RL | 0x22 | 左后腿子 MCU |
| LEG_RR | 0x23 | 右后腿子 MCU |

## 3. CAN ID 段总览

| ID 段 | 方向 | 用途 | 帧长 | 频率 |
|---|---|---|---:|---:|
| `0x000`–`0x0FF` | 主→子(广播) | 启动期 / 安全校验(最高优先级) | ≤ 64 B | 启动期一次 / 突发 |
| `0x100`–`0x1FF` | 主→子 | 关节命令(整腿 3 关节打包) | 16 B | 250 Hz |
| `0x200`–`0x2FF` | 子→主 | 关节状态(整腿 3 关节打包) | 24 B | 1 kHz |
| `0x300`–`0x3FF` | 主→子 | 控制命令(模式切换 / 标定 / 故障复位 / 时间同步) | 4–48 B | 突发 |
| `0x400`–`0x4FF` | 子→主 | 错误事件 / 启动消息 | 8 B | 异步 |
| `0x500`–`0x5FF` | 主→子 | **预留**(将来 IK 下放 / 样条段下发) | — | — |
| `0x600`–`0x6FF` | — | **不走 CAN**:主控调试输出走 USB-CDC / Wi-Fi | — | — |

**ID 计算公式**:`CAN_ID = base_id + leg_offset`,其中 `leg_offset = node_id − 0x20`(LEG_FL=0, LEG_FR=1, LEG_RL=2, LEG_RR=3)。
仲裁优先级:LEG_FL 最高,LEG_RR 最低 — v2 单腿原型只跑 LF,无优先级冲突。

## 4. 帧格式定义

> 所有多字节字段一律 **little-endian**,与 ESP32 / 主流 ARM Cortex-M 原生字节序一致。
> 时间戳 `ts` 一律用主控全局 32-bit tick(250 Hz × 4B ≈ 8 月不溢出,见 OPEN-03 §7.5 第 3 条)。

### 4.1 关节命令 — `0x100`–`0x103`(主→子,250 Hz,16 B)

| 字段 | 偏移 | 长度 | 类型 | 单位 / 含义 |
|---|---:|---:|---|---|
| `seq` | 0 | 1 B | u8 | 序号(0–255 循环),丢包检测 |
| `mode` | 1 | 1 B | u8 | 0=POSITION, 1=POSITION_FF(带前馈), 2=HOLD, 3=DISABLE |
| `θ_abd_cmd` | 2 | 2 B | i16 | hip_abd 目标角,**0.01°** 量化(±327°) |
| `θ_pitch_cmd` | 4 | 2 B | i16 | hip_pitch 目标角,0.01° |
| `θ_knee_cmd` | 6 | 2 B | i16 | knee 目标角,0.01° |
| `ω_abd_ff` | 8 | 1 B | i8 | hip_abd 速度前馈,**4°/s** 量化(±508°/s,覆盖 1.2× ω_max=240°/s) |
| `ω_pitch_ff` | 9 | 1 B | i8 | hip_pitch 速度前馈,4°/s |
| `ω_knee_ff` | 10 | 1 B | i8 | knee 速度前馈,4°/s |
| `τ_ff_packed` | 11 | 1 B | u8 | 三关节力矩前馈打包,见 §4.1.1(v2 阶段允许 0,见 OPEN-03 §7) |
| `ts` | 12 | 4 B | u32 | 主控 250 Hz 全局 tick |

**总计 16 B**(CAN-FD DLC=16)。

#### 4.1.1 τ_ff_packed 编码(可选,v2 单腿原型可全 0)

```
bit  7  6  5  4  3  2  1  0
    [   τ_pitch_q3   ][τ_knee_q2 ][ τ_abd_q3 ]
```

3-bit / 2-bit / 3-bit signed-magnitude:`-3.5 N·m … +3.5 N·m`,步长 1 N·m。
若上位 RNEA 输出超过 ±3.5,饱和到端值并打 `flag_torque_saturated`(由子 MCU 在状态帧回上)。

> 设计取舍:整腿 8B 已包含 (3×θ + 3×ω + 1×τ_packed + ts),正好填满 Classic CAN 兼容窗口的 8B 缺口,把 16B FD 利用满。τ_ff 精度损失可接受,因为它本来就是 "前馈+反馈" 闭环,精度由位置环 PID 兜底。

### 4.2 关节状态 — `0x200`–`0x203`(子→主,1 kHz,24 B)

| 字段 | 偏移 | 长度 | 类型 | 单位 / 含义 |
|---|---:|---:|---|---|
| `seq` | 0 | 1 B | u8 | 状态帧序号 |
| `cmd_seq_echo` | 1 | 1 B | u8 | 最近收到的命令帧 seq,主控用于时延辨识 |
| `θ_abd_meas` | 2 | 2 B | i16 | hip_abd AS5047P 实测,0.01° |
| `θ_pitch_meas` | 4 | 2 B | i16 | 0.01° |
| `θ_knee_meas` | 6 | 2 B | i16 | 0.01° |
| `ω_abd_meas` | 8 | 2 B | i16 | 1°/s 量化(±327°/s),50 Hz LPF 后回报 |
| `ω_pitch_meas` | 10 | 2 B | i16 | 1°/s |
| `ω_knee_meas` | 12 | 2 B | i16 | 1°/s |
| `iq_abd` | 14 | 1 B | i8 | q 轴电流,**0.1 A** 量化(±12.7 A) |
| `iq_pitch` | 15 | 1 B | i8 | 0.1 A |
| `iq_knee` | 16 | 1 B | i8 | 0.1 A |
| `temp_max` | 17 | 1 B | u8 | 三关节驱动器最高温度,1°C |
| `vbus_mv` | 18 | 2 B | u16 | 电源母线电压,1 mV(子 MCU ADC 实测) |
| `fault_bits` | 20 | 4 B | u32 | 故障 / 状态 bitfield,见 §4.2.1 |

**总计 24 B**(CAN-FD DLC=24)。

#### 4.2.1 fault_bits 编码(32-bit,low-byte 关节级,high-byte 整腿级)

```
bit 0–7   per_joint_fault[0..7]:  每关节 1 bit + 状态 1 bit,3 关节用 0–5,6–7 保留
bit 8–11  ik_status (4-bit):     IK_OK..IK_INTERNAL_ERROR(主控 IK 状态,子 MCU 透传)
bit 12–13 solver_path (2-bit):   ANALYTIC=0 / ANALYTIC_CLAMPED=1 / DLS=2 / PROJECTED=3
bit 14    flag_torque_saturated: τ_ff 命令越 ±3.5 N·m 饱和
bit 15    flag_velocity_clamped: 子 MCU 位置环速度保护触发(主控 jerk 限幅失效兜底)
bit 16–19 jerk_degrade_level:    NONE / L1 / L2 / L3(主控算后透传子 MCU log)
bit 20    over_current
bit 21    over_temperature
bit 22    encoder_error          (AS5047P CRC / magnetic field strength 异常)
bit 23    foc_loss_of_sync       (FOC 闭环失锁)
bit 24–31 reserved
```

**ik_status / solver_path 透传机制**:这两个值由主控 IK 模块计算,通过 `0x300` 控制帧带回子 MCU,子 MCU 在每个状态帧里**原样回写到 fault_bits**。这样调试端只听 0x2xx 状态流就能看到完整 IK 决策上下文,不必再独立订阅主控 diagnostic stream。
**好处**:回放只需录 CAN 总线一条,就能复现 IK + FOC 全链路;**代价**:bit 8–13 在 0x100 命令帧 → 0x200 状态帧间有 4–8 ms 延迟,但回放分析无碍。

### 4.3 控制命令 — `0x300`–`0x303`(主→子,突发,4–48 B)

| `sub_id`(payload[0]) | 名称 | payload 长度 | 用途 |
|---:|---|---:|---|
| 0x01 | MODE_SET | 4 B | 设置 / 切换模式(POSITION / FORCE / IDLE / EMERGENCY_STOP) |
| 0x02 | CALIB_ZERO | 4 B | 标定零点(关节当前位置写入 NVS) |
| 0x03 | CALIB_OFFSET | 12 B | 写入三关节零点偏移(开机后从 NVS 读) |
| 0x04 | FAULT_RESET | 4 B | 故障清除(只清 latch 类,active 故障保持) |
| 0x05 | TIME_SYNC | 8 B | 主控全局 tick 同步(子 MCU 用于 ts 单调性校准) |
| 0x06 | PARAM_WRITE | 12 B | 单参数写(PID kp/ki/kd / ω_max / temp_thresh) |
| 0x07 | PARAM_READ | 4 B | 单参数读(子 MCU 用 0x500 段回应) |
| 0x10 | TABLE_WRITE | 48 B | 标定表分块写(摩擦补偿表 / 反电势表) |

每帧 payload[0] = sub_id,payload[1..] 视命令而定。详细字段定义在 LF-FW-3 子 MCU 固件实现时附录补出(本 spec 先定 sub_id 编码空间)。

### 4.4 错误事件 — `0x400`–`0x403`(子→主,异步,8 B)

只在 fault_bits 状态字 **变化** 时发(rising edge / falling edge),避免污染 0x200 状态流。

| 字段 | 偏移 | 长度 | 类型 | 含义 |
|---|---:|---:|---|---|
| `event_type` | 0 | 1 B | u8 | 0x01=FAULT_RAISED, 0x02=FAULT_CLEARED, 0x03=BOOT_OK, 0x04=WATCHDOG |
| `joint_idx` | 1 | 1 B | u8 | 0=abd / 1=pitch / 2=knee / 0xFF=整腿级 |
| `code` | 2 | 2 B | u16 | 故障 / 事件码(与 fault_bits 同语义,留扩展空间) |
| `value` | 4 | 4 B | u32 | 触发时的相关测量值(温度 / 电流 / 角度,看 code) |

## 5. 时序与同步

### 5.1 主循环节拍

```
T = 0 ms     主控 IK tick → 4 帧 0x100/01/02/03(打包广播 4 腿命令)
T = 1 ms     子 MCU LF / FR / RL / RR 各发 1 帧 0x200(交错,避免突发拥堵)
T = 2 ms     主控接收完整 4 腿状态 → 闭环
T = 4 ms     下一 tick(250 Hz)
```

### 5.2 watchdog

| 方向 | 超时 | 动作 |
|---|---:|---|
| 主→子(命令丢失) | 100 ms 无 0x1xx | 子 MCU 进 HOLD(τ=0,角度保持),100 ms 后未恢复降 IDLE(电机断电) |
| 子→主(状态丢失) | 50 ms 无 0x2xx | 主控置该腿 IK 为 SAFE(冻结目标),发 0x300 FAULT_RESET 尝试恢复;500 ms 仍丢 → 整机急停 |

### 5.3 时间同步(0x305)

每秒一次 `TIME_SYNC` 广播(payload = 当前主控 tick u64 LE 8B)。
子 MCU 维护 `ts_offset = master_tick − local_tick`,在状态帧的 `cmd_seq_echo` 配合 0x100 帧的 `ts` 实现 **闭环时延辨识**:
```
loop_latency_ms = (master_tick_now − recvd_cmd_ts) × 4
```
应稳定 < 4 ms;> 8 ms 触发 watchdog `fault_bits.bit_15`。

## 6. 链路负载预算

CAN-FD 帧开销(11-bit ID,数据段 2 Mbps):
- 仲裁段(SOF + ID + r1 + IDE + EDL + r0 + BRS + ESI + DLC):约 18 bits @ 1 Mbps = 18 µs
- 数据段(N 字节 × 8 + 17-bit CRC + DEL + ACK):约 (8N + 25) bits @ 2 Mbps = (4N + 12.5) µs
- 帧间间隔(IFS):3 bits @ 1 Mbps = 3 µs

| 流量 | 频率 | 单帧字节 | 单帧耗时 | 总占用率 |
|---|---:|---:|---:|---:|
| 主→子命令(4 帧/tick @ 250 Hz) | 1000 帧/s | 16 | 18 + 76.5 + 3 = **97.5 µs** | 9.75% |
| 子→主状态(4 帧/tick @ 1 kHz) | 4000 帧/s | 24 | 18 + 108.5 + 3 = **129.5 µs** | 51.8% ⚠ |
| 控制 / 错误 / 时间同步 | 突发 < 50 帧/s | 平均 8 | ~50 µs | < 0.5% |

**问题**:状态流 51.8% 太高,会挤压突发命令的余量。
**修正**:子→主状态降到 **500 Hz 单关节回传 + 1 kHz 整腿 fault_bits-only 心跳帧**。重排:

| 流量(优化后) | 频率 | 字节 | 占用 |
|---|---:|---:|---:|
| 主→子命令 | 1000 帧/s | 16 | 9.75% |
| 子→主完整状态(0x200) | 2000 帧/s(4 腿×500 Hz) | 24 | 25.9% |
| 子→主心跳(0x204,只有 fault_bits + ts) | 4000 帧/s | 8 | 16.6% |
| 总计 | — | — | **52.3%** |

**仍偏高**。最终方案(等 hardware LF-HW-2 上电实测后冻结):**子→主完整状态降到 250 Hz(同主循环节拍)+ 1 kHz fault_bits 心跳**。
- 完整状态:4 腿 × 250 Hz × 24B = 12.95% 占用
- 心跳:4 腿 × 1 kHz × 8B = 16.6% 占用
- 总计:**~40%**,留 60% 突发余量 ✓

> ⚠ 此优化尚未与 algorithm 二次确认 — 状态频率从 1 kHz 降到 250 Hz 是否影响 RNEA 闭环时延辨识。等 LF-FW-3 子 MCU 实物上电后用示波器复测帧间隔,再决定是否回到 1 kHz 全状态。

## 7. 与既有 spec / 文档的对齐

| 对齐对象 | 状态 | 说明 |
|---|---|---|
| `firmware/output/ik-constraints-spec/ik_constraints.md` §3.3 | ✅ 协议接管 | 该 spec §3.3 是 v1 单 MCU 时代的 "上行足端目标 8B 帧" — v2 IK 在主控本地解,此节作废,本 spec 替代 |
| `simulation/output/ik-interface-design/ik_interface.md` | ✅ 一致 | sim spec 是函数级接口(纯函数 solve_ik_3dof),本 spec 是 spec 函数下游的 wire 协议,不冲突 |
| `shared/decision-leg-ik-task-split.md` §6 ID 段 | ✅ 一致 | 本 spec 落实 OPEN-03 决议 |
| `shared/decision-leg-ik-task-split.md` §7.5 algorithm 建议 | ✅ 全部采纳 | jerk 分层语义(§4.1 mode 区分)、子 MCU 速度保护 (`flag_velocity_clamped` bit15)、ts u32 全局 tick(§4.1)|
| `electronics/output/encoder-can-eval/can-bandwidth.md` | ⚠ 待重测 | 该报告基于 Classic CAN 1 Mbps,本 spec 用 CAN-FD 2 Mbps 数据段;§6 的占用率需 hardware 在 LF-HW-2 主控板上电后用示波器复测 |

## 8. 验收清单(LF-FW-3/4 联调时用)

- [ ] 主控 0x100 命令帧 → 子 MCU 正确解码三关节 θ/ω/τ,误差 < 0.01°(对应 i16 量化精度)
- [ ] 子 MCU 0x200 状态帧 → 主控正确解码 ik_status / solver_path 透传
- [ ] 250 Hz 控制环 + 1 kHz 心跳上电后总线占用 < 50%(示波器实测)
- [ ] watchdog:断主控命令,子 MCU 100 ms 内进 HOLD,500 ms 进 IDLE
- [ ] watchdog:断子 MCU 状态,主控 50 ms 内置 IK SAFE
- [ ] TIME_SYNC 后,闭环时延辨识 < 4 ms,99 分位 < 8 ms
- [ ] BOOT_OK 事件:子 MCU 上电 / FAULT_RESET 后必须发 0x400 BOOT_OK
- [ ] 跨 4 腿菊花链 1.5 m 拓扑,2 Mbps 数据段误码率 < 1e-9(短期 1 小时 random 帧测)

## 9. 待办 / 阻塞

- ⏳ **hardware LF-HW-1**(5/29):子 MCU 选型(STM32G4 / GD32C103 / RP2040)。
  影响:CAN-FD 控制器实现差异。STM32G4 内置 FD-CAN 最干净;GD32C103 没 FD-CAN 需外置 MCP2517FD;RP2040 需软核 + PIO,延迟难保证。
  **建议**:firmware 倾向 STM32G4(避免外置 SPI 桥的 100 µs 延迟),已转给 hardware 评估。
- ⏳ **hardware LF-HW-2**(6/05):主控板原理图含 TCAN1042HV-Q1。bit timing 寄存器值需在原理图评审时一起冻结。
- ⏳ **algorithm**:§6 状态频率从 1 kHz → 250 Hz 是否影响闭环时延辨识 — 等 LF-FW-3 实物上电后复测。
- ⏳ **integration**:本 spec 写完应触发 cross-domain lint,确保 4.2.1 fault_bits 的 ik_status/solver_path 与 `firmware/algo/ik_3dof.py::IKStatus` 枚举值一致。

## 10. 变更记录

| 日期 | 版本 | 作者 | 变更 |
|---|---|---|---|
| 2026-05-21 | v1.0 draft | firmware(大头) | 首版。物理层 CAN-FD 2 Mbps,5 个 ID 段,3 类核心帧定义。采纳 OPEN-03 algorithm 三条建议。 |
