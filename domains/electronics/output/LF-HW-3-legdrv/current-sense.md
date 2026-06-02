# LF-HW-3 电流采样设计

**版本**: v0.1
**日期**: 2026-05-21

## 1. 设计目标

| 项 | 指标 |
|---|---|
| 量程 | ±10 A 相电流(峰值蹬伸 8A + 25% 余量) |
| 精度 | ±0.5%(FOC 闭环要求 ±1%,留 2× 余量) |
| 带宽 | ≥ 50 kHz(电流环 10 kHz × 5× 余量) |
| 共模电压 | 0-30V(VBUS 22.2V + 余量) |
| 通道数 | 6(3 电机 × 2 相,V 相由 KCL 推) |
| ADC | G474 ADC1/ADC2 同步采样,12-bit @ 4.4 Msps |

## 2. 拓扑选择 — 低侧 shunt + INA240

### 2.1 三种电流采样位置对比

| 位置 | 优点 | 缺点 | 选/弃 |
|---|---|---|---|
| 低侧 shunt(在 NMOS-S 与 GND 之间) | 共模 0V,简单单端放大,DRV8323 内建 | 仅在低侧 ON 时可读,SVPWM 边沿短期间盲区(低占空比时不可见) | 弃(低速时盲区严重) |
| 在线 shunt(在相线上) | 全周期可见,共模 0-30V | 高边差分,需 INA240 类 PGA | **选** |
| 霍尔传感器(ACS758 / 类似) | 隔离,无 IR 损耗 | ¥10+/颗,带宽 50 kHz 紧 | 弃(成本高) |

### 2.2 INA240A2 在线 shunt 路径

```
M1_U_phase ── 1Ω 0.1% shunt ── 电机 U
                │      │
                ▼      ▼
            INA240A2 IN+/IN-(差分,共模 0-80V)
                │
                ▼
            OUT(差分,中点 1.65V)
                │
                ▼
            G474 ADC1_IN6(PC0)
```

INA240A2:增益 50V/V,带宽 400 kHz,共模抑制 132 dB @ DC、80 dB @ 50 kHz。

### 2.3 但是 — 在线 shunt 在大电流时损耗大

8A × 1Ω = 8V 压降?**不**,1Ω 是符号,实际 shunt 是 mΩ 级。修正:

| 项 | 计算 |
|---|---|
| Shunt 阻值 | 1 mΩ(选 1 mΩ ±0.5% 1206 Bourns CSS2H) |
| 8A 时压降 | 8 mV |
| 8A 时损耗 | I²R = 64 × 1mΩ = 64 mW(1206 封装额定 1W,余量 16×) |
| INA240A2 增益 50V/V → 输出 | 8 mV × 50 = 400 mV |
| ADC 量程 | 0-3.3V(VREF) |
| 中点偏置 | 1.65V(REF pin 接 3V3/2 分压) |
| 最大输入 ±10A | 10 mV × 50 = ±500 mV → ADC 1.15V ~ 2.15V |
| ADC LSB(12-bit, 0-3.3V) | 0.806 mV → 等效电流 0.806/50/1mΩ = 16 mA |
| 量化精度 | ±16 mA / ±10000 mA = **±0.16%** ✅ 优于 ±0.5% 目标 |

### 2.4 低侧 shunt 备用(DRV8323 内部 OPA)

DRV8323 内部 SOA/SOB/SOC 已布 100 µΩ / 100 mΩ 选择(本设计选 100 mΩ);信号 V_shunt = 8A × 100mΩ = 800 mV → DRV 内部 5V/V × = 4V 超 ADC 量程?

**修正**:DRV8323 OPA 增益可配 5/10/20/40 V/V,选 5V/V → 输出 4V > 3.3V VREF。

→ DRV 内部低侧 shunt 选 50 mΩ + 5V/V → 8A × 50mΩ × 5V/V = 2V → ADC 量程内,**作 OCP 触发 + 冗余监控**(不参与 FOC 闭环主路径)。

INA240 主路径:精度 ±0.5%,FOC 闭环。
DRV 内部低侧:精度 ±2%,OCP 跳保护(>10A 触发 DRV 自动关 PWM)。

## 3. ADC 配置

### 3.1 同步采样

ADC1 + ADC2 配 dual mode interleaved:
- ADC1 sample sequence:M1_U → M2_U → M3_U(3 channels, 13.5 cycles each)
- ADC2 sample sequence:M1_W → M2_W → M3_W
- 触发源:HRTIM TimerA EVT1(在 PWM 中点触发,即电流真值采样点)
- 采样速率:10 kHz × 6 通道 = 60 kHz,ADC1/2 各 30 kHz,远低于 4.4 Msps 上限
- DMA:ADC1/2 各一 DMA channel,把 6 个采样值落到 SRAM,中断驱动 FOC

### 3.2 触发对齐(电流真值采样点)

```
PWM 中心对齐:
   ─┐  ┌──────┐  ┌─
    │  │ 高侧 │  │
   GHA┘  └──────┘
   GLA──┐      ┌──
        │ 低侧 │
      ──┘      └──

   T_zero(全 0 矢量)中点 ── 电流环路 = 低侧 NMOS 导通,
                              shunt 上是真实相电流(无 SVPWM 噪声)
                              ★ ADC 触发点
```

HRTIM TimerA UPDATE 事件 = T_zero 中点,精度 184 ps,确保电流采样在去噪窗口。

### 3.3 偏移校准

上电时 EN_DRV 还低,所有 NMOS 关闭,此时 ADC 读 INA240 输出 = 中点偏置(理论 1.65V,实际 1.6-1.7V)。
启动序列:
1. 关 EN_DRV
2. 延时 10 ms 让 INA240 稳定
3. ADC 采 1024 次 INA240 输出取平均 = OFFSET_M1_U 等
4. FOC 中每帧电流 = (raw - OFFSET) / GAIN

## 4. PCB 布局约束

- shunt 1206 紧贴 NMOS-S 端(< 5 mm)
- INA240 紧贴 shunt(< 10 mm)
- 差分输入对走线长度匹配 ±1 mm,平行长度 < 30 mm
- 输出走 ADC 时穿过 GND_ANA 平面
- shunt 周围 5 mm 内 GND 大铜面(散热)
- shunt 跨接铜面 ≥ 100 mil(避免压降漂移)

## 5. BOM(每板)

| 物料 | 单价 | 数量 | 小计 |
|---|---|---|---|
| INA240A2(MSOP-8) | ¥6.5 | 6 | ¥39 |
| 1mΩ 0.5% 1206 shunt(Bourns CSS2H) | ¥3.5 | 6 | ¥21 |
| LM4040AIM3-4.1(VREF 4.096V,SOT-23,可选,提精度) | ¥4.5 | 1 | ¥4.5(若用 VDDA 直接作 VREF 则不贴) |
| **小计** | | | **¥64.5** |

> 6 颗 INA240 单板,但 BOM v1.1 单台 12 颗(4 腿)= ¥78,与 § 9.2 单台 BOM 一致。

## 6. 验证清单(交 firmware / testing)

- [ ] 上电偏移校准 ±1 LSB 内
- [ ] 静态电流(电机不转)读数 < 50 mA(等效噪声)
- [ ] 阶跃响应:从 0 跳到 5A,稳定时间 < 100 µs
- [ ] CMRR @ 30 kHz PWM 噪声:相电流读数无 SVPWM 频率分量(FFT 验证)
- [ ] OCP 触发(10A)→ DRV nFAULT → G474 中断 → 关 ENABLE 总耗时 < 50 µs
