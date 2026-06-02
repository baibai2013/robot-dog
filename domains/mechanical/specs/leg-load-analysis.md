# 左前腿受力分析报告 (v2)

| 字段 | 值 |
|---|---|
| spec_id | leg-load-analysis |
| spec_version | v1.0 |
| spec_date | 2026-05-26 |
| owner | mechanical (Dave) |
| applies_to | leg_left_front (v2.1 几何 + joint_module_v4) |
| status | frozen |
| 计算脚本 | `domains/mechanical/output/LF-MECH-load-analysis/leg_load_analysis.py` |
| 机器结果 | `domains/mechanical/output/LF-MECH-load-analysis/leg_load_analysis.json` |

---

## 1. 工况 (Load Case)

最坏工况 = **单腿支撑 + 落地冲击 + 极限侧倾姿态**(三足腾空瞬间,正在落地的腿独自承担整机动量)。

| 参数 | 值 | 来源/依据 |
|---|---|---|
| 整机质量 m | 12.0 kg | 对标 Unitree A1 (12 kg) / Mini Cheetah (9 kg);PRD 待 PM 锁 |
| 重力加速度 g | 9.81 m/s² | — |
| 动态系数 k_imp | 3.0 | 四足落地冲击峰值/静态比典型 2.5–3.5,取上中位 |
| 支撑腿数 n | 1 | 三足腾空瞬间最坏 |
| 横向反力占比 | 0.30 | 快速侧向迈步时摩擦反力上限(μ ≈ 0.6 × 静动比) |
| 站姿 hip_pitch | 0° | femur 沿 +Y(竖直) |
| 站姿 knee | 45° | 典型站姿(避开 0° 雅可比奇异 + 88° 干涉硬限) |
| 站姿 hip_abduction | 20° | clamp 极限(最坏侧倾) |

---

## 2. 足端反作用力

| 量 | 数值 | 备注 |
|---|---|---|
| 静态法向 F_static | **117.7 N** | m × g,单腿 |
| 动态峰值法向 F_peak | **353.2 N** | × k_imp = 3.0 |
| 动态横向 F_lat | 105.9 N | 0.3 × F_peak |
| 足端 X 偏移 | -49.5 mm | knee=45° 引入的水平杠杆 |
| 足端 Y 深度 | 129.5 mm | 站立高度 |
| abduction 引入足端 Z 偏移 | ±44.3 mm | sin(20°) × 130 |

矢状面足端坐标基于 spec `angle_sign_convention`(motor 角增加 → femur 末端向 -X)。

---

## 3. 关节扭矩需求 (Joint Torque Demand)

雅可比转置 / 杠杆法估算,所有数字以电机轴(stator-rotor 端)为参考:

| 关节 | 峰值扭矩 τ_peak | 连续等效 τ_cont (= τ_peak / k_imp) | 杠杆推导 |
|---|---|---|---|
| **knee** | **17.5 N·m** | 5.8 N·m | F_peak × |L₂·sin(hip+knee)| = 353 × 49.5 mm |
| **hip_pitch** | **17.5 N·m** | 5.8 N·m | F_peak × |fx_foot| = 353 × 49.5 mm(此姿态 knee 与 hip 杠杆等长) |
| **hip_abduction** | **13.7 N·m** | 4.6 N·m | F_lat × y_foot = 106 × 130 mm |

> ### 🔴 给 hardware (`hardware`) / 算法 (`喵喵球`) 的硬约束
> **`joint_module_v4` 必须满足:**
> - 峰值扭矩 ≥ 18 N·m(留 3% 余量)
> - 连续扭矩 ≥ 6 N·m
> - 直驱 BLDC 通常给 2–3 N·m,**强烈建议加 6:1~9:1 谐波/行星减速**(已在 `joint_module_v4` 外壳 Φ45 envelope 内预留 harmonic 空间)
> - 当前 `qdd_module_v3` placeholder 只是几何占位,选型需 hardware (LF-HW-3) 给定具体型号

---

## 4. 连杆应力 (7075-T6 CNC, σ_y = 503 MPa)

材料数据:7075-T6 σ_y = 503 MPa,σ_u = 572 MPa,E = 71.7 GPa(DEC-04)。

### 4.1 femur (wall_3mm,矩形空心 25×18)

| 量 | 值 |
|---|---|
| 截面惯量 I | 9 414 mm⁴ |
| 截面模量 Z | 1 046 mm³ |
| 根部弯矩 M | 17 481 N·mm |
| 最大弯曲应力 σ_max | **16.7 MPa** |
| 屈服安全系数 SF_yield | **30.1** ✅ |
| 欧拉屈曲临界 P_cr | 1 041 kN |
| 屈曲安全系数 SF_buckling | 2947 ✅ |

### 4.2 tibia (wall_3mm,矩形空心 20×15)

| 量 | 值 |
|---|---|
| 截面惯量 I | 4 775 mm⁴ |
| 截面模量 Z | 636.6 mm³ |
| 根部弯矩 M | 17 481 N·mm |
| 最大弯曲应力 σ_max | **27.5 MPa** |
| 屈服安全系数 SF_yield | **18.3** ✅ |

### 4.3 hip_abductor / hip_bracket

abductor (L0=25 mm):弯矩 ≤ τ_hip_abd × 1 = 13.7 N·m;7075 截面模量与 femur 同量级,SF ≫ 20,**非临界**。
hip_bracket:固定到底盘的 anchor,主要传递反扭矩到底盘螺栓阵列,具体值由整机 spec 决定,**本报告暂跳过**。

