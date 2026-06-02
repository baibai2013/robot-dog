# LF-HW-2 主控板电源树

**版本**: v0.1
**日期**: 2026-05-21

## 1. 电源树拓扑

```
                  +5V_USB(USB-C 供电)
                       │
                       ▼ SS14 OR'd
22.2V VBUS ── e-fuse(MIC2026A 1A) ── MP2459 Buck ── +5V ──┬── AP2127K LDO ── +3V3_DIG(500 mA)
              │                                            │
              │                                            └── AP2127K LDO #2 ── +3V3_ANA(300 mA)
              │
              └── (PGND 单独路径,不经主板内部 Buck,直送腿端 FFC_Power)
```

## 2. 电流预算

| 轨 | 负载 | 持续 mA | 峰值 mA | LDO/Buck 容量 | 余量 |
|---|---|---|---|---|---|
| +5V | Buck 输出主轨 | 200 | 350(USB OTG burst) | 600 mA(MP2459) | 1.7× |
| +3V3_DIG | ESP32 模组(WiFi)+ TCAN1042 + 74HC138 + IMU + LED | 250 | 500(WiFi TX) | 800 mA(AP2127K)| 1.6× |
| +3V3_ANA | (本期 0 颗 AS5047P,扩展时 8 × 16 mA = 128 mA) | 0 | 0(本期) | 800 mA | ∞ |
| VBUS_22V → FFC_Power | 1 腿(本期) | 6000 | 14000(瞬态) | e-fuse 8A 持续 | OK |

## 3. e-fuse 选型

| IC | MIC2026A-1YM(SOIC-8) |
|---|---|
| 输入 | 22.2V VBUS(承受 0-30V) |
| EN | ESP32 GPIO_EN_LEG_PWR(默认 0,启动后软上电) |
| OCP | 限流 8A(单腿巡航 6A + 25% 余量) |
| 输出 | → FFC_Power VBUS pin |
| FAULT | → ESP32 GPIO_FAULT_LEG(中断输入) |

## 4. 5V Buck 计算(MP2459DJ)

输入 VBUS = 22.2V(BMS 满电 25.2V → 放电终点 19.5V),输出 5.05V/600mA
- 占空比 D = 5.05 / 22.2 = 22.7%
- 电感纹波 ΔI_L = (V_in - V_out) × D / (L × f_sw) = (22.2 - 5.05) × 0.227 / (22 µH × 1 MHz) = **177 mA**
- 输出电容纹波 ΔV_out = ΔI_L / (8 × C × f_sw) = 0.177 / (8 × 22 µF × 1 MHz) = **1 mV**(优秀)
- 效率估计:η ≈ 88% @ 600mA(数据手册典型)
- 输入功率:P_in = 5.05 × 0.6 / 0.88 = 3.44W,输入电流 = 3.44 / 22.2 = 155 mA

## 5. 3V3 LDO 计算(AP2127K-3.3)

| 项 | 值 |
|---|---|
| Dropout @ 500 mA | 200 mV(数据手册典型) |
| Vin 5V → Vout 3.3V | 1.7V 压降,远 > Dropout,OK |
| 功耗 | (5 - 3.3) × 0.5 = 850 mW |
| Junction T | T_a 50°C + 850 mW × 70 °C/W(SOT-89) = 50 + 60 = **110°C** ⚠ 偏高 |
| 缓解 | 加大 PCB 散热铜皮(底面 GND 大铜面 30×30 mm)→ θ_JA ~ 40°C/W → T_j = 50 + 34 = 84°C OK |

## 6. 反接保护 P-MOS 选型

| IC | AO3401(SOT-23) |
|---|---|
| V_DS | -30V max,够 22.2V |
| I_D | 4A 持续(管温 25°C),> 单腿 6A 但本路径只主控板内部 ~155 mA |
| R_DS(on) @ V_GS=-10V | 60 mΩ → P_loss = 0.155² × 0.06 = 1.4 mW(可忽略) |

## 7. 接地策略详图

```
         FFC_Power PGND ────┐
                            │
GND_DIG ─── (R_STAR1 0Ω)──┐ │
                          │ │
GND_ANA ─── (R_STAR2 0Ω)──┼─┴── BOM_REF_STAR(测试点 + 单点连接)
                          │
TP_GND_REF_STAR ──────────┘
```

- GND_DIG / GND_ANA / PGND 各自有独立 copper pour,在主板**仅一处**汇合
- R_STAR1/2 = 0Ω 0805(允许调试期断开测量)
- 走线规则:任何信号回流不得跨越星地分割线

## 8. 上电时序

```
t=0:       VBUS 接入
t=10 ms:   Buck 5V 稳定
t=15 ms:   3V3_DIG / 3V3_ANA 稳定
t=30 ms:   ESP32 EN 释放,启动 boot
t=200 ms:  ESP32 应用启动,自检 LED 流水
t=300 ms:  ESP32 拉高 GPIO_EN_LEG_PWR,e-fuse 软上电腿
t=350 ms:  腿驱动板 3V3 稳定,子 MCU 启动
t=500 ms:  CAN-FD 第一帧 hello,主腿握手
```

## 9. 失效模式 / 保护

| 失效 | 检测 | 响应 |
|---|---|---|
| VBUS 反接 | P-MOS 截止,无电流 | 无损,板不上电 |
| VBUS 过压(> 28V) | TVS SMBJ24A 钳位,e-fuse 触发 | 软掉电 |
| 5V 短路 | MP2459 内置 OCP 折返 | 进 hiccup,等待恢复 |
| 3V3 短路 | AP2127K 内置 OCP + TSD | 进保护,自恢复 |
| 腿端短路 | e-fuse OCP 8A 触发,FAULT 中断 | ESP32 关 EN_LEG_PWR,广播 CAN 告警 |
| 反接保护 P-MOS 短路失效 | TVS 钳位 + e-fuse 二级保护 | 板可能损但不波及电池 |
