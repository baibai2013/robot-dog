# LF-HW-3 单腿驱动子板电源树

**版本**: v0.1
**日期**: 2026-05-21

## 1. 拓扑

```
FFC_Power VBUS×5(并联)─┬── 反接保护 P-MOS(AOTL66811L)── VBUS_22V(板内)
                         │
                         ├── TVS SMBJ24A → PGND
                         │
                         ├── Bulk 1500µF/35V Rubycon ZLH ── PGND
                         │
                         ├── 22µF/35V MLCC × 4 ── PGND
                         │
                         ├── 3× DRV8323RS VM(各串 10Ω + 100nF 滤波)
                         │
                         └── MP2459DJ Buck → +5V
                                            │
                                            ├── AP2127K LDO #1 → +3V3_DIG
                                            │
                                            └── AP2127K LDO #2 → +3V3_ANA(给 AS5047P × 3 + FFC pin1 引出)
```

## 2. 电流预算

| 轨 | 负载 | 持续 mA | 峰值 mA | 容量 | 余量 |
|---|---|---|---|---|---|
| VBUS(瞬态) | 3 电机蹬伸 | 6000 | 14000 | FFC 5×2A=10A 持续 + bulk 扛瞬态 | OK |
| +5V | 3× DRV8323 数字 + MOS 栅驱平均 + Buck 自身 | 200 | 350 | 600 mA | 1.7× |
| +3V3_DIG | G474 + 3× DRV 数字 + INA240 + LED | 150 | 250 | 800 mA | 3.2× |
| +3V3_ANA | 3× AS5047P 本地 + FFC pin1 给主板侧(实际不用)+ INA240 REF | 60 | 80 | 800 mA | 10× |

## 3. Bulk 电容设计

### 3.1 瞬态需求

3 电机同时蹬伸,峰值瞬态 14A 持续 5 ms(转矩脉冲),允许 ΔV_bus = 0.5V

C_min = ΔI × Δt / ΔV = 14 × 0.005 / 0.5 = **140 µF**

考虑 ESR 引起的瞬态压降:Rubycon ZLH 1500µF ESR ~ 30 mΩ,8A 瞬态 → 240 mV,在余量内。

选 **1500 µF / 35V Rubycon ZLH**:5000 h @ 105°C 寿命,折算 50°C 工作温度 = 80000 h(9 年)。

### 3.2 高频去耦 MLCC

22 µF / 35V X7R 1210 ×4 并联,ESL ~ 1 nH × 4 / 4 = 0.25 nH,瞬态 dI/dt 8A/100ns 引起电压冲击 = L × dI/dt = 0.25 nH × 80 MA/s = 20 mV(忽略)。

## 4. 反接保护(P-MOS AOTL66811L)

| 项 | 值 |
|---|---|
| V_DS_max | -60V > -22.2V × 2 = -44.4V(双倍裕量) |
| I_D | -100A 持续(>>6A 巡航) |
| R_DS(on) @ V_GS=-10V | 1.6 mΩ → P_loss = 6² × 1.6mΩ = 58 mW(优秀) |
| 封装 | DPAK-7,板底大铜面散热 |

电路:
- S 接 FFC_Power VBUS in,D 接 VBUS_22V 板内
- G 经 R 10kΩ 下拉到 PGND
- Zener D 12V(P6KE12A)钳位 G-S 防过压

## 5. 5V Buck(MP2459DJ)

输入 22.2V → 5.05V / 600 mA(裕量 ×3 from 200 mA 持续)

设计同主控板,L=22 µH,Cout=22 µF×2,反馈分压 R_top=49.9k / R_bot=10k = 4.99 → 5.04V。

## 6. 3V3 LDO ×2(AP2127K-3.3 / SOT-89)

### 6.1 LDO #1 → +3V3_DIG(150mA 持续)

| 项 | 值 |
|---|---|
| Vin = 5V | OK |
| Vout = 3.3V | OK |
| 压降 | (5-3.3) × 0.15 = 255 mW |
| T_j @ T_a 50°C, θ_JA 40°C/W | 50 + 10.2 = 60°C(凉) |

### 6.2 LDO #2 → +3V3_ANA(60mA 持续)

| 项 | 值 |
|---|---|
| 压降 | (5-3.3) × 0.06 = 102 mW |
| 噪声 | < 30 µVrms(AP2127K typical),AS5047P 要求 < 100 µVrms ✅ |

### 6.3 数字 / 模拟隔离

LDO #2 输入加 BLM31KN601 ferrite + 10 µF MLCC,输出加 BLM31KN601 ferrite + 10 µF MLCC,数字 LDO #1 输出仅一个 ferrite。

## 7. DRV8323 输入滤波

每颗 DRV8323 VM pin:
- 串 10Ω 0805(限制 inrush + dV/dt 滤波)
- 旁路 100 nF + 1 µF MLCC(就近)

3 颗 DRV 共享 bulk,但各自有独立 10Ω + 100nF 隔离避免互扰。

## 8. 上电时序

```
t=0:       FFC_Power VBUS 接入(主控 e-fuse 启用)
t=10 µs:   反接 P-MOS 导通,VBUS_22V 上升
t=200 µs:  Bulk 充满
t=10 ms:   5V Buck 稳定
t=15 ms:   3V3_DIG / 3V3_ANA 稳定
t=20 ms:   nRST_LEG 释放(主控控制)
t=200 ms:  G474 启动,自检
t=300 ms:  G474 配置 DRV8323 SPI 寄存器
t=350 ms:  G474 拉高 EN_DRV1/2/3,栅驱启动(电机相线带电但占空 50% 静止)
t=400 ms:  G474 校准 ADC 偏移,准备进入 FOC 主循环
t=500 ms:  收到主控 CAN-FD 第一帧(同步建链),进入闭环
```

## 9. 失效模式

| 失效 | 检测 | 响应 |
|---|---|---|
| FFC_Power VBUS 反接 | P-MOS 截止 | 板不上电,无损 |
| VBUS 过压 > 28V | TVS SMBJ24A 钳位 | 软触发主控板 e-fuse 跳闸 |
| Bulk 电解失效(开路) | 瞬态时 V_bus 大幅下跌(主控可监测) | 主控降级 IK(L1/L2/L3) |
| Bulk 短路 | 板烧毁 | (避免)选高质量 Rubycon ZLH + 串 PTC ⚠ 不上 PTC,本设计接受这一风险 |
| 5V Buck 故障 | G474 检测 +5V 通过 ADC 分压 | G474 报 CAN 故障帧 |
| 3V3 LDO 故障 | G474 不上电(自然 dead)| 主控超时 → 重启腿(nRST_LEG 周期触发) |
| MOSFET 击穿短路 | DRV nFAULT + 电流采样异常 | G474 拉低所有 EN_DRV,广播 CAN 紧急停机 |

## 10. 单点星地

```
FFC_Power PGND ──┐
                 │
GND_DIG ── (R_STAR1 0Ω)──┐
                         │
GND_ANA ── (R_STAR2 0Ω)──┼── BOM_REF_LEG(板底中心,测试点)
                         │
                         └── 大铜面 30×30 mm
                                 │
                                 └── PGND 大铜面汇合
```

R_STAR1/2 = 0Ω 0805,允许调试期断开测单地策略。FFC_Power PGND 带的功率回流不经 GND_DIG / GND_ANA。