> ### 🟡 减重机会
> SF_yield 18~30 严重过剩(工程目标通常 SF ≥ 2.5)。spec 中已记录的二轮减重建议:
> - femur 截面 25×18 → 18×14:I 降到 ~3 200 mm⁴,σ_max 升到 ~50 MPa,SF 仍 ≥ 10
> - tibia 截面 20×15 → 14×11:I 降到 ~1 900 mm⁴,σ_max 升到 ~70 MPa,SF 仍 ≥ 7
> - 预计单腿 -40% 质量(146 g → 88 g),整机 -232 g
>
> **决策权在 PM**(已在 `leg-geometry.yaml:113-118` 提示);本报告只提供力学许可。

---

## 5. 关节接口承载

### 5.1 rotor 4× M3 法兰 (BCD 28,传 knee 反扭矩到 tibia)

- 每颗 M3 切向力:F = τ_knee / (R · n) = 17 481 / (14 × 4) = **312 N**
- M3 12.9 级单剪强度 ≈ 3500 N
- **SF_shear = 11.2** ✅

### 5.2 stator 4× M3 径向攻丝 (BCD 45,传 hip_pitch 反扭矩到 hip_bracket)

- 每颗 M3 切向力:194 N
- **SF_shear = 18.0** ✅

### 5.3 rotor 轴尾 ⌀6 销孔挤压(足端力路径终点)

- 投影承压面:6 × 6 mm = 36 mm²
- 挤压应力 σ_b = 353.2 / 36 = **9.8 MPa**
- 7075 销孔许用 ≈ 350 MPa,**SF_bearing = 35.7** ✅

> AS5047P 磁铁压入孔(⌀6 H7 × 2.5 mm)只承编码器磁铁,不承力路径,**单独检查同轴度即可,不在本报告范围**。

---

## 6. 综合结论

| 部位 | 临界量 | 数值 | 结论 |
|---|---|---|---|
| 关节扭矩 | τ_peak | 17.5 N·m | 🔴 **决定电机选型,需带减速器** |
| femur | SF_yield | 30.1 | ✅ 严重过剩,有减重空间 |
| tibia | SF_yield | 18.3 | ✅ 过剩,有减重空间 |
| 关节 M3 螺栓 | SF_shear | 11~18 | ✅ 充足 |
| 轴承孔 | SF_bearing | 35.7 | ✅ 充足 |
| femur 屈曲 | SF_buckling | 2947 | ✅ 不可能 |

**整体结论:v2 单腿原型机械结构在 12 kg 整机 + 落地系数 3.0 工况下力学完全合格。瓶颈不是结构强度,而是关节模块扭矩输出能力。**

---

## 7. 跨域接口影响

| 接收方 | 承诺/要求 |
|---|---|
| **hardware** (`hardware`) | joint_module_v4 必须能输出 **峰值 18 N·m / 连续 6 N·m**;直驱不够,需 ≥6:1 减速。LF-HW-3 选型需以此为准。 |
| **electronics** (`小布丁` / hardware) | 12-in-1 driver 单路峰值电流要支持电机峰值扭矩工况;若 BLDC + 6:1 谐波 Kt≈0.05 N·m/A → I_peak ≈ 60 A 单路,FFC 需相应升级。需 hardware 复核。 |
| **algorithm** (`喵喵球`) | 步态规划落地速度若超 1 m/s,k_imp 可能突破 3.0;需在 simulation 域(LF-ALGO-2)反向核算冲击系数,如超本报告假设需上调到 4.0 重算。 |
| **firmware** (`小布丁`) | leg_foc.c 扭矩限位寄存器值 = 17.5 N·m / 减速比 / Kt;具体值待 hardware 出电机型号后,Dave 配合给最终 lookup table。 |
| **PM** (`小米`) | 整机 12 kg 是当前估值;若 PM 想做 18 kg 大型版,本报告所有扭矩需 ×1.5 → 26 N·m,关节模块需重新选型。 |
| **cost** (`兔子精`) | 本报告确认 7075-T6 截面有 -40% 减重空间,可作为 v2.1 BOM 优化依据;减速器(harmonic 6:1 估 ¥150–250 / 颗 × 12 颗)是新引入成本项。 |

---

## 8. 引用 / 依据

- `domains/mechanical/specs/leg-geometry.yaml` v2.1 — 几何 / 材料 / clamp
- `domains/mechanical/parts/joint_module_v4.step` — 关节模块外壳/接口
- `domains/mechanical/output/LF-MECH-v3/leg_assembly_v3.step` — 整腿装配
- `prd/leg-cf-shank-decision.md` — DEC-04 7075-T6 选材
- 7075-T6 材料数据:MMPDS-2024 / ASM Handbook Vol.2 (公开值)

## 9. 已知近似与未覆盖项

- ✅ 落地冲击用准静态 k_imp 包络,**未做时域瞬态有限元**(v2 单腿原型阶段过度);若 v3 整机阶段需要,可上 Calculix / FreeCAD-FEM 联合 PyBullet 做 co-sim。
- ✅ 摩擦/惯性扭矩(电机内 + 减速器内)未算入,这部分 hardware 选型时按 1.5× 余量覆盖。
- ⚠️ 未覆盖**侧摔工况**(整机侧倒,单腿外侧着地):若 PM 把"防摔"列入需求,需新增 abduction 方向横向冲击工况,可能改写 abductor 截面。
- ⚠️ 未覆盖**疲劳寿命**:单纯静强度通过不等于耐疲劳;台架打 100k cycle 后实测才能给寿命承诺。

## 10. 变更记录

| 日期 | 版本 | 作者 | 变更 |
|---|---|---|---|
| 2026-05-26 | v1.0 | Dave (mechanical) | 首版,基于 leg-geometry v2.1 + joint_module_v4。计算脚本 `LF-MECH-load-analysis/leg_load_analysis.py`。 |
