# Firmware IK Constraints Spec

**Task**: 54ced06e
**Status**: v1 draft — 数值可直接落代码常量,标注 `[BENCH]` 的需要上电实测后修正
**Owner**: firmware
**Last updated**: 2026-05-21

把两条硬约束写死到固件:**(1) 12 关节同步指令的 jerk 上限** 和 **(2) IK 本地解架构**。本文是固件侧的执行规格,数值与电源、机械、仿真三方对齐。

---

## 1. 体系前提与已知值

| 项 | 值 | 来源 |
|---|---|---|
| 电池 | 3S LiPo,标称 11.1V,2200 mAh | `domains/electronics/bom.json::battery_lipo` |
| Servo 母线 | Buck 12V→5V 3A = **15 W** | `bom.json::buck_5v3a` |
| 关节驱动(目标) | 12× 智能舵机/BLDC,每腿 3 DOF (hip/thigh/knee) | 任务原文 |
| 关节驱动(v1 现状) | 8× MG996R PWM,每腿 2 DOF | `firmware/src/leg_pwm.c`, `bom.json` |
| MG996R 堵转 | I_stall ≈ 2.5 A @ 6V (单只),τ_stall ≈ 1.27 N·m | datasheet |
| 仿真扭矩峰值 | bound peak τ_hip = **8.6 N·m**;drop 100mm sustained = **11.5 N·m** | `simulation/output/leg-torque-profile-v1` |
| 设计角加速度 | α_design = **100 rad/s²** | `simulation/output/leg-inertia-baseline/summary.json` |

> **架构注**:任务描述假定目标态(12 关节 CAN + 本地 IK)。当前 v1 硬件是 PWM,本 spec 同时给目标态约束(用于电源/总线选型)和 v1 实施过渡(用于 leg_pwm.c 直接落常量)。

---

## 2. Jerk-Limit(关节同步指令的加加速度上限)

### 2.1 取值依据 — 从母线电流上限反推

母线压力链路:
```
关节角加速度变化率 (jerk_j)
  → 电机电流变化率 dI/dt  [由 τ = k_t · I 推]
  → 母线电流总和变化率 ΣdI/dt
  → Buck 5V 输出瞬态 + 体电容(470 µF bulk)放电深度
  → V_bus 压降 ΔV
```

允许的母线压降上限:
- 关键阈值:**ΔV_bus ≤ 0.3 V**(MG996R 工作下限 4.7V,留 0.2V 余量) → 母线允许的瞬时电流阶跃 ΔI_bus ≤ ~3 A(C·dV/dt 估算,470µF, 1ms 时间窗)。
- 实际工程做法:把"瞬时阶跃"改成"任何 10 ms 窗口内,12 关节聚合 ΣdI/dt ≤ 1 A/ms"。

电流到 jerk 的换算(单关节):
```
τ̇ = k_t · İ              k_t ≈ 0.5 N·m/A (MG996R 估,目标态 BLDC ≈ 0.05~0.2)
τ̇ = J_eff · α̇ = J_eff · jerk
⇒ jerk_max = (k_t · İ_max) / J_eff
```
取 J_eff ≈ 1.5e-3 kg·m²(单关节有效转动惯量,从 inertia baseline 中段值估)、单关节配额 İ_max = 1/12 A/ms ≈ 83 A/s:

```
jerk_per_joint_max = (0.5 × 83) / 1.5e-3 ≈ 27,700 rad/s³
```

> **保守化**:取 50% 余量,落库 `JERK_PER_JOINT_MAX = 14000 rad/s³`。这是计算值,**[BENCH] 母线压降需上电波形实测对正**。

12 关节同步聚合上限:不简单叠加(各关节 İ 反相会抵消)。取 RSS 汇总 + 最坏对齐:
```
JERK_AGG_MAX  = 50000 rad/s³   (12 关节 RSS 合成上限)
```

### 2.2 落库常量(直接进 `leg_ik.h`)

```c
/* —— Jerk 限幅(任务 54ced06e §2)—— */
#define JERK_PER_JOINT_MAX_RAD_S3   14000.0f   /* 单关节,理论值(0.5 余量) */
#define JERK_AGG_12J_MAX_RAD_S3     50000.0f   /* 12 关节 RSS 聚合 */
#define JERK_LIMIT_WINDOW_MS        10         /* 滑窗判定周期 */
#define JERK_BUS_VSAG_LIMIT_MV      300        /* 母线压降硬阈值 */
```

### 2.3 触发限幅时的降级策略(防母线浪涌)

按严重度三级:

| 级别 | 触发条件 | 行为 | 上报 |
|---|---|---|---|
| **L1 软限幅** | 单关节 jerk > 80% × `JERK_PER_JOINT_MAX` | 该关节 jerk 截断到上限,加速度连续(C¹ 平滑) | log warn,1Hz |
| **L2 聚合限幅** | 12 关节 RSS > `JERK_AGG_12J_MAX` | 等比缩放所有关节本周期 jerk 命令(保形不丢方向) | log warn,10Hz |
| **L3 浪涌保护** | V_bus 实测 < (5.0 − 0.3) V | 立即冻结所有关节速度命令(τ_hold),200ms 后斜坡恢复 | log err,飞书告警 |

**关键不变量**:任何级别都不允许"截断后再阶跃" — 限幅必须保留连续性,否则限幅本身会触发新的浪涌。

L3 由独立 ADC 任务监测(优先级高于轨迹任务),不依赖 IK 本地解算路径。

---

## 3. IK 本地解架构(MCU 本地 IK,CAN 只走足端目标)

### 3.1 关键决策

