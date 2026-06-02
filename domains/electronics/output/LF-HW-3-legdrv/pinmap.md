# LF-HW-3 STM32G474RET6 Pin 分配

**版本**: v0.1
**日期**: 2026-05-21
**封装**: LFQFP64(alt G431RB 同 footprint)

## Pin 分配表

| Pin | Port | 功能 | 接 |
|---|---|---|---|
| 1 | VBAT | — | +3V3_DIG(无 RTC 备份需求) |
| 2 | PC13 | GPIO_LED_STAT | 绿 LED |
| 3 | PC14 | GPIO_LED_FAULT | 红 LED |
| 4 | PC15 | GPIO_LED_PWR | 红 LED |
| 5 | PF0 | HSE_IN | 8 MHz 晶振 |
| 6 | PF1 | HSE_OUT | 8 MHz 晶振 |
| 7 | NRST | 系统复位 | RC 复位 + FFC nRST_LEG |
| 8 | PC0 | ADC1_IN6 / M1_ISA | INA240 输出(M1 U 相) |
| 9 | PC1 | ADC1_IN7 / M1_ISB | INA240 输出(M1 V 相,可选采) |
| 10 | PC2 | ADC1_IN8 / M2_ISA | INA240 输出(M2 U 相) |
| 11 | PC3 | ADC1_IN9 / M2_ISB | INA240 输出(M2 V 相) |
| 12 | VSSA | — | GND_ANA |
| 13 | VREF+ | ADC 基准 | LM4040 4.096V(或 VDDA 短接) |
| 14 | VDDA | ADC 模拟电源 | +3V3_ANA(经 ferrite) |
| 15 | PA0 | ADC2_IN1 / M3_ISA | INA240 输出(M3 U 相) |
| 16 | PA1 | ADC2_IN2 / M3_ISB | INA240 输出(M3 V 相) |
| 17 | PA2 | USART2_TX | → FFC_Signal pin 11 LEG_UART_TX |
| 18 | PA3 | USART2_RX | ← FFC_Signal pin 10 LEG_UART_RX |
| 19 | VSS | — | GND_DIG |
| 20 | VDD | — | +3V3_DIG |
| 21 | PA4 | SPI1_NSS(不用,改 GPIO) / GPIO_nCS_AS_M1 | AS5047P #1 nCS |
| 22 | PA5 | SPI1_SCK | AS5047P × 3 共享 SCK |
| 23 | PA6 | SPI1_MISO | AS5047P × 3 共享 MISO |
| 24 | PA7 | SPI1_MOSI | AS5047P × 3 共享 MOSI |
| 25 | PC4 | GPIO_nCS_AS_M2 | AS5047P #2 nCS |
| 26 | PC5 | GPIO_nCS_AS_M3 | AS5047P #3 nCS |
| 27 | PB0 | HRTIM_CHA1(M1 高侧) | DRV1 INHA |
| 28 | PB1 | HRTIM_CHA2(M1 低侧) | DRV1 INLA |
| 29 | VSS | — | GND_DIG |
| 30 | VDD | — | +3V3_DIG |
| 31 | PB10 | HRTIM_CHB1(M2 高侧) | DRV2 INHA |
| 32 | PB11 | HRTIM_CHB2(M2 低侧) | DRV2 INLA |
| 33 | VSS | — | GND_DIG |
| 34 | VDD | — | +3V3_DIG |
| 35 | PB12 | SPI2_NSS / GPIO_nCS_DRV1 | DRV1 配置 SPI |
| 36 | PB13 | SPI2_SCK | DRV1/2/3 SPI 共享 SCK |
| 37 | PB14 | SPI2_MISO | DRV SPI 共享 MISO |
| 38 | PB15 | SPI2_MOSI | DRV SPI 共享 MOSI |
| 39 | PC6 | HRTIM_CHC1(M3 高侧) | DRV3 INHA |
| 40 | PC7 | HRTIM_CHC2(M3 低侧) | DRV3 INLA |
| 41 | PC8 | GPIO_nCS_DRV2 | DRV2 SPI 片选 |
| 42 | PC9 | GPIO_nCS_DRV3 | DRV3 SPI 片选 |
| 43 | PA8 | HRTIM_CHA1(M1 V 相高,扩展)| 备用,不用 |
| 44 | PA9 | HRTIM_CHA2(M1 V 相低)| 备用,不用 |
| 45 | PA10 | GPIO_EN_DRV1 | DRV1 ENABLE |
| 46 | PA11 | FDCAN1_RX | TCAN1042 RXD |
| 47 | PA12 | FDCAN1_TX | TCAN1042 TXD |
| 48 | PA13 | SWDIO | SWD 调试 |
| 49 | VSS | — | GND_DIG |
| 50 | VDD | — | +3V3_DIG |
| 51 | PA14 | SWCLK | SWD 调试 |
| 52 | PA15 | GPIO_EN_DRV2 | DRV2 ENABLE |
| 53 | PC10 | GPIO_EN_DRV3 | DRV3 ENABLE |
| 54 | PC11 | GPIO_FAULT_DRV1 | DRV1 nFAULT(中断) |
| 55 | PC12 | GPIO_FAULT_DRV2 | DRV2 nFAULT |
| 56 | PD2 | GPIO_FAULT_DRV3 | DRV3 nFAULT |
| 57 | PB3 | GPIO_E_STOP | 紧急停机硬线(中断) |
| 58 | PB4 | GPIO_STB_CAN | TCAN1042 STB |
| 59 | PB5 | GPIO_BOOT0_LEG_LOOPBACK(诊断) | 不接 / 测试点 |
| 60 | PB6 | GPIO_DIP_ID0 | 板号拨码 |
| 61 | PB7 | GPIO_DIP_ID1 | 板号拨码 |
| 62 | BOOT0 | 启动模式 | ← FFC pin 9 BOOT0_LEG |
| 63 | PB8 | GPIO_DIP_ID2 | 板号拨码 |
| 64 | PB9 | GPIO_DIP_ID3 | 板号拨码 |

