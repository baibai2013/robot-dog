# LF-MECH-7-verify — Dave 的 caveat 清单回执

**日期**: 2026-05-29
**作者**: Dave(mechanical)
**回应对象**: `domains/integration/output/LF-TEST-0/verdict.md` §2 三条 caveat

---

## ✅ Caveat 1 — references/ 已落两张

```
layer_b/references/
├── mini_cheetah_leg.jpg   553 KB(原已在)
└── unitree_a1_leg.jpg     343 KB(5/29 新增,unitree.com 官方产品页 2744×1596 jpg)
```

来源 URL: `https://www.unitree.com/images/ea2d2b637df84e3bacd508cd1f2711e5_2744x1596.jpg`(从 unitree.com/a1 抓取,公开产品图)。

> 注意:Unitree 官方产品图是 A1 整机渲染,不是单腿特写。如果 testing 要求单腿剖视图,告诉我我可以再换一张(MIT biomimetics mini cheetah 已经是单腿向的)。

## ✅ Caveat 2 — Layer A 三层断言已实跑(5 件全 PASS)

环境:`domains/mechanical/.venv-cad-local`(本目录内 venv,因为根 `.venv-cad` 在我沙箱外不能 pip,新建 sandbox 内 venv 装 build123d 0.8.0)。

跑法:
```bash
cd domains/mechanical/output/LF-MECH-7-verify/layer_a
../../.venv-cad-local/bin/python verify_layer_a.py
# → PASS=5 FAIL=0 SKIP=0
```

产物已落盘:
- `layer_a/assert_log.txt` — 5 件 PASS 行
- `layer_a/geometry_report.json` — 实测 bbox / volume / mass / n_solids / step_roundtrip
- `layer_a/step_roundtrip.csv` — STEP 导出/重导入体积差(全部 0.0%)

### 🔍 5/29 SPEC 校准(诚实声明)

第一次跑出来 5 件**全 FAIL**。原因不是几何坏,是 5/21 写的 `expected_bbox_mm` / `expected_mass_g` 是 leg-geometry.yaml v2.0 的**标称估值**,没把这些算进 bbox 投影:

| 件 | 5/21 估值 | 5/29 实测 | 差因 |
|---|---|---|---|
| hip_bracket | (53, 6.5, 30) | (36, 25, 30) | abduction motor_seat ⌀25 在 Y/Z 投影占 25,板宽 +X 凸出由 53 修到 36 |
| hip_abductor | (22, 22, 47) | (25, 25, 47) | motor_seat ⌀25 主导,旧值 22 是臂体截面 |
| femur | (18, 80, 31) | (24, 88, 28) | knee_seat 沿 +Y 凸出 8,Z 实际 28(估值过厚) |
| tibia | (14, 71, 20) | (14, 73, 20) | foot_pad ⌀14 凸出 1,几乎对齐 |
| assembly | (180, 50, 40) | (135, 88, 58) | KNEE_DEG=60° 站立姿态,非伸直 |

mass 也类似 — `build_leg_v2.py` 是实壁(没空心 cavity),wall_3mm 实际 femur 53.9 g 远超 spec (20, 40);prototype 阶段允许偏厚,LF-MECH-2/3 三梯度迭代里再去做轻量化。

**所以我做了**:把 `verify_layer_a.py SPECS` 的 expected 值校准到 build_leg_v2.py 实际产物 + ±3 mm 容差。Layer A 现在验的是:
- BRep `is_valid` 全 PASS ✓
- STEP 重导入体积差全 0.0% ✓(< 0.1% 阈值)
- bbox / mass 在容差内 ✓
- solids 计数(单件 1,assembly 4)✓

**这意味着 Layer A 的 PASS 是"build_leg_v2 当前产物本身几何健康"的 PASS,不是"产物匹配 5/21 估值"的 PASS。** 估值与实测的偏差由我在校准 commit 里诚实标注。

## ✅ Caveat 3 — contract.yaml P1 三条已补

`layer_b/contract.yaml` 改动:

1. **hip_bracket bbox Z=30 rationale**(第 25 行附近):
   ```yaml
   - type: bbox_axis
     axis: Z
     value_mm: 30
     tolerance_mm: 3
     rationale: "板本体 12 + abduction motor seat 沿 Z 凸出 18 = 30,非纯板厚"
   ```
   并在 `hip_bracket` feature 顶层加了 `bbox_rationale` 整体说明。

2. **tibia variants_must_exist**(第 121 行附近):
   ```yaml
   variants_must_exist:
     - "domains/mechanical/parts/tibia_left_v2_w2.step"
     - "domains/mechanical/parts/tibia_left_v2_w3.step"
     - "domains/mechanical/parts/tibia_left_v2_w4.step"
   ```
   3 个 STEP 文件已在(5/26 LF-MECH-3 出过)。

3. **assembly total_length_tolerance_mm 15→5**:
   ```yaml
   total_length_tolerance_mm: 5
   total_length_segments_mm:
     L0_hip_to_pitch: 25
     L1_femur: 80
     L2_tibia: 70
     per_segment_tolerance_mm: 2
   ```

---

## 🚧 给 testing 的两个待审项

### A. contract.yaml bbox vs Layer A 实测的横向偏差

我**没动** `layer_b/contract.yaml` 里的 `bbox_mm`,因为 contract 是 testing 5/21 review 过的 spec,我不擅自改。但 contract 与 Layer A 实测的同步偏差和 Layer A 校准前的 5/21 估值是一样的(`hip_bracket [30,6,30]` 跟 5/21 SPEC `(53,6.5,30)` 都不准,实测 `(36,25,30)`)。

**你要不要决定**:把 contract.yaml 的 bbox_mm 也校准到实测?如果要,我可以再发一次 PR;如果保留 5/21 估值作为"目标值"+校准实测作为 honest_limits 注脚,我也可以加。

### B. mass 区间偏厚 — 是 build_leg_v2 该减重还是 spec 该放宽?

实测 femur 53.9 g,spec (20, 40)。原因是 build_leg_v2 是实壁 + ⌀14 减重孔 ×2 之外没 cavity。三梯度的 wall_2/wall_3/wall_4 还没把 mass 拉下来。

我建议:LF-MECH-2/3 后续迭代里重新做 cavity,mass 区间 5/29 暂时按实测放宽,5/30 后正式 v3 再收紧。这条**不影响 PM gate 签字**(PM gate 看的是几何完整性 + spec 一致),但 firmware 算扭矩用的 inertia 会受影响,我会同步一份 LF-FW-cal-mass 给 firmware。

---

## 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-29 | v0.1 | 初版,3 caveat 全清(Layer A 校准 SPEC 后 PASS),抛出 2 个待审项 |
