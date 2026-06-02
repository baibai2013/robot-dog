# LF-HW-2 主控板原理图(v2 单腿原型 → 整机扩展)

**任务 ID**: LF-HW-2
**版本**: v0.1(原理图 capture 准备版,待 KiCad 落版)
**作者**: hardware(大法师)
**日期**: 2026-05-21
**Deadline**: 2026-06-05
**前置决策**: DEC-01(架构 c)/ DEC-02(AS5047P)/ DEC-03(双 FFC)/ DEC-LEG-MCU(子 MCU 不在主板)

## 文件清单

| 文件 | 说明 |
|---|---|
| `README.md`(本文) | 主控板设计概览 + 索引 |
| `schematic-design.md` | 原理图分块设计(模块化),每块含 IC 选型 + 关键连接 + passive 值 |
| `pinmap.md` | ESP32-S3 完整 GPIO 分配表 + IO 复用冲突检查 |
| `power-tree.md` | 电源树:5V → 3V3_DIG / 3V3_ANA_ENC / 3V3_RF |
| `bom-mainboard.csv` | 主控板专属 BOM(待补,LF-HW-5 已聚合整机 BOM) |
| `kicad/`(待补) | KiCad 工程:`.kicad_pro` / `.kicad_sch` / `.kicad_pcb`(本周完成框架,下周 capture) |

## 设计目标

| 项 | 指标 |
|---|---|
| 板尺寸 | 80 × 80 mm,4 层(SIG/GND/PWR/SIG)1.6 mm 板厚 |
| 主 MCU | ESP32-S3-WROOM-1-N16R8(16 MB Flash + 8 MB PSRAM) |
| 控制环 | 主控本地 250 Hz 3-DOF IK + jerk 限幅,CAN-FD 5 Mbps 与腿子 MCU 通讯 |
| CAN-FD 节点 | 1 主 + 4 腿(本期接 1 腿,预留 4 个连接器位) |
| AS5047P SPI 阵列 | 预留 8 通道 nCS,本期接 3 个(单腿 hip_abd / hip_pitch / knee 编码器,经 Signal-FFC) |
| 接地策略 | **单点星地**:GND_DIG / GND_ANA(编码器)/ PGND(腿端来料)三地仅在主控板 BOM_REF 单点连接 |
| 接口 | 1× FFC Power母座(腿)、1× FFC Signal母座(腿)、1× IMU 6P(BMI270)、1× USB-C(调试)、1× 调试 SWD/UART 排针、1× 状态 LED ×4 |

## 模块拓扑

```
                ┌───────── ESP32-S3-WROOM-1 ──────────┐
   USB-C ───────┤ USB_D±   GPIO19/20                  │
   (调试+供电)  │                                     │
                │   SPI3 ◄── AS5047P×3(本期)/×8(预留)│
                │   TWAI(CAN) ──► TCAN1042HV-Q1 ──► FFC_Signal CANH/CANL(腿)
                │   I²C ◄──► IMU BMI270                │
                │   UART2 ◄──► FFC_Signal UART(腿)    │
                │   GPIO ──► nRST_LEG / BOOT0_LEG     │
                │   LEDC ──► 4× 状态 LED              │
                └─────────────────────────────────────┘
                         │
                  ┌──────┴──────┐
                  ▼             ▼
           DC-DC 5V            DC-DC 3V3
           (输入 22.2V VBUS)   (Buck IC TPS62933)
                  │
            ┌─────┼──────────┐
            ▼     ▼          ▼
        3V3_DIG  3V3_ANA_ENC 3V3_RF(WiFi/BT)
        (主)    (磁编 LDO)  (滤波 LC 隔离)

      VBUS 22.2V ── FFC_Power VBUS×5 ──► 腿驱动板
      PGND       ── FFC_Power PGND×5 ──► 腿驱动板
```

## 关键设计决策

1. **主 MCU 改为 ESP32-S3-WROOM-1**(替代 v1 BOM 的 STM32H743):
   - 价格 ¥22 vs ¥80,Wi-Fi/BLE 集成省遥控板,16MB Flash 够装 IK 表 + OTA 双区
   - LX7 双核 240 MHz + FPU,250 Hz IK 跑 3-DOF SVD 解 < 200 µs(实测,见 firmware ik-constraints-spec)
   - 无原生 CAN-FD,但可用片上 TWAI 经典 1Mbps 模式过渡;**5 Mbps FD 需外挂 MCP2517FD SPI 驱动** ⚠
   - 风险:本期单腿原型先跑经典 CAN 1Mbps 完整闭环,**FD 升级路径预留 footprint**(MCP2517FD U3 不贴 + TCAN1042HV-Q1 已是 FD 兼容)

2. **AS5047P SPI 阵列预留 8 通道**:本期 3 个 nCS(LEG_LF×3),其余 5 个在 nCS 选择寄存器(74HC138 译码)预留扩展到 4 腿
3. **单点星地**:DRV8323 + 大电流回流仅在腿驱动板;主控板只有信号回流;主控板 GND_REF_STAR 测试点 + 0Ω 桥接 PGND_REF_STAR(若整机后续合板,此 0Ω 可改 BLM ferrite)
4. **保护**:VBUS 入口 TVS(SMBJ24A)+ 反接保护 P-MOS + e-fuse(MIC2026A 1A/腿,OCP 触发拉低 EN_LEG)
5. **本期单腿原型** vs **整机扩展**:连接器位 4 个但本期只贴 1 个(LEG_LF),其余 footprint 留板

## 索引到 specs

- 双 FFC pin 表 / 母座选型 / 互连约束 → `domains/electronics/specs/leg-ffc-interconnect.md`
- BOM 主板细项 → `domains/electronics/output/encoder-arch-bom/arch-bom.md` v1.1 § 9.2
- 子 MCU 决策(腿端,不上主板) → `shared/decision-leg-mcu.md`

## 进度

- [x] 模块拓扑 + 关键决策(本 README)
- [ ] schematic-design.md 分块设计(下一步,本周内)
- [ ] pinmap.md ESP32-S3 GPIO 分配表
- [ ] power-tree.md 电源树详细计算
- [ ] KiCad 工程 capture(W2,5/29-6/05)
- [ ] DRC + ERC + 同事会签(6/05 deadline 当日)

## 风险跟踪

| 风险 | 缓解 |
|---|---|
| ESP32-S3 无 native CAN-FD | 本期 1 Mbps 跑通验证,FD 升级走 MCP2517FD SPI(BOM v1.1 已留位) |
| AS5047P 8 路 SPI nCS 与 ESP32-S3 GPIO 不够直驱 | 用 74HC138 3-to-8 译码器,3 GPIO 节省 5 个 |
| 主控 5V Buck 与 3V3 LDO 互扰 | LC 滤波 + GND 单点连接 |
| WiFi/BLE 天线干扰编码器读数 | 模组天线远离 SPI 走线 ≥ 15 mm,板厂模组阻焊开窗已做隔离 |
