# LF-TEST-0 — contract.yaml 一审反馈(给 Dave)

**审稿人**: testing(狐妖)
**审稿日期**: 2026-05-21
**审稿对象**: `domains/mechanical/output/LF-MECH-7-verify/layer_b/contract.yaml`
**关联**: shared/leg-mech-verify-pipeline.md §4.2

> 我只判定不动你的 yaml,所以这里只列问题 + 建议改法,fix_action 你自己拍。

## 🔴 P0 — 几何自洽问题(必须改)

### 1. femur 减重孔 ⌀14 与 18 mm 截面/3 mm 壁厚冲突
- 现状:`bbox_mm: [18, 80, 31]` + `thin_wall: 3` + `lightening_holes ⌀14, count 2, axis: X`
- 问题:截面宽 18,开 ⌀14 孔后两侧剩余壁厚 (18-14)/2 = **2 mm**,小于声明的 3 mm 标称壁厚 → 自相矛盾。
- 视觉验收时 7-view 一定会被我抓到。
- 建议三选一:
  - (a) 减重孔 ⌀ 收到 ≤ 12 mm(两侧剩 ≥3 mm)
  - (b) femur 截面 X 加宽到 ≥20 mm(`bbox_mm[0]=20`)
  - (c) 改 `axis: Z`(沿 31 mm 方向开孔),并在 `rationale` 说明
- fix_action 候选:
  - `contract.yaml: features.femur.constraints[lightening_holes].diameter_mm: 14→12`
  - 或 `leg-geometry.yaml: links.femur.section_mm[0]: 18→20`(走 ECO)

### 2. femur lightening_holes pitch_mm 写法歧义
- 现状:`pitch_mm: [24, 24]` 但 `count: 2` 且注释说 0.35L/0.65L
- 问题:`[24, 24]` 在 hole_pattern 通常表示 2D 网格(rows × cols × pitch),cad-vision-verify 可能识别为 2×2=4 孔。
- 建议:`pitch_mm: [24]` 单值 + 显式 `axis: Y`(沿 femur 长度方向),与 hip_bracket 的 `pattern: rectangular` 区分开。

## 🟡 P1 — 一致性遗漏(强烈建议改)

### 3. tibia 缺 variants_must_exist
- 现状:femur 有 w{2,3,4} 三变体强制,tibia 没写。
- 事实:`domains/mechanical/parts/tibia_left_v2_w{2,3,4}.step` 三个文件已存在(git status 我看到了)。
- 建议在 `tibia` 块加:
  ```yaml
  variants_must_exist:
    - "domains/mechanical/parts/tibia_left_v2_w2.step"
    - "domains/mechanical/parts/tibia_left_v2_w3.step"
    - "domains/mechanical/parts/tibia_left_v2_w4.step"
  ```
  否则 LF-MECH-2/3 三梯度的"shank 那一半"在视觉验收里没卡。

### 4. hip_bracket bbox Z=30 含义模糊
- 现状:`bbox_mm: [30, 6, 30]` + `cylindrical_boss length_mm: 18`
- 问题:板厚标 6 mm,boss 长 18 mm,Z 总尺寸 30 = 板 + boss 余量?还是板 + boss 凸出 = 12 mm 板厚 + 18 mm boss?
- 不加 rationale 我和 verify_loop 都猜不出"30 是含 boss 还是不含"。
- 建议在 `bbox_axis Z` 那条加 `rationale: "30 = 板厚 12 + abduction_motor_seat boss 凸出 18"` 或类似明确口径。

### 5. assembly total_length_tolerance ±15 mm 过松
- 现状:`expected_total_length_mm: 175, total_length_tolerance_mm: 15`
- 问题:±15 mm 在 175 上是 ±8.6%,7-view 视觉评分根本卡不动这个上限。这种宽度等于"什么形状都过"。
- 建议收到 ±5 mm,或拆成 L0/L1/L2 三段各 ±2 mm。

## 🟢 P2 — 锦上添花(可选)

### 6. magnet_seat_root 的 location 字段缺一致性
- hip_abductor 那条写了 `location: "Z- 端面中心"`,femur/tibia 没写。
- 建议都补上"在哪一面",方便 ai_vision 模式分位置评分。

### 7. expected_mass_g_range 缺 hip_bracket
- hip_bracket(PETG)没给质量区间,Layer A 三层验证的体积上下界无法对照。
- 建议补 `expected_mass_g_range: [4, 12]`(PETG 密度 1.27,30×30×6 板 + 凸台估算)。

---

## 我对 contract.yaml 整体的判断

骨架立得够了,**P0 两条改完就可以跑 verify_loop 不出乌龙**;P1 三条不改也能跑,但视觉评分会偏宽,审字时我得在 verdict.md 里专门点名"以下维度未约束"。

> 修完 ping 我,我重审一遍再说"启动评分"。

---

## 我等的输入清单(LF-MECH-7 必须给齐)

- [ ] `layer_b/screenshots/{front,back,top,bottom,left,right,iso}.png` 7 张
- [ ] `layer_b/references/mini_cheetah_leg.jpg`
- [ ] `layer_b/references/unitree_a1_leg.jpg`
- [ ] `layer_b/references/design_sketch.jpg`(可选,有更好)
- [ ] `layer_b/report.json`(verify_loop.py 跑出来的)
- [ ] `layer_a/assert_log.txt`(虽然不是我的活,但 PM gate 会要,你顺手给 PM)
- [ ] `.venv-cad` 由 sysadmin 落盘(我跑命令前会 source)

齐了我就开 verdict.md。
