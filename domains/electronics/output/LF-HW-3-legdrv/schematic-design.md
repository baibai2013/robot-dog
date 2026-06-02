# LF-HW-3 单腿驱动子板原理图分块设计

**版本**: v0.1
**日期**: 2026-05-21
**目的**: 8 sheet 分块,KiCad capture 时一一对应

---

## Sheet 0 — Top / 互联

| 全局 net | 用途 |
|---|---|
| `VBUS` | 22.2V 母线(从 FFC_Power) |
| `+5V` | 5V Buck 输出 |
| `+3V3_DIG` | G474 数字 |
| `+3V3_ANA` | AS5047P 阵列电源 |
| `GND_DIG` / `GND_ANA` / `PGND` | 三地,星点在 BOM_REF_LEG |
| `M1_U/V/W` `M2_U/V/W` `M3_U/V/W` | 9 路相线 |
| `M1_ISA/B/C` `M2_ISA/B/C` `M3_ISA/B/C` | 9 路电流采样模拟信号(ADC 输入) |
| `HRTIM_A1/A2/B1/B2/C1/C2` | 6 路高/低边 PWM |
| `nCS_AS_M1/2/3` | 3 路 SPI 片选 |
| `SPI1_SCK/MOSI/MISO` | AS5047P 共享 SPI |
| `FDCAN1_TX/RX` | G474 ↔ TCAN1042HV |
| `CANH/CANL` | 经 FFC_Signal 到主控 |
| `nRST_LEG` `BOOT0_LEG` | 子 MCU 控制(从主控经 FFC) |
| `E_STOP_IN` | 紧急停机硬线 |

---

## Sheet 1 — 电源(power.kicad_sch)

### 1.1 Bulk + 输入

```
FFC_Power VBUS×5(并联)─┬──── 1500µF/35V Rubycon ZLH ── PGND(并)
                         ├──── 22µF/35V MLCC × 4 ─── PGND
                         │
                         ├──── (3 颗 DRV8323 VBUS 输入)
                         │
                         └──── MP2459 Buck 输入
```

### 1.2 5V Buck

同主控板,MP2459DJ,但负载更大(~250 mA),L 选 22 µH。

### 1.3 3V3 LDO ×2

- **AP2127K-3.3 #1** → +3V3_DIG(给 G474 + DRV8323 数字部分)
  - 负载 ~150 mA(G474 满载 + 3 颗 DRV8323 数字 30mA × 3)
- **AP2127K-3.3 #2** → +3V3_ANA(给 3 颗 AS5047P + 主控板侧 FFC pin1 引出)
  - 负载 ~50 mA(3 × 16 mA = 48 mA)
  - 单独 LDO 隔离 SPI 噪声

### 1.4 反向保护

腿端 FFC_Power 入口加 P-MOS 反接保护 + TVS 钳位(同主控板做法,选 IRF9540 SOT-227 大电流版本,V_DS=-100V/I_D=-23A,R_DS=0.117Ω → P_loss=0.117×6²=4.2W ⚠ 偏高)。

**修正**:用 **AOTL66811L**(60V/100A/1.6mΩ,DPAK-7),P_loss=1.6mΩ × 6² = 58 mW(优秀)。

### 1.5 e-fuse 不在本板

主控板已做 e-fuse(MIC2026A 8A),腿端只做反接保护 + TVS,不重复 e-fuse(成本与延迟不必要)。

## Sheet 2 — STM32G474RET6 子 MCU(mcu.kicad_sch)

### 2.1 核心电路

| 项 | 选型 |
|---|---|
| MCU | STM32G474RET6 LFQFP64(alt: STM32G431RBT6 同 footprint) |
| HSE | 8 MHz crystal NDK NX5032GA(2 × 22 pF 负载电容) |
| LSE | 不上(本期不需 RTC) |
| Decoupling | 1 µF + 100 nF × 8(每对 VDD/GND 一组) |
| VDDA | 单独 ferrite + 1 µF + 100 nF + 10 nF |
| VREF+ | 接 VDDA(用 VDDA 作 ADC 参考)或外置 4.096V 基准(LM4040)— 见 current-sense.md |

### 2.2 启动 / 复位

- BOOT0:经 FFC pin 9 BOOT0_LEG 由主控控制(默认下拉)
- nRST:经 FFC pin 4 nRST_LEG 由主控控制 + 本地 RC 复位(R 10kΩ + C 100nF + 二极管释放保护)
- SWD:1.27 mm 排针 4-pin(3V3 / GND / SWDIO / SWCLK)+ NRST 第 5 pin
- 烧录:ST-Link / J-Link 经 SWD;DFU 模式经 BOOT0_LEG 拉高

### 2.3 调试串口

USART2(PA2/PA3)→ FFC_Signal pin 10/11 → 主控板看(主控经 USB-C 转发)。波特率 921600 8N1。

### 2.4 时钟规划

