# LF-HW-2 主控板 ESP32-S3 GPIO Pin 分配

**模组**: ESP32-S3-WROOM-1-N16R8
**版本**: v0.1
**日期**: 2026-05-21

## ESP32-S3 GPIO 全表

| GPIO | 功能(本板) | 备注 |
|---|---|---|
| 0 | BOOT(下载模式) | S1 按键 + 10kΩ 上拉 |
| 1 | NC(留扩展) | |
| 2 | NC(留扩展) | |
| 3 | NC(留扩展) | strapping pin,慎用 |
| 4 | SPI4_SCK(MCP2517FD,FD 升级用) | 本期空脚 |
| 5 | SPI4_MOSI | 本期空脚 |
| 6 | SPI4_MISO | 本期空脚 |
| 7 | SPI4_nCS_FD | 本期空脚 |
| 8 | SPI4_INT_FD(MCP2517FD 中断) | 本期空脚 |
| 9 | CAN_STB(TCAN1042HV 待机) | 默认输出 0(正常工作) |
| 10 | CAN_RX(TWAI) | TCAN1042HV pin 4 |
| 11 | CAN_TX(TWAI) | TCAN1042HV pin 1 |
| 12 | SPI3_SCK(AS5047P 阵列) | 本期不接(腿端读) |
| 13 | SPI3_MOSI | |
| 14 | SPI3_MISO | |
| 15 | DEC_A0(74HC138) | |
| 16 | DEC_A1 | |
| 17 | DEC_A2 | |
| 18 | DEC_EN(74HC138 G1) | 默认 0,SPI 事务前置位 |
| 19 | USB_D-(USB-OTG) | USB-C |
| 20 | USB_D+(USB-OTG) | USB-C |
| 21 | LED_STAT(绿) | LEDC PWM 心跳 |
| 26-32 | (PSRAM 内部占用) | 不可用 |
| 33 | NC(留扩展) | |
| 34 | NC(留扩展) | |
| 35 | LED_CAN(黄) | CAN TX 活动 |
| 36 | LED_ERR(红) | E-stop 触发 |
| 37 | E_STOP_IN(中断) | 板边拨钮 + FFC pin 13 |
| 38 | nRST_LEG | 子 MCU 复位 |
| 39 | BOOT0_LEG | 子 MCU 启动模式 |
| 40 | LEG_UART_TX | → FFC_Signal pin 11 |
| 41 | LEG_UART_RX | ← FFC_Signal pin 10 |
| 42 | I2C_SCL(IMU) | BMI270 |
| 43 | UART0_TX(USB CDC + SWD/UART 排针) | 默认日志 |
| 44 | UART0_RX | |
| 45 | I2C_SDA(IMU) | BMI270 |
| 46 | strapping(JTAG_SEL) | 不用,留默认 |
| 47 | DIP_ID0 | 板号拨码 |
| 48 | DIP_ID1 | 板号拨码 |

> DIP_ID2/ID3 未分配,改用 GPIO33/34 → 板号支持 0-15。

## 复用冲突检查

- ✅ TWAI(CAN)peripheral 仅占 GPIO10/11(任意 GPIO 都可,选近 TCAN 位置)
- ✅ SPI3 + SPI4 互不冲突(物理双 SPI 控制器)
- ✅ I2C0 / UART0 / UART1(LEG)/ USB 互不冲突
- ✅ Strapping pin(GPIO0/3/45/46)默认值已检查不影响启动

## 总数

- 占用 GPIO:24(本期)
- 留扩展:6(GPIO1/2/33/34 + DIP_ID2/ID3 备用)
- 不可用:7(GPIO26-32 PSRAM)

## ESP32-S3 模组引脚位置(参考布局)

模组 41 pin LCC + 屏蔽,本表为逻辑分配,具体引脚位置与 IC 物理脚号映射见 ESP32-S3-WROOM-1 datasheet § 2.3。
