# LF-MECH-2 + LF-MECH-3 done

**完成日期**: 2026-05-21
**Owner**: mechanical (Dave)
**Deadline**: 2026-06-02 (提前 12 天)
**状态**: ✅ done — ⚠️ 但**质量超 v2 70g 目标 83%**,需要 PM 决策

## 产物

7 个 STEP + 3 个 JSON + estimates.json + 源码:

```
parts/
  femur_left_v2.step              ← 默认指向 wall_3mm
  femur_left_v2_w2.step           43.8 g
  femur_left_v2_w3.step           54.8 g
  femur_left_v2_w4.step           65.1 g
  femur_left_v2.json
  tibia_left_v2.step              ← 默认指向 wall_3mm
  tibia_left_v2_w2.step           28.9 g
  tibia_left_v2_w3.step           36.6 g
  tibia_left_v2_w4.step           43.4 g
  tibia_left_v2.json
  hip_abductor_left_v2.step       35.8 g(单梯度)
  hip_abductor_left_v2.json
output/LF-MECH-2-3/
  build_legparts_v2.py            源码可重跑
  estimates.json                  力学/几何/质量摘要
  done.md                         本文件
```

## 关键设计参数

| 件 | 截面 (W×H mm) | 长度 mm | 减重孔 |
|---|---|---|---|
| femur | 25 × 18 | 80 | 3× ⌀12/⌀10/⌀8(梯度) |
| tibia | 20 × 15 | 70 | 2× ⌀10/⌀8/⌀6(梯度) |
| hip_abductor | 22 × 20 | 25 | 中心 6.6×6 cable hole |

## 力学校核(7075-T6,载荷源 leg-torque-profile v0)

足端反作用 7.68 N × 2.0 SF = 15.4 N(static),RMS 3.64 N(fatigue)。

| 件/壁厚 | mass | σ_static | SF_yield | σ_alt(K_t=2.5) | SF_e |
|---|---|---|---|---|---|
| femur w2 | 43.8 g | 1.51 | **334×** | 0.89 | 178× |
| femur w3 | 54.8 g | 1.17 | 428× | 0.70 | 229× |
| femur w4 | 65.1 g | 1.03 | 488× | 0.61 | 261× |
| tibia w2 | 28.9 g | 2.09 | 240× | 1.24 | 128× |
| tibia w3 | 36.6 g | 1.69 | 298× | 1.00 | 159× |
| tibia w4 | 43.4 g | 1.53 | 330× | 0.91 | 176× |

**SF_yield 全部 > 240×,SF_endurance > 128×,严重过剩**(典型机械件 SF=2-3 即可过关)。

## ⚠️ 超目标 / 减重必要性

| 项 | wall_2 | wall_3 | wall_4 | v2 目标 |
|---|---|---|---|---|
| 活动质量(femur+tibia+abductor) | 109 g | 128 g | 144 g | ≤ 70 g |
| 超目标比例 | +55% | +83% | +106% | — |

**根因**:PETG → 7075 密度 2.2×,但 v1 截面尺寸(femur 25×18)直接沿用,没瘦身。

## 三个选项给 PM 决策

| 选项 | 描述 | 预计质量 | SF_yield | 工时 |
|---|---|---|---|---|
| **A 接受现状 wall_2mm** | 现有件 wall_2mm 直接交付 | 109 g | 240×(过剩) | 0(已完成) |
| **B 二轮减重** | 截面缩到 femur 18×14 / tibia 14×11,保留三梯度 | ~70 g (wall_3) | 估 50-80× | +2 天 |
| **C 维持 v2 不达标 + v3 减重** | wall_3mm 上台架,v3 整机阶段再做拓扑优化 | 128 g | 428× | 0 |

**Dave 推荐 B**:SF 过剩明显,二轮减重纯收益,不会破坏疲劳 / 静载安全;
但 v2 单腿原型核心目标是验证 3-DOF + FOC + AS5047P,质量超 80% 不影响这些验证(只影响动态步态加速度上限)。如果 PM 优先 deadline,选 A 也可以,LF-MECH-5 直接打样 wall_2mm 1 套。

## spec yaml 已回填真实值

- `links.femur.mass_g_by_wall` 22/28/35 g → 44/55/65 g
- `links.tibia.mass_g_by_wall` 14/18/24 g → 29/37/43 g
- `links.hip_abductor.mass_g` 18 → 36 g
- 原估值移到 `mass_g_by_wall_estimate_v0` 字段保留作废迹

## 磁铁压入孔(3 处,LF-MECH-3 要求)

| 关节 | 件 | 位置 | 规格 |
|---|---|---|---|
| hip_abduction | hip_abductor_left_v2 | abduction 端 (-Z 端面) | ⌀6 H7 × 深 2.5,同轴度 ≤0.25 |
| hip_pitch | femur_left_v2 | hip 端 (-X 端面) | ⌀6 H7 × 深 2.5,同轴度 ≤0.25 |
| knee | tibia_left_v2 | knee 端 (-X 端面) | ⌀6 H7 × 深 2.5,同轴度 ≤0.25 |

> 同轴度 0.25 mm 由 CNC 加工保证,需要供应商在工艺单里明确"磁铁孔与铰孔同次装夹"。

## 与 leg-geometry.yaml v2.0 的一致性

- L1=80 / L2=70 / L0=25 ✓
- 材料 7075-T6 CNC ✓(DEC-04)
- 三梯度壁厚 2/3/4 mm ✓
- 三关节磁铁压入孔 ⌀6 H7 × 2.5 ✓(替换早期拍脑袋估值,spec 已同步)

## 待办

- [ ] 等 PM 在选项 A/B/C 中决策(本周内)
- [ ] LF-MECH-5 打样下单(选项确定后启动,推荐选 B 后下 wall_2/3 各 1 件)
- [ ] glb 渲染留给后面做(不阻塞)

## 触发的 shared/reports/log.md 行(待 sysadmin delegate)

```
[2026-05-21] LF-MECH-2/3 [mechanical (Dave)]: femur+tibia 7075-T6 三梯度 + hip_abductor 单件出件,共 7 STEP。femur 44/55/65g、tibia 29/37/43g、abductor 36g(SF_yield 240-490×,严重过剩)。三关节磁铁孔 ⌀6 H7×2.5 同轴度 ≤0.25 全部到位。⚠️ 活动质量 wall_3mm 128g,超 v2 70g 目标 83%,根因 PETG→7075 密度 2.2× + 截面没瘦身;SF 过剩可二轮减重(截面 -28%,质量 -40%,+2 天)。三选项给 PM:A 接受 wall_2mm 109g / B 二轮减重 ~70g / C 维持 wall_3mm 128g。spec mass_g_by_wall 已回填真实值。提前 12 天交。
```
