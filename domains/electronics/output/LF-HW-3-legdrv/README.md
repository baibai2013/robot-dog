# LF-HW-3 单腿驱动子板原理图(LEG_LF v2)

**任务 ID**: LF-HW-3
**版本**: v0.1
**作者**: hardware(大法师)
**日期**: 2026-05-21
**Deadline**: 2026-06-12
**前置**: DEC-LEG-MCU(STM32G474RET6 主选 / STM32G431RBT6 alt)、leg-ffc-interconnect.md、arch-bom.md v1.1

## 文件清单

| 文件 | 说明 |
|---|---|
| `README.md`(本文) | 设计概览 + 索引 |
| `schematic-design.md` | 原理图分块设计(8 sheet) |
| `pinmap.md` | STM32G474 完整 pin 分配 |
| `power-tree.md` | 电源树:VBUS → 5V → 3V3_DIG / 3V3_ANA + 三相母线 |
| `current-sense.md` | 电流采样设计:DRV8323 内部 OPA + INA240 主路径 |
| `kicad/` | KiCad 工程(W3 完成) |

## 设计目标

| 项 | 指标 |
|---|---|
| 板尺寸 | 100 × 80 mm,4 层 SIG/PWR/GND/SIG,2.0 mm 板厚(载流增强) |
| 子 MCU | STM32G474RET6 LFQFP64(主选)/ STM32G431RBT6 alt 同 footprint |
| FOC 通道数 | 3(hip_abduction / hip_pitch / knee) |
| 三相桥 | 3× DRV8323RS + 3× 三相 MOSFET 桥(共 18 颗 NMOS) |
| MOSFET | TPH3R10APL(60V / 75A / 3.1mΩ),共 18 颗 |
| 电流采样 | INA240A2 ×3(每电机一颗,差分相电流 - shunt 法,精度 ±0.5%) |
| 编码器接口 | 3× JST-SH 6P(本地 SPI 共享 + 独立 nCS) |
| 电机接口 | 3× JST-VH 3P(相线 U/V/W) |
| FFC | Power-FFC 14P + Signal-FFC 12P(对外) |
| Bulk | 1500 µF / 35V Rubycon ZLH × 1 + 22 µF / 35V MLCC × 4 |
| 散热 | 板底大铜面 80×60 mm + 3 颗 DRV8323 各贴 1 cm² 散热铝 |

## 模块拓扑

```
   FFC_Power(VBUS×5 + PGND×5 + E_STOP)         FFC_Signal(CANH/L + UART + nRST + 3V3_ENC + GND)
        │                                              │
        ▼                                              ▼
   ┌───────────────────────────────────────────────────────┐
   │  LEG_LF 驱动子板                                       │
   │                                                        │
   │   Bulk 1500µF + 4×22µF MLCC                            │
   │        │                                               │
   │        ▼                                               │
   │   ┌──────────┐  ┌──────────┐  ┌──────────┐             │
   │   │ DRV8323  │  │ DRV8323  │  │ DRV8323  │             │
   │   │ + 6 NMOS │  │ + 6 NMOS │  │ + 6 NMOS │             │
   │   │ + INA240 │  │ + INA240 │  │ + INA240 │             │
   │   └────┬─────┘  └────┬─────┘  └────┬─────┘             │
   │        │              │              │                 │
   │        ▼              ▼              ▼                 │
   │   M1 hip_abd     M2 hip_pitch    M3 knee              │
   │                                                        │
   │   ┌─── STM32G474 子 MCU ───┐                           │
   │   │ HRTIM × 6 通道 PWM     │                           │
   │   │ ADC1+2 同步采样三相    │                           │
   │   │ FDCAN1 → FFC_Signal    │                           │
   │   │ SPI1 → 3× AS5047P      │                           │
   │   │ UART2 → FFC_Signal     │                           │
   │   └─────────────────────── ┘                          │
   │                                                        │
   │   3× AS5047P(本地)                                    │
   │                                                        │
   │   3V3 LDO(AP2127K)+ 3V3_ANA LDO(给 AS5047P)         │
   │   5V Buck(MP2459)                                    │
   └───────────────────────────────────────────────────────┘
```

