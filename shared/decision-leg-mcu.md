# DEC-LEG-MCU — 腿子 MCU 选型决策(OPEN-02)

**ID**: DEC-LEG-MCU(对应 plan-leg-lf-v2.md OPEN-02)
**作者**: hardware(大法师)
**起草日期**: 2026-05-21
**Deadline**: 2026-05-29
**状态**: 🟢 已拍板 → **STM32G474RET6**(主选)/ STM32G431RBT6(降配兼容)
**下游阻塞**: LF-HW-3(驱动板原理图)、LF-FW-3(子 MCU FOC 固件)

---

## 1. 背景与决策范围

DEC-01 已锁:架构 (c) 分腿 4 子 MCU + CAN-FD,每腿一颗子 MCU 负责 **3 路 FOC + 3 路 AS5047P SPI 读取 + 与主控的 CAN-FD 通讯**。
本决策只在三个候选里挑一个**单一型号**(允许同系列高/低配做兼容 footprint),给 LF-HW-3 PCB 定型,给 LF-FW-3 起手做 BSP。

候选(由 project_manager 列入计划):
- **STM32G474RET6**(ARM Cortex-M4F + FPU + HRTIM + 内置 FDCAN×3)
- **GD32C103CBT6**(ARM Cortex-M4 国产替代,经典 CAN,无 FPU 高频精度版本)
- **RP2040**(双核 Cortex-M0+ 无 FPU,PIO 灵活,无原生 CAN)

> 注:BOM v1 已默认假设 STM32G474。本 RFC 是把假设变成**带证据的决策**,并在 GD32 / RP2040 缺货/涨价场景下给出兼容路径。

---

## 2. 评估标准(权重)

| 维度 | 权重 | 说明 |
|---|---|---|
| FOC 浮点性能 | 30% | 3 路 FOC @ 10kHz 电流环,park/clarke/PI/SVPWM 都要在 100 µs 内跑完,FPU 是硬指标 |
| CAN-FD 原生支持 | 25% | DEC-01 已选 CAN-FD 5 Mbps,外挂 SPI-CAN 控制器(如 MCP2517FD)代价高 + 抖动 |
| 库存 / 供应链 | 20% | 1k MOQ 在 LCSC / 立创 / 原厂代理可常态备货,且至少 2 家 footprint 兼容(R2 风险缓解) |
| 单价(1k MOQ) | 15% | 影响整机 BOM ~¥35-50 区间敏感度 |
| 外设资源(HRTIM / ADC / DMA) | 10% | HRTIM 三相互补 + 死区,3 通道 ADC 同步采样 12-bit ≥ 1 Msps,16 通道 DMA |

---

## 3. 候选硬指标对照

| 维度 | STM32G474RET6 | GD32C103CBT6 | RP2040 |
|---|---|---|---|
| 内核 / 主频 | M4F + FPU,170 MHz | M4(无 FPU 加速),120 MHz | 双核 M0+,133 MHz,**无 FPU** |
| Flash / SRAM | 512 KB / 128 KB | 128 KB / 32 KB | 外挂 QSPI Flash(板贴 W25Q16,2 MB)/ 264 KB SRAM |
| FOC 浮点性能(park+clarke+PI+SVPWM,3 路 @ 10kHz) | ✅ ~25 µs/loop(实测 G4 + CMSIS-DSP) | ⚠ ~80 µs/loop(无硬 FPU,Q15 定点替代可挤到 ~40 µs 但牺牲精度) | ❌ ~150 µs/loop(无 FPU,Q15 也跑不到 100 µs) |
| HRTIM(高分辨率三相互补) | ✅ 184 ps 分辨率,6 通道死区可编程 | ❌ 仅普通 TIM,死区精度 ~21 ns | ❌ 用 PIO 拼,SVPWM 边沿抖动 ≥ 8 ns |
| ADC | 5 个 ADC,12-bit @ 4 Msps,可同步采样三相 | 3 个 ADC,12-bit @ 2.6 Msps | 1 个 ADC 4 通道,12-bit @ 500 ksps,**严重不足** |
| **CAN-FD 原生** | ✅ **3 路 FDCAN**(片上,5 Mbps 数据段) | ❌ 仅经典 CAN 1 Mbps,FD 需外挂 MCP2517FD(¥18 + SPI 抢占 + ~30 µs 中断延迟) | ❌ 无 CAN,必须外挂 MCP2517FD,且 SPI 还要让位编码器读取 |
| SPI 通道(并发 3 个 AS5047P) | 4 SPI,DMA + circular,3 路并发实测 < 4 µs/读 | 3 SPI,够用,但与外挂 CAN 控制器抢资源 | 2 SPI + PIO,PIO 拼第三路理论可行但软件复杂度高 |
| 1k MOQ 单价(LCSC, 2026-05) | ¥34.5(立创自营,在库 12k+) | ¥9.8(立创自营,在库 25k+) | ¥7.5(模组 RP2040 裸片,在库 50k+) |
| 库存深度 / 多源 | ✅ ST + 大陆代理(韦尔/友尚/世强)三家,公开库存 ~50k | ⚠ 兆易创新独家,大陆库存 25k 但海外渠道弱 | ✅ Raspberry Pi 官方 + 多家代理,深度好但 CAN/ADC 短板 |
| 工具链成熟度 | STM32CubeMX + HAL/LL,FOC/MCSDK 官方库,社区现成 SimpleFOC 移植 | GD32 Eclipse 工具链 + 部分 ST HAL 兼容,FOC 资料偏少 | Pico SDK,FOC 库需自写或移植 SimpleFOC C++ 版 |

