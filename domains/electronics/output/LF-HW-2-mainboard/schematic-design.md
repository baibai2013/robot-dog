# LF-HW-2 主控板原理图分块设计

**版本**: v0.1
**日期**: 2026-05-21
**目的**: 把主控板分成 7 个原理图 sheet,每 sheet 独立可读,KiCad capture 时一一对应。

---

## Sheet 0 — Top / 互联总览

层次化原理图根。子 sheet 间总线与 net 全局命名:

| 全局 net 名 | 用途 |
|---|---|
| `VBUS_22V` | 22.2V 母线(从 BMS / FFC_Power 进) |
| `+5V` | 5V 内部轨(USB 共用) |
| `+3V3_DIG` | 主 3V3 数字 |
| `+3V3_ANA` | AS5047P 编码器电源(独立 LDO) |
| `GND_DIG` / `GND_ANA` / `PGND` | 三地系统,星点 GND_REF |
| `SPI_SCK` / `SPI_MOSI` / `SPI_MISO` | SPI3 共享总线 |
| `nCS_AS_0..7` | AS5047P 片选(74HC138 译码出 8 路) |
| `CAN_TX` / `CAN_RX` | ESP32-S3 TWAI ↔ TCAN1042HV |
| `CAN_FD_TX` / `CAN_FD_RX` / `nCS_FD` | MCP2517FD SPI(预留,U3 不贴) |
| `IMU_SDA` / `IMU_SCL` / `IMU_INT` | I²C0 → BMI270 |
| `LEG_UART_RX` / `LEG_UART_TX` | 子 MCU 调试串口转发 |
| `nRST_LEG` / `BOOT0_LEG` | 子 MCU 控制 |
| `LED_DBG_x4` | 状态 LED |

---

## Sheet 1 — 电源(power.kicad_sch)

### 1.1 VBUS 入口保护

```
FFC_Power VBUS ──┬── TVS SMBJ24A ── GND
                 │
                 ├── R1 1MΩ(放电)── GND
                 │
                 └── Q1 反接保护(P-MOS, AO3401, GS_th=-1V)
                       │
                       └── L1 ferrite BLM31KN601 ── VBUS_22V(板内)
```

**Q1 P-MOS 反接保护**:S 接 VBUS_in,D 接 VBUS_22V,G 经 R2 10kΩ 下拉到 GND,Zener D2 12V 钳位 G-S 防过压。正向时 G-S = -22V > -12V 钳位 → -12V,P-MOS 完全开通。反向时 P-MOS 体二极管反偏,无电流。

### 1.2 5V Buck

| 项 | 选型 |
|---|---|
| Buck IC | **TPS562201** SOT23-6,3A,VIN 4.5-17V → VOUT 0.76-7V |
| ⚠ 但 VBUS = 22.2V 超 17V | 改用 **MP2459DJ** SOT23-6,VIN 6-60V,0.6A,够主板 |
| 输入电容 | 10 µF 50V × 2 + 100 nF |
| 输出电感 | 22 µH/1A,Würth 7440620022 |
| 输出电容 | 22 µF 16V × 2 + 100 nF |
| 反馈分压 | R_top 56kΩ + R_bot 10kΩ → V_OUT = 0.81 × (1+56/10) = 5.34V → 调到 R_top 49.9kΩ → 5.05V |
| OCP/SCP | IC 内置 |

### 1.3 3V3 LDO(数字)

| 项 | 选型 |
|---|---|
| LDO | **AMS1117-3.3**(便宜)或 **AP2127K-3.3**(LDO,800mA,低噪声,推荐) |
| 输入 | +5V |
| 输出 | +3V3_DIG,500 mA |
| 入/出电容 | 4.7 µF + 100 nF / 4.7 µF + 100 nF |

ESP32-S3 模组峰值 ~500 mA(WiFi TX),AP2127K 800mA 余量充足。

### 1.4 3V3_ANA(编码器电源,独立)

| 项 | 选型 |
|---|---|
| LDO | **AP2127K-3.3** 第二颗,降噪声,单独供 AS5047P 阵列 |
| 输入 | +5V(避免与数字 3V3 共 LDO 串扰) |
| 输出 | +3V3_ANA,300 mA(8 颗 AS5047P × 16mA × 1.5 余量 = 192 mA) |
| 滤波 | 输出加 BLM31KN601 ferrite + 10 µF MLCC |
| 单点星地 | GND_ANA 仅在 GND_REF_STAR 测试点接 GND_DIG |

### 1.5 3V3 经 FFC 给腿端编码器(可选)

LF-HW-4 已规定 Signal-FFC pin1 = +3V3_ENC,**由腿驱动板本地 LDO 供电**(避免长 FFC 压降)。本主控板**不**经 FFC 输 3V3。

## Sheet 2 — ESP32-S3 主 MCU(mcu.kicad_sch)

### 2.1 模组选型

**ESP32-S3-WROOM-1-N16R8**:LX7 双核 240 MHz + 16 MB QSPI Flash + 8 MB OctSPI PSRAM,集成 PCB 天线,FCC/CE 认证。

