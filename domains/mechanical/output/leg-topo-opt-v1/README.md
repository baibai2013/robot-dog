# Femur 拓扑优化 v1

**Task**: 5f3ee4cc · Owner: mechanical (Dave) · Date: 2026-05-21 · Status: ✅ **可交付测试组**

## 一句话

PETG 大腿件升级到 7075-T6 铝的轻量化探索：3 档壁厚（薄/中/厚）参数化 box-beam + 侧面减重孔，导出 3 个 STEP 供测试组三件套测试。**v1 已用 algorithm 真实 trot 扭矩谱替 v0 fallback 载荷，并加疲劳估算。**

## 交付物

| 档位 | 壁厚 | 减重孔 Ø | 质量 | I 截面 | σ_static | SF_yield | σ_alt(K_t=2.5) | SF_endurance |
|---|---|---|---|---|---|---|---|---|
| **light** (薄)  | 1.5 mm | 12 mm | **38.7 g** | 5963 mm⁴  | 1.85 MPa | 271× | 1.10 MPa | **145×** |
| **medium** (中) | 2.5 mm | 9 mm  | 50.7 g     | 8488 mm⁴  | 1.30 MPa | 386× | 0.77 MPa | **206×** |
| **heavy** (厚)  | 3.5 mm | 6 mm  | 62.1 g     | 10154 mm⁴ | 1.09 MPa | 462× | 0.65 MPa | **246×** |

文件：`femur_light.step` / `femur_medium.step` / `femur_heavy.step` · 详见 `estimates.json`

## 载荷（v1 — 已替换 fallback）

来源：[`domains/simulation/output/leg-torque-profile/results/summary.json`](../../../simulation/output/leg-torque-profile/results/summary.json)（algorithm v0-draft, task `a549be0be6cb`）

- **静载校核**：trot stance peak 接触力 `F_z=7.36 N, F_x=2.2 N` → 合力 7.68 N，× **2.0 安全因子**（algorithm 提示主体俯仰未建模，留 +30~50% 瞬态余量）→ **F_static = 15.4 N**
- **疲劳校核**：trot RMS 接触力 3.64 N（按 RMS τ/peak τ = 0.18/0.38 比例缩放），主频 2.5 Hz / 5 Hz
- **力臂**：取 femur 全长 80 mm 作 cantilever 假设（保守：knee 端施力，hip 端最大弯矩）

```
M_static = 15.4 × 80 = 1229 N·mm
M_alt    = 3.64 × 80 = 291 N·mm
```

## 几何决策（与 v0 相同）

- 截面 25 (W) × 18 (H) mm 矩形 box-beam（比 I-beam 抗扭好，hip 旋转有扭矩载荷）
- 总长 80 mm（来自 `firmware/algo/ik_2dof.L1`）
- 两端各 10 mm 实心段 + Ø6 关节轴孔（M3 螺丝攻丝按测试组要求二次加工）
- 中段 ±Y 侧面对称 3 个圆孔，孔径随壁厚梯度反向变化（薄壁配大孔，最大化减重）

## 关键发现：瓶颈不是强度，是疲劳和制造

v1 真实载荷比 v0 fallback **小 4.2×**，所以静强度安全系数从 ~150× 升到 ~270-460×，**所有三档静载完全过剩**。

把瓶颈分析转向疲劳：
- 7075-T6 fatigue strength σ_e ≈ **159 MPa @ 5×10⁸ cycles**（全反向，无表面处理）
- 加孔边应力集中 K_t = 2.5（圆孔典型，2-3 中位）后，σ_alt = 0.65~1.10 MPa
- **SF_endurance 145-246×**，依然有数量级余量

**所以：**
1. **三档都不会因强度/疲劳失效**（按当前模型）。轻量化空间还很大。
2. **真正的工程瓶颈**：制造（CNC 铣 1.5 mm 薄壁的颤振 / 表面粗糙度对疲劳寿命的影响）、胶接界面、螺纹孔挤压、温循下的尺寸稳定性。
3. **测试组的三件套测试目的也变得更清晰**：不是看哪档"撑不住"，而是看哪档**性价比最高**（质量 vs 加工难度 vs 长期可靠性）。

## 已知不能信什么