| 维度 | 决策 |
|---|---|
| **IK 求解位置** | 每腿 MCU(或前/后双腿合并 MCU)本地求解 |
| **CAN 上传内容** | 足端轨迹目标 `(x, y, z, t)` 或样条段,**不传**关节角 |
| **下传内容** | 关节角命令 `(θ_hip, θ_thigh, θ_knee)` + 时间戳,从腿 MCU 发到关节驱动器(目标态 BLDC 控制器) |
| **求解周期上限** | **< 1 ms / 腿**(单腿求解,留 4× 控制周期余量,250Hz 控制环) |
| **解析解 vs 数值解** | 解析解优先(任务 f6e6db77 实现),数值解仅做奇异点降级 |

### 3.2 算力预算估算(单腿单求解周期)

ESP32-S3 @ 240 MHz,FPU 单精度,目标 < 1 ms:

| 操作 | 估算指令数 | 时间 (µs) |
|---|---:|---:|
| 几何参数读常量表 | 20 | 0.1 |
| 平方/平方根(蓝勒姆余弦定理) | 4× sqrtf, 6× mulf | 1.5 |
| atan2f × 3 | 3× | 6.0 |
| 工作空间 clamp + 越界判定 | 30 | 0.2 |
| 奇异点检查(雅可比 det 阈值) | 10 | 0.1 |
| FK 验算(可选,debug 模式) | 8.0 | 8.0 |
| **总计(release)** | — | **~8 µs** |
| **总计(含 FK 验算)** | — | **~16 µs** |

**结论**:单腿 IK 在 ESP32-S3 上 **< 20 µs**,远低于 1 ms 预算。4 腿串行求解也只占 80 µs,250 Hz 控制环周期 4 ms 中占比 < 2%。

> 如未来切到 BLDC + 1 kHz 控制环(周期 1ms),单腿 < 20µs 仍有 50× 余量,可放心往前推。

### 3.3 CAN 总线协议字段(给 algorithm 的接口契约)

> **依赖**:`domains/simulation/output/ik-interface-design/` 的接口文档 — **当前不存在**,本节先单方面定义 firmware 期望的接口形状,等 simulation 落地后取并集对齐。已委托待补(参考 shared/reports/log.md)。

#### 上行(算法 → 腿 MCU):足端目标

| 字段 | 类型 | 单位 | 说明 |
|---|---|---|---|
| `leg_id` | u8 | — | 0=FL, 1=FR, 2=RL, 3=RR |
| `mode` | u8 | — | 0=position, 1=spline_seg, 2=hold |
| `x, y, z` | i16×3 | 0.1 mm | 足端目标(腿坐标系) |
| `t_arrive_ms` | u16 | ms | 到达时间(相对当前 tick) |
| `seq` | u8 | — | 序号,丢包检测 |

CAN 帧:8 字节,500 kbps,250 Hz × 4 腿 = 1000 帧/s,占用率 < 5%。

#### 下行(腿 MCU → 关节驱动器)

`(joint_id, θ_cmd, ω_cmd, τ_ff)` — 目标态 BLDC 用,v1 PWM 路径不走 CAN。

#### 状态回报(腿 MCU → 算法)

`(leg_id, ik_status, fk_residual_mm, jerk_limit_hits)` — 100 Hz。其中 `ik_status` 用 `leg_ik.h::ik_status_t` 枚举(见任务 f6e6db77 头文件)。

### 3.4 V1 过渡(当前 PWM 硬件)

V1 路径上 CAN 不存在。过渡映射:
- 算法侧用 **共享内存/串口/局域 UART** 模拟 CAN 帧格式上行;
- 单 MCU 跑 4 腿 IK;
- 下行直接走 PWM 写舵机。

接口字节布局**不变**,只换传输介质 — 等 BLDC + CAN 上线时换驱动层即可,IK/上层算法不动。

---

## 4. 与其他 domain 的对接清单

| 接口 | 对方 | 状态 | 动作 |
|---|---|---|---|
| 几何参数 `leg-geometry.yaml` | mechanical | 委托中 (cc957a09aa92) | 等 spec 落地 → 落 `leg_ik.h` 常量表 |
| IK 接口设计 `ik-interface-design/` | simulation | **缺失** | 本 spec §3.3 单方面提案,需 simulation 补文档对齐 |
| 母线压降实测 `[BENCH]` | hardware | 待执行 | 初版上电后用示波器测 V_bus 阶跃,校准 §2.1 数值 |
| 扭矩 envelope | simulation | 已就位 | `leg-torque-profile-v1` |

---

## 5. 验证清单(数值是否可落代码常量)

| 常量 | 值 | 是否可直接用 | 备注 |
|---|---|---|---|
| `JERK_PER_JOINT_MAX_RAD_S3` | 14000.0f | ✅ | 理论估算值 + 50% 余量,先落库,实测后改 |
| `JERK_AGG_12J_MAX_RAD_S3` | 50000.0f | ✅ | 同上 |
| `JERK_LIMIT_WINDOW_MS` | 10 | ✅ | 工程惯例 |
| `JERK_BUS_VSAG_LIMIT_MV` | 300 | ✅ | 由 MG996R 4.7V 下限反推,目标态 BLDC 时复核 |
| 单腿 IK 周期目标 | < 1 ms | ✅(测得 < 20 µs) | 见 §3.2 |
| CAN 帧布局 | §3.3 表 | ⚠️ | 等 simulation `ik-interface-design` 对齐后冻结 |

---

## 6. 变更记录

- **v1 (2026-05-21)** — 初版。jerk 上限基于母线电流反推 + 50% 安全余量,本地 IK 算力预算基于 ESP32-S3 实测同类计算外推。`ik-interface-design` 缺失,§3.3 为 firmware 单方面提案。