| Pin | 模组引脚 | 用途(本板) |
|---|---|---|
| 1, 40 | GND | GND_DIG |
| 2 | 3V3 | +3V3_DIG |
| 3 | EN | 启动控制(R 10kΩ 上拉到 3V3 + RC 复位 100nF) |
| 4-15 | GPIO0-13 | 见 pinmap.md |
| 16-19 | GPIO14-21 | 见 pinmap.md(USB_D± 在此) |
| 20-39 | GPIO33-48 | 见 pinmap.md |

### 2.2 启动 / 烧录

- BOOT(GPIO0):S1 按键 + R 10kΩ 上拉,按下进 download mode
- RST:S2 按键 + EN 下拉
- USB-C(GPIO19/20)= USB_D-/D+:CH340 不需要,ESP32-S3 内置 USB-OTG
- 烧录走 USB-C,无需外挂 USB-UART

### 2.3 时钟 / 复位

- 模组内置 40 MHz 晶振,无需外置
- 复位 RC:R 10kΩ + C 100nF,上电 ~10 ms 拉低 EN

### 2.4 Decoupling

- 模组 3V3 旁路:10 µF + 100 nF + 10 nF × 3,**就近放置**(< 5 mm)

## Sheet 3 — CAN-FD 收发器(can.kicad_sch)

### 3.1 主路径(本期 = 经典 CAN 1 Mbps,FD-ready)

| IC | TCAN1042HVDQ1(SOIC-8) |
|---|---|
| Pin 1 TXD | ← ESP32 GPIO_TX_CAN(GPIO11,候选) |
| Pin 4 RXD | → ESP32 GPIO_RX_CAN(GPIO10) |
| Pin 3 VCC | +5V |
| Pin 2 GND | GND_DIG |
| Pin 7 CANH | → FFC_Signal pin 6 |
| Pin 6 CANL | → FFC_Signal pin 7 |
| Pin 5 STB | ← ESP32 GPIO_STB_CAN(GPIO9, 默认低=正常工作) |
| Pin 8 V_IO | +3V3_DIG(电平转换) |

### 3.2 终端电阻 + 共模

- 主板侧终端:60Ω + 60Ω split,中点 4.7nF 到 GND_DIG(共模抑制)
- 启用条件:本板永远是 CAN bus 一端 → 终端**永久接入**(2× 60Ω 0.1% 0603)

### 3.3 FD 升级路径(预留 U3,不贴)

MCP2517FD SOIC-14 footprint 留板:SPI4(GPIO4 SCK / GPIO5 MOSI / GPIO6 MISO / GPIO7 nCS_FD),INT 接 GPIO8。本期不贴,后续 FD 切换时贴 U3 + 跳线把 TCAN TXD/RXD 从 ESP32 切到 MCP2517FD。

## Sheet 4 — AS5047P SPI 阵列(encoder.kicad_sch)

### 4.1 拓扑

ESP32-S3 SPI3:SCK / MOSI / MISO 共享,nCS 由 74HC138 译码扩展到 8 路。

```
ESP32 SPI3 ──┬── SCK    ──► 8× AS5047P SCK
             ├── MOSI   ──► 8× AS5047P MOSI
             └── MISO   ◄── 8× AS5047P MISO(三态,nCS 高时高阻)

ESP32 GPIO[A2:A0] ──► 74HC138 ──► 8× nCS_AS_0..7
ESP32 GPIO_EN_DEC ──► 74HC138 G1(高有效使能)
```

### 4.2 本期 3 个编码器(经 Signal-FFC 远端)

⚠ **变更**:LF-HW-4 已规定 SPI 不上 FFC,AS5047P 在腿驱动板本地。所以**主控板的 AS5047P 阵列设计仅作整机扩展(直插主板的 IMU/末端力传感器编码器)留位**。本期单腿原型 LEG_LF 的 3 个编码器**不上**主控板,而由腿驱动板本地 SPI 读出后通过 CAN-FD 上报主控。

修正:**主控板本期只贴 0 颗 AS5047P,但保留 8 路 nCS 译码器电路 + footprint**,以备后续主板侧扩展(如躯干 IMU 替代 / 足端力传感器)。

### 4.3 译码器 74HC138

| Pin | 接 |
|---|---|
| A0/A1/A2 | ESP32 GPIO_A0/A1/A2 |
| G1(EN, 高有效) | ESP32 GPIO_EN_DEC(默认拉低,SPI 事务前置位) |
| G2A/G2B(EN, 低有效)| GND |
| Y0..Y7 | nCS_AS_0..7 → AS5047P 各片选(本期空脚 + 测试点) |
| VCC | +3V3_DIG |
| GND | GND_DIG |

### 4.4 信号完整性

- SCK/MOSI 串 33Ω 源端阻抗匹配
- MISO 加 10kΩ 上拉(三态浮空防误码)
- 3V3_ANA 与 3V3_DIG 隔离(LDO 独立)