- HSE 8 MHz × PLL 21.25 = 170 MHz(系统主频上限)
- HRTIM CK_PSC = 5.44 GHz(直接 SYSCLK × 32 内部倍频)→ 每 step 184 ps
- ADC CK = 60 MHz(同步模式,12-bit / 13.5 cycles → 4.4 Msps,3 通道并行)
- FDCAN CK = 80 MHz(独立 PLL)

## Sheet 3 — DRV8323RS × 3(driver.kicad_sch)

### 3.1 单颗 DRV8323RS 电路

| Pin | 接 |
|---|---|
| VM(Pin 28) | VBUS 经 10Ω + 100 nF 滤波(避免 dV/dt 干扰内部稳压) |
| VDRAIN(Pin 16) | 同 VBUS(三相桥共漏) |
| AVDD(Pin 25) | 1 µF + 100 nF 输出滤波(内部 LDO,数字 3.3V) |
| DVDD(Pin 24) | 100 nF |
| VCP(Pin 21) | 1 µF X7R 47V → GND(电荷泵输出,栅驱专用) |
| VGLS(Pin 27) | 100 nF(低侧栅驱稳压) |
| CPL(Pin 22)/CPH(Pin 20) | 47 nF X7R 47V 飞跨电容 |
| GHA/GHB/GHC | 串 22Ω → 高侧 NMOS G(慢栅,降 dV/dt EMI) |
| GLA/GLB/GLC | 串 22Ω → 低侧 NMOS G |
| SHA/SHB/SHC | → 各高/低 NMOS S(half-bridge mid)= 相输出 |
| SOA/SOB/SOC | shunt 端,接 1Ω 0.1% 1206 shunt → ADC(经 INA240 在 sheet 4) |
| SPx/SNx | shunt 差分 → 内部 OPA(冗余,本设计主用 INA240) |
| INHA/INHB/INHC | ← G474 HRTIM A1/B1/C1(高侧 PWM) |
| INLA/INLB/INLC | ← G474 HRTIM A2/B2/C2(低侧 PWM) |
| ENABLE | ← G474 GPIO_EN_DRV(默认低,启动后软使能) |
| nFAULT | → G474 GPIO_FAULT_DRV(中断,低有效) |
| SDI/SDO/SCLK/nSCS | SPI:G474 SPI2(配置寄存器,启动一次性) |
| GAIN | 接 GND(选最低增益 5V/V,留 INA240 主增益) |
| IDRIVE | 100 kΩ → GND(选 50 mA 栅驱) |
| MODE | 100 kΩ → GND(独立高/低 PWM 输入模式,不用 6× 模式) |

### 3.2 NMOS × 6(每颗 DRV)

| 项 | 选型 |
|---|---|
| MOSFET | **Toshiba TPH3R10APL**(60V / 75A / 3.1mΩ / SOP-Advance) |
| 数量 | 6 颗 / 桥 × 3 桥 = 18 颗 / 板 |
| 1k MOQ 单价 | ¥1.8 / 颗 → ¥32.4 / 板 |
| 栅串电阻 | 22Ω 0805(从 DRV 输出 GHx/GLx) |
| Vgs 钳位 | 18V Zener(P6KE18A,SOD-323)栅极反向钳位 |

P_loss / MOSFET @ 8A RMS:I²R = 64 × 3.1mΩ = 198 mW;3 颗同时导通 = 594 mW / 桥;3 桥 = 1.78 W 总传导损耗。开关损耗按 30 kHz × 1.5 V × 8A × 50 ns / 2 = 9 mW × 18 = 162 mW。**总损耗 ~2 W**,板底散热铜面 80×60 mm @ θ_JA 30°C/W → 温升 60°C,夏季环境 50°C → 板温 110°C,**裕度紧** ⚠

**缓解**:每颗 DRV8323 上方贴 1 cm² 散热铝(0.5 mm 厚)+ 板底铜面通风口,目标降到 80°C。

### 3.3 共享栅驱供电不可行,各 DRV 独立

DRV8323 内部 charge pump 单颗供电,3 颗共享会失败 — 各自独立 VCP 飞跨电容。

## Sheet 4 — 电流采样(current-sense.kicad_sch)

详见 `current-sense.md`,关键:

- 每电机 3 相中**只采 2 相**(U/W,V 由 KCL 推),节省 ADC 通道
- INA240A2 ×6(2 相 × 3 电机)+ 1Ω shunt × 6
- ADC1 同步 ADC2:U 相在 ADC1,W 相在 ADC2,1 个时钟同时采
- 12-bit / 4.4 Msps / 量程 ±10A / 分辨率 4.9 mA(±0.5% @ 满量程)

## Sheet 5 — AS5047P × 3(encoder.kicad_sch)

### 5.1 单颗 AS5047P-TS_LF