## 关键设计决策

1. **子 MCU 在腿根板,不在关节末端**:DEC-01 架构 (c) — 一颗 MCU 算一腿 3 路 FOC + 解 1 腿 IK(若 OPEN-03 决议)+ 与主控 CAN 通讯。集中三 FOC 节省 3 颗 MCU + 3 块 PCB(对比架构 a 节省 ¥154/台)。

2. **AS5047P 在腿根板本地,不上 FFC**:DEC-03 + leg-ffc-interconnect.md v1.0 改动 — SPI 不跨 150 mm FFC,腿根板就近读编码器(经短硅胶线 50 mm + JST-SH 6P)。误码率 1e-9 → 1e-12 改善 1000×。

3. **HRTIM 6 通道驱 3 个三相桥**:STM32G474 HRTIM_A/B/C 三组各 2 通道(高/低边),恰好驱 3 个 DRV8323。死区精度 184 ps,SVPWM 边沿抖动 < 0.5%。

4. **INA240A2 主电流采样路径**:DRV8323 内部 OPA 精度 ±2%,INA240A2 ±0.5%。FOC 闭环要求 ±1% 才稳,INA240 是必需投资(¥6.5 × 3 = ¥19.5 / 腿)。DRV8323 内部 OPA 留作冗余 / OCP 触发。

5. **5V Buck + 双 3V3 LDO** 与主控板同套,只是输出电流容量更大(MOSFET 栅驱 + 3 颗 DRV8323 数字部分耗 ~250 mA @ 5V)。

6. **bulk 电容设计**:1500 µF / 35V Rubycon ZLH 长寿命 + 4× 22 µF/35V MLCC 高频低 ESL,瞬态扛 3 电机同时启动的 ~5 ms 转矩脉冲。

7. **MOSFET 选型**:TPH3R10APL(60V / 75A / 3.1mΩ R_DS)18 颗,18 V VBUS 留 3× 余量(避反激);3.1 mΩ 在 8A 相电流下 P = I²R = 200 mW,18 颗总损耗 3.6 W → 板底散热可承受。

8. **本期单腿原型**:LEG_LF 一片实物,板上 footprint 全本期用。后续 RF/LR/RR 沿用同板复制。

## 索引

- 子 MCU 决策详细 → `shared/decision-leg-mcu.md`
- FFC pin 表 / 母座选型 → `domains/electronics/specs/leg-ffc-interconnect.md`
- 主控板对接 → `domains/electronics/output/LF-HW-2-mainboard/`
- 单腿增量 BOM → `arch-bom.md` v1.1 § 9.4

## 进度

- [x] 模块拓扑 + 关键决策(本 README)
- [ ] schematic-design.md 8 sheet 分块
- [ ] pinmap.md G474 完整 pin
- [ ] power-tree.md 电源详细
- [ ] current-sense.md 电流采样独立文档
- [ ] KiCad 工程 capture(W3,6/05-6/12)
- [ ] DRC/ERC + 同事会签(6/12 deadline)

## 风险跟踪

| 风险 | 缓解 |
|---|---|
| G474 LFQFP64 缺货 | G431RB alt footprint 已留(同 pinout,固件 #ifdef 切 FDCAN 实例) |
| HRTIM 配置复杂 | 用 ST MCSDK 6.0 workbench 生成代码 |
| 3 颗 DRV8323 散热 | 板底大铜面 + 散热铝;实测温升 < 50°C 才放行 |
| FFC 振铃 + CAN 接收抖动 | 60Ω+60Ω+4.7nF 终端 split 在腿端;TCAN1042HV 加 CMC |
| 大瞬态导致 bulk 电容寿命短 | Rubycon ZLH 5000 h @ 105°C,折算 25°C ~ 50000 h(5.7 年)|