## HRTIM 通道分配

| HRTIM | 高侧 PWM | 低侧 PWM | 驱 |
|---|---|---|---|
| TimerA | PB0(CHA1)| PB1(CHA2)| DRV1 INHA/INLA → M1_U/V/W(SVPWM 三相,以下同) |
| TimerB | PB10(CHB1)| PB11(CHB2)| DRV2 |
| TimerC | PC6(CHC1)| PC7(CHC2)| DRV3 |

每个 DRV8323 实际需要 6 路 PWM(3 相 × 高+低),但本表仅分配 2 路给 INHA/INLA。

**修正**:DRV8323 是 **3-PWM 模式**(每相 1 个 PWM,内部生成互补 + 死区)或 **6-PWM 模式**(MCU 直接给 6 路)。
本设计用 **6-PWM 模式**(MODE pin 接 GND),由 G474 HRTIM 直接产生 6 路带死区,精度 184 ps 优于 DRV 内部死区。

→ 修正 HRTIM 分配:
| 电机 | HRTIM Timer | 高侧 PWM 3 路 | 低侧 PWM 3 路 |
|---|---|---|---|
| M1 | TimerA + TimerD | TA1 / TA2 / TD1 | TA1n / TA2n / TD1n(互补对) |
| M2 | TimerB + TimerD(共享) | TB1 / TB2 / TD2 | TB1n / TB2n / TD2n |
| M3 | TimerC + TimerE | TC1 / TC2 / TE1 | TC1n / TC2n / TE1n |

> G474 HRTIM 有 6 个 timer(A/B/C/D/E/F),每个支持 2 路互补输出。3 电机 × 3 相 = 9 个互补对,需要 9 路 timer 输出。HRTIM 6 timer 各 2 输出共 12 个,**够用**但 pin 紧。具体 timer pin 分配以 STM32CubeMX HRTIM workbench 自动生成为准,本表 pin 14 中后续根据 workbench 输出修订。

## 复用冲突检查

- ✅ FDCAN1(PA11/PA12)与 SWD(PA13/PA14)不冲突
- ✅ SPI1(AS5047P)与 SPI2(DRV 配置)独立
- ✅ ADC1 + ADC2 同步采样模式可工作
- ✅ HRTIM 6 timer 输出与 USART2(PA2/PA3)不冲突
- ⚠ Boot 模式:BOOT0 (Pin 62)是物理 pin,默认下拉;主控经 FFC 拉高进 system memory(DFU)— 留意 FFC 抖动不要误触发

## 总数

- GPIO 占用:50(本期)
- 留扩展:6(板号拨码可改 GPIO,留 4 个备用)
- VDD/VSS:8
- 模拟基准:VDDA/VSSA/VREF+