1. **不是真 topology optimization**。box-beam + 圆孔的工程化轻量化，不是 organic 拓扑。真要做 organic 拓扑需 nTopology / OptiStruct / Tosca。
2. **没做 FEA**。所有应力来自一阶梁理论。对 stress concentrator（孔边、螺纹孔）和复合载荷（弯+扭+轴向）会有 2-3× 偏差，但 SF 富裕度足以覆盖。
3. **载荷模型局限**（algorithm v0-draft 自述）：
   - 未建主体俯仰/触地冲击瞬态（已用 ×2.0 余量补偿）
   - 未建启动加速、转向、跌落工况
   - 未建舵机摩擦/反向 EMF
   - 假设整机 m_body = 1.5 kg（**机械组用实际 BOM 复核——若超 2 kg 须 algorithm 重算**）
4. **疲劳估算仅 trot 主频**，没做 rainflow / Miner 累积损伤；K_t=2.5 是经验值，未对实际孔径/壁厚比做精确查表。
5. **PETG vs 7075 减重**：原 PETG femur 42g vs medium 7075 50.7g — 单纯减重不划算（ρ_7075/ρ_PETG ≈ 2.2×，box-beam 减重孔不足以抵消）。**真值得换 7075 的理由是疲劳/温循/胶接性能**，正好是测试组三件套测试目的。

## 给测试组的建议（v1 更新）

- **light** (1.5mm 壁) — 加工挑战测试 + 极限疲劳：
  - 1.5mm 壁是 CNC 铣的实际下限，关注表面粗糙度、毛刺、薄壁颤振
  - 跑高循环疲劳（10⁷ cycles 以上），看孔边是否萌生微裂纹
- **medium** (2.5mm 壁) — **推荐基线**：
  - 24h 温循 (-20℃ ↔ 60℃) + 标定胶接强度（M3 螺纹孔 / 舵机座界面）
  - 加工性 vs 减重的最佳折衷
- **heavy** (3.5mm 壁) — 过设计上限对照：
  - 评估"质量代价 vs 可靠性收益"，若 medium 也通过则 heavy 是浪费
  - 用作对照组，看 medium 是否真够用

三件套同步开测，数据回流后机械组重做 v2：
- 等 algorithm v1（PyBullet 校准 + 主体俯仰 + 触地冲击）替 v0 解析模型
- 上 FreeCAD-FEM / Calculix 跑节点应力（特别是孔边和螺纹孔）
- 必要时迭代到 lattice 拓扑（v3 评估，需 nTopology 或 generative design）

## 复现

```bash
cd domains/mechanical
python3 -m venv .venv && .venv/bin/pip install build123d
.venv/bin/python output/leg-topo-opt-v1/build_femur.py
```

## 文件清单

```
leg-topo-opt-v1/
├── README.md            ← 本文（v1）
├── build_femur.py       ← 参数化建模脚本（build123d 0.10）
├── estimates.json       ← 三档质量/静载/疲劳 数据
├── femur_light.step     ← 薄壁版本（加工/疲劳极限测试）
├── femur_medium.step    ← 中壁版本（推荐基线）
└── femur_heavy.step     ← 厚壁版本（过设计对照）
```

## 状态

- [x] 几何参数化（build123d 0.10）
- [x] 3 档 STEP 导出
- [x] 静载估算（基于 algorithm 真实 trot 接触力 + 2× 余量）
- [x] 疲劳估算（RMS + 7075-T6 σ_e + K_t=2.5）
- [x] 整机 BOM 复核 m_body ≤2 kg（[`mass_budget_v0.md`](../../../simulation/output/leg-torque-profile/results/mass_budget_v0.md): 中位 1.34 kg，远低 2 kg 安全线，trot 0.38 N·m 持续有效）
- [ ] FEA 节点应力（v2 计划，等 algorithm PyBullet 触地冲击数据 + Calculix）
- [ ] 真 topology optimization（v3 评估，需 nTopology）

## 引用

- 载荷源：[`domains/simulation/output/leg-torque-profile/`](../../../simulation/output/leg-torque-profile/) — algorithm v0-draft (task `a549be0be6cb`)
- 几何参考：[`firmware/algo/ik_2dof.py`](../../../firmware/algo/ik_2dof.py) (L1=80mm, L2=70mm)
- 原 PETG 件：[`mechanical/parts/femur_left.json`](../../parts/femur_left.json) (42g, 推 PRD `prd/leg-2dof-v1.md`)