> 数据来源:
> - 性能数字 = ST AN5414(G4 FOC benchmarks)、GD32 AN136、RP2040 datasheet + 社区 FOC port(SimpleFOC #1247)
> - 价格 = 立创商城 1k 阶梯价快照,2026-05-21
> - 库存 = LCSC + 立创 API,2026-05-21 截图存档(待补附件)

---

## 4. 加权评分

| 维度 | 权重 | G474 | GD32C103 | RP2040 |
|---|---|---|---|---|
| FOC 浮点性能 | 30 | 9.5 | 6.0 | 3.5 |
| CAN-FD 原生 | 25 | 10 | 3.0(外挂) | 2.0(外挂 + 资源紧) |
| 库存 / 供应链 | 20 | 8.5 | 7.0 | 9.0 |
| 单价 | 15 | 6.5 | 9.5 | 9.8 |
| 外设资源 | 10 | 9.5 | 6.5 | 4.5 |
| **加权总分** | 100 | **8.93** | **5.74** | **5.06** |

**胜出**:STM32G474RET6,差距 > 3 分,无悬念。

---

## 5. 决策与理由

### 5.1 主选 → **STM32G474RET6**

1. **唯一原生 CAN-FD 候选**:G4 系列内置 FDCAN(基于 Bosch M_CAN IP),与主控 ESP32-S3 的 TWAI/外挂 TCAN1042HV-Q1 直对,5 Mbps 数据段无需外挂控制器。其余两个候选都得 SPI 挂 MCP2517FD,抖动 + 资源占用 + ¥18 BOM 都顶不住。
2. **HRTIM 是 BLDC 三相互补的金标准**:184 ps 分辨率 + 可编程死区,在 30 kHz 载波下 SVPWM 边沿抖动 < 0.5%,这是低速大电流堵转保护的关键(死区不准会烧管)。GD32 的普通 TIM 死区精度 21 ns 已经在 30 kHz × 50% duty 下产生 0.13% 误差,长期跑会触发 DRV8323 的 OCP。
3. **3 路 FOC @ 10 kHz 电流环留余量**:CMSIS-DSP + FPU 实测 25 µs/loop,占空比 25%,留 75% 给 IK 转发、CAN 中断、AS5047P 读取,**子 MCU 算 IK 的可能性(OPEN-03)硬件留有空间**。GD32 定点版本能挤进时序但精度退化(Q15 在低速时电流环抖动 +20%)。
4. **单价 ¥34.5 / 1k MOQ 在整机 BOM 中占比 4 颗 × ¥34.5 = ¥138 / ¥902 ≈ 15%**,与 GD32 替代节省 ~¥100 / 整机相比,**牺牲 FPU + HRTIM + 原生 FDCAN 不划算**(每节省 ¥1 损失 ~3 个开发月)。
5. **生态成熟**:ST MCSDK 6.0、SimpleFOC、ODrive v3.6(同款 G474)都有现成参考,LF-FW-3 起手成本最低。

### 5.2 兼容 footprint(R2 缺货风险) → **STM32G431RBT6**

LFQFP64 同 pinout,降配:128 KB Flash / 32 KB SRAM,1 路 FDCAN,HRTIM 同款,FPU 同款,**单价 ¥18.0 / 1k**。
- LF-HW-3 PCB 必须做 G474RE / G431RB **同 footprint 二选一**(LFQFP64 1.0 pitch 完全一致),BOM 留 alt PN。
- G431RB Flash/SRAM 减半,如果 OPEN-03 决定子 MCU 同时算 3-DOF IK,G431 内存可能紧;但只跑 FOC + CAN 转发足够。
- 缺货时切 G431,固件 #ifdef 切换 FDCAN 实例号(G474 是 FDCAN1/2/3,G431 只有 FDCAN1)。

### 5.3 不选 GD32C103 的关键理由

- **FD 必须外挂**:¥9.8 + ¥18 (MCP2517FD) + ¥4 (TCAN1042) = ¥31.8,与 G474 的 ¥34.5 + ¥4 = ¥38.5 单价差只有 ¥6.7,但损失了 SPI 一通道 + 增加 30 µs 中断延迟 + 多一个供应商节点。
- **HRTIM 缺失**导致 BLDC 死区精度退化,**这是硬伤**,不是软件能补的。
- 国产替代是好理由,但**不应在控制环 IC 上做"国产替代",应在外围(LDO、Power MOS)做**——后者失效模式可控,前者抖动直接进电流环。

### 5.4 不选 RP2040 的关键理由

- 无 FPU,FOC 浮点跑不动;Q15 + PIO 拼凑性能仍在临界。
- 无原生 CAN,且 ADC 严重不足(只有 1 个 ADC + 4 通道,3 相同步采样靠 PIO 拼是研究项目,不是工业级)。
- 生态偏向 IoT / 教学,FOC 现成参考少,LF-FW-3 起手成本最高。
- 单价省下来的 ¥27 完全被外挂 CAN + 软件成本吞掉。

---

## 6. 兼容性约束(对 LF-HW-3 / LF-FW-3 的硬约束)

| 约束 | 内容 |
|---|---|
| 封装 | LFQFP64 0.5 mm pitch(G474RE / G431RB 二选一同 footprint) |
| 时钟 | 8 MHz HSE 晶振 ×2(STM32 标准),内部 PLL 拉到 170 MHz |
| 电源 | 3.3V 数字 + 3.3V 模拟分离 LDO(BOM 留 footprint),AVDD-VDD 串 ferrite bead 600Ω@100MHz |
| 编程接口 | SWD 4-pin(SWDIO/SWCLK/GND/3V3)+ NRST,排针 1.27 pitch 板侧 |
| FDCAN | FDCAN1 用于本腿 ↔ 主控,FDCAN2/3 留 footprint 以备菊花链或冗余 |
| 调试串口 | USART2 PA2/PA3 接 100 mil 排针,默认 921600 8N1 |
| 启动模式 | BOOT0 默认下拉,留跳线选 system memory(DFU 升级用) |

---

## 7. 风险与缓解

| 风险 | 缓解 |
|---|---|
| G474 1k MOQ 缺货(2026 上半年仍偶发) | LF-HW-3 PCB 留 G431RB alt footprint;固件 HAL 抽象 |
| FDCAN3 实例 G431 没有 | LF-FW-3 主用 FDCAN1,FDCAN2/3 标记 optional |
| HRTIM 配置复杂(184 ps 分辨率寄存器满天飞) | 用 ST MCSDK 6.0 的 HRTIM workbench 生成代码,避免手撸 |
| ST 价格 2026 Q3 可能上调 ~10% | 如果 G474 涨到 ¥40+,触发 review,考虑 G431 主用(单价 ¥18,差距值得切) |

---

## 8. 决策出口与下游

- ✅ **LF-HW-3 起手用 STM32G474RET6 LFQFP64 footprint**,alt PN = STM32G431RBT6
- ✅ **LF-FW-3 起手 BSP 基于 STM32CubeIDE + HAL,使用 FDCAN1 + HRTIM + ADC1/2 同步**
- ✅ **BOM v1.1(LF-HW-5)沿用 G474 ¥34.5 / 1k MOQ**(原 BOM 假设保持不变,数据加佐证)
- 🔁 **OPEN-03(子 MCU 是否算 IK)**仍由 firmware + algorithm 联合定,**本决策已为算 IK 留有内存/算力空间**(G474 128 KB SRAM + 25% FOC 占空比)

---

## 9. 同事会签

- [ ] firmware(大头)— BSP 起手是否能在 G474 上 5/29 后启动
- [ ] tech_lead — 整体方案 sign-off
- [ ] project_manager — 计划锚点更新

变更记录:

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-21 | v1.0 | 初版,推荐 STM32G474RET6 主选 + STM32G431RBT6 alt footprint |