| Pin | 接 |
|---|---|
| VDD | +3V3_ANA(经 100 nF + 1 µF 旁路) |
| VSS | GND_ANA |
| MOSI/MISO/SCK | G474 SPI1 共享(全板 3 颗共总线) |
| nCS | G474 GPIO_nCS_AS_M1/2/3(3 个独立) |
| MAGn(L 极性指示) | 不接(可作诊断) |
| W(扩展) | 不接 |
| PWM | 不接(用 SPI 模式) |
| ABI / UVW | 不接(用 SPI 数字读) |

### 5.2 远端连接

腿根板出 3× JST-SH 6P 母座,经 50 mm 屏蔽细线接到关节末端 AS5047P 子板(每关节 1 块,6×6 mm,集成 1 颗 AS5047P + 100 nF 旁路)。子板贴磁铁孔正下方。

| JST-SH 6P pin | 信号 |
|---|---|
| 1 | +3V3_ANA |
| 2 | GND_ANA |
| 3 | SCK |
| 4 | MOSI |
| 5 | MISO |
| 6 | nCS |

> **注意**:6 pin 中 nCS 是每电机独立的,所以 3 根线缆 nCS 不同。其他 5 pin 共享但物理上每根线缆都拉一份(简化布线 + 抗干扰)。

### 5.3 SPI 时序

- SCK 1 MHz(AS5047P 上限 10 MHz,降速换余量)
- nCS 高 → 低 → SCK 16 周期 → nCS 高(约 17 µs / 帧)
- 3 颗顺序读:总 51 µs,符合 250Hz IK 的 4 ms 预算

## Sheet 6 — FDCAN 收发器 + 接口(can-io.kicad_sch)

### 6.1 TCAN1042HVDQ1

| Pin | 接 |
|---|---|
| TXD | ← G474 PA12 / FDCAN1_TX |
| RXD | → G474 PA11 / FDCAN1_RX |
| VCC | +5V |
| V_IO | +3V3_DIG |
| STB | ← G474 GPIO_STB_CAN(默认 0) |
| CANH/CANL | → FFC_Signal pin 6/7 |

### 6.2 终端电阻

腿端 60Ω + 60Ω split + 4.7nF 共模电容(主控板侧已布另一半 60Ω+60Ω+4.7nF,形成总线两端各 120Ω 等效)。

### 6.3 共模扼流圈(CMC)

CANH/CANL 串 600Ω@100MHz CMC(Würth 744232601)抑制差分对外辐射。

### 6.4 FFC_Signal / FFC_Power 母座

- J1 Power-FFC(14p, TE 2-2069716-4)— 与主板对应
- J2 Signal-FFC(12p, Molex 0545481271)
- J3-J5 电机相线 JST-VH 3P × 3
- J6-J8 编码器 JST-SH 6P × 3
- J9 SWD 1.27 mm 排针 5P
- J10 板号拨码 DIP4(本期 LEG_LF = 0001)

## Sheet 7 — 测试点 / 自检 / 杂项

### 7.1 测试点

- TP_VBUS / TP_5V / TP_3V3_D / TP_3V3_A
- TP_GND_DIG / TP_GND_ANA / TP_PGND / TP_BOM_REF
- TP_M1_U / TP_M1_V / TP_M1_W(各电机相线探测)
- TP_M1_ISA / TP_M1_ISC(电流采样模拟)
- TP_HRTIM_A1 / TP_HRTIM_A2(PWM 探测)

### 7.2 自检 LED ×3

- LED_PWR(红,3V3 上电)
- LED_STAT(绿,FOC 运行)
- LED_FAULT(红,DRV nFAULT 触发或 OCP)

### 7.3 单点星地

腿根板内部:GND_DIG / GND_ANA / PGND 各自 copper pour,**仅在 BOM_REF_LEG 测试点(板底中心)**用 0Ω 0805 单点连接。FFC_Power 的 PGND 与 BOM_REF_LEG 共面。

---

## ERC / DRC 检查清单

- [ ] HRTIM 6 通道死区 ≥ 100 ns(防共桥)
- [ ] DRV8323 SPI(配置寄存器)默认值合理(GAIN/OCP/IDRIVE)
- [ ] ADC 同步采样(ADC1+2 配 dual mode)
- [ ] 所有大电流路径 PCB 走线 ≥ 100 mil 或多层并联铜
- [ ] bulk 电容 < 30 mm 距 DRV8323 VM
- [ ] CAN 终端 60Ω+60Ω+4.7nF 已布
- [ ] 单点星地仅 BOM_REF_LEG 一处
- [ ] BOM 与 LF-HW-5 一致(每腿增量 ¥257)

## 后续 PCB 布局约束

- 三颗 DRV8323 + 18 颗 NMOS 一字排开,各占 30×30 mm
- bulk 电容紧贴 VBUS 入口,< 30 mm 到第一颗 DRV
- AS5047P 接口 JST-SH 远离 PWM 相线 ≥ 30 mm
- G474 在板中心,HRTIM 输出走线 ≤ 50 mm
- 4 层叠层:SIG-PWR-GND-SIG,中间层完整 GND + PWR
- 板底散热铜面 80×60 mm,3 颗 DRV 上方贴 1 cm² 散热铝