## Sheet 5 — IMU(imu.kicad_sch)

### 5.1 选型

| IC | **Bosch BMI270**(LGA-14, 6-DOF, ±16g/±2000dps, 1.71V-3.6V) |
|---|---|
| 接口 | I²C @ 400 kHz(可升 1 MHz)/ 备选 SPI |
| Pin | I²C SDA/SCL → ESP32 I²C0 |
| INT1/INT2 | → ESP32 GPIO_IMU_INT1/2(运动检测中断) |
| ADDR | 0x68(SDO 接 GND) |

### 5.2 接地与噪声

- BMI270 单独 100 nF + 4.7 µF 旁路
- 远离 ESP32 模组天线 ≥ 15 mm
- I²C 上拉电阻 4.7 kΩ × 2(SDA, SCL)

## Sheet 6 — 接口与连接器(io.kicad_sch)

### 6.1 FFC 母座 ×2(本期 LEG_LF)

| 母座 | PN | Pin 数 |
|---|---|---|
| J1 Power-FFC(LEG_LF) | TE 2-2069716-4 | 14 |
| J2 Signal-FFC(LEG_LF) | Molex 0545481271 | 12 |

引脚映射严格按 `leg-ffc-interconnect.md`。

### 6.2 整机扩展位(本期不贴 footprint)

- J3-J5 Power-FFC + J6-J8 Signal-FFC(其余 3 腿)
- 板上丝印 "ALT_LEG_LR / RF / RR" 但 footprint 不贴

### 6.3 USB-C(调试 + 5V 备用供电)

| Pin | 用途 |
|---|---|
| VBUS | → 5V_USB(经 5.1kΩ CC1/CC2 协议),**与 +5V Buck 输出经肖特基 OR'd**(SS14)允许 USB 单独供电调试 |
| D+/D- | → ESP32 GPIO20/19(USB-OTG) |
| CC1/CC2 | 5.1 kΩ 下拉到 GND(声明 device 角色,5V) |

### 6.4 SWD / UART 调试排针

- 1.27 mm 排针 5-pin:3V3 / GND / TX(GPIO43) / RX(GPIO44) / nRST
- ESP32 默认 USB 烧录,SWD 备用

### 6.5 状态 LED ×4

- LED1 PWR(红,3V3 上电)
- LED2 STAT(绿,ESP32 LEDC 心跳)
- LED3 CAN(黄,CAN TX 活动)
- LED4 ERR(红,IK 报错 / E-stop 触发)

每 LED 串 1 kΩ 限流,LEDC 输出经 N-MOS(2N7002)灌电流。

### 6.6 紧急停机硬线

- E-STOP 拨钮(板边)→ FFC_Power pin 13(E_STOP)
- 主板侧:E_STOP 脚拉到 ESP32 GPIO_ESTOP(中断输入,默认上拉)
- 触发后:ESP32 立即广播 CAN 帧 ID 0x000(最高优先级)→ 子 MCU 关 SVPWM

## Sheet 7 — 测试点 / 接地 / Misc

### 7.1 测试点

- TP_VBUS / TP_5V / TP_3V3_DIG / TP_3V3_ANA(4 个电源测试点)
- TP_GND_DIG / TP_GND_ANA / TP_PGND / TP_GND_REF_STAR(4 个地测试点)
- TP_CAN_H / TP_CAN_L
- TP_SPI_SCK(信号完整性扫示波)

### 7.2 单点星地

```
GND_DIG ──┐
GND_ANA ──┼── 0Ω R_STAR1/2/3 ── BOM_REF_STAR ── PGND
PGND    ──┘
                                    │
                                    └── 大铜面到 FFC_Power PGND pin
```

R_STAR1/2/3 = 0Ω 0805 跳线;若调试 EMI 不通过,可改 BLM ferrite 或断开测试单地策略。

### 7.3 ID / Bring-up

- DIP4 拨码:板号(0-15),ESP32 启动读取作 CAN 节点 ID 后缀
- 测试 LED 自检序列(上电 → 4 LED 流水 → 进入 main loop)

---

## ERC / DRC 检查清单(KiCad capture 后)

- [ ] ERC 0 错误 / 0 警告(允许 N/C 引脚警告)
- [ ] 所有 nCS 默认上拉
- [ ] 所有 IO 有 ESD / 限流
- [ ] 单点星地仅 1 处连接(GND_REF_STAR)
- [ ] CAN 终端 60Ω+60Ω+4.7nF 已布
- [ ] Decoupling 就近(< 5 mm)
- [ ] BOM 与 LF-HW-5 一致

## 后续 PCB 布局约束(传 layout 阶段)

- ESP32-S3 模组阻焊开窗下方禁布(天线区净空)
- AS5047P 译码器与 ESP32 距离 < 30 mm
- 高速 SPI 走线 ≤ 50 mm,等长 ±5 mm
- VBUS 大电流回路最短(从 FFC 到 e-fuse 到 Buck 一字布局)
- 4 层叠层:SIG-GND-PWR-SIG,GND 平面完整(避免分割)
