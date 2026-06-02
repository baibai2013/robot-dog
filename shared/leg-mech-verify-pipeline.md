# 单腿 v2 机械产物验收流水线 — leg-LF v2

**版本**: v0.1
**Owner**: mechanical (Dave) 起草,验收执行需 testing(狐妖)+ PM(芳芳)联合签字
**起草日期**: 2026-05-21
**状态**: 🟡 spec — 等 PM 把 LF-MECH-7 / LF-TEST-0 加入计划后转 in_progress
**关联**: `shared/plan-leg-lf-v2.md` LF-MECH-2/3/4/6;`domains/mechanical/specs/leg-geometry.yaml` v2.0;两个 skill — `~/.agents/skills/build123d-cad`、`~/.agents/skills/cad-vision-verify`

---

## 0. 为什么写这份(背景)

用户(2026-05-21)看到 PM 进度卡里那张"v2 腿"预览图(两根长方体 + 一个圆柱),质问:

> "这设计的腿吗?能不能认真点。重新的结构是谁来验收的?"
> "别忘记之前的 build123d cad skill 和视觉验收过程,这两个 skill 能否用上?"

复盘:
- 截止本文起草,LF-MECH-2/3/4 的 build123d 代码 + STEP 文件**已经跑出来**(`domains/mechanical/parts/*_v2.step` + `domains/mechanical/output/LF-MECH-asm-preview/build_leg_v2.py`),不再是占位 box。
- 但**没有任何"非 Dave"角色检查过这些 STEP**,只有 Dave 自己生成、自己看了一眼。
- PM 进度卡上发出去的那张图,看起来很像 build123d-cad skill 的"方案 B OCP 快速原型 / Bounding Box Proxy"(用 Box+Cylinder 占位看比例),被当成"最终 v2 设计图"贴了出来,被用户抓包。
- LF-TEST-1/2/3 是 **实物台架** 测试,不是 **CAD 模型** 验收 — 中间这一段(STEP 文件 → 打样下单)**没有 gate**。

**本文要补的就是这个空白**:在打样下单(LF-MECH-5,6/02)之前,机械产物必须经过的 3 层验收。

---

## 1. 三个 skill 各管什么(能力对照)

| skill | 何时用 | 主要产物 | 强项 | 弱项 |
|---|---|---|---|---|
| `build123d-cad` | 写 CAD 代码、出 STEP、自检 | build123d Python 代码 + STEP/STL | 三层验证(BRep / 体积 / STEP 重导入)、3 变体 + OCP 并排、根实体+逐特征建模、设计意图选择器 | 不做"和参考图比对"——它只看自己的代码对不对 |
| `cad-vision-verify` | 出图后视觉验收 | `verify_temp/<session>/` 报告 + 截图 | 7-view 自动截图、AI Vision 与参考图比对、根因诊断 (A 数据源 / B contract / C 代码)、自动降级 (ai_vision → opencv → manual → skip) | 需要 OCP CAD Viewer 跑或 STEP 渲染后端,沙箱里 headless 时只能走 manual / skip |
| `peter-corke-perspective` (附挂) | 仿真层验证(URDF / FK / IK) | 心智模型解读 | DH / 工作空间 / Learn-by-doing | 不直接做 CAD 几何验证 |

**结论**:这两个 skill 已经**完整覆盖** Dave 自检 + 视觉对齐两段,只差把它们**串到 LF-MECH 任务里、并指定外部 reviewer**。

---

## 2. 三层验收流水线

```
┌─────────────────────────────────────────────────────────────────┐
│ Layer A — Dave 自检 (build123d-cad 三层验证)                      │
│   产物: BRep / 体积 / STEP 重导入 三项断言                        │
│   失败回路: 改 build123d 代码 → 重出 STEP                         │
├─────────────────────────────────────────────────────────────────┤
│ Layer B — Dave + testing 视觉验收 (cad-vision-verify)             │
│   产物: 7-view 渲染图 + 参考图比对评分 + 根因诊断                  │
│   失败回路: 根因 A 改 leg-geometry.yaml / 根因 B 改 contract /     │
│             根因 C 改 build123d 代码                              │
├─────────────────────────────────────────────────────────────────┤
│ Layer C — PM gate (打样下单前最终签字)                            │
│   产物: gate 决定 (PASS / WARN / FAIL)                           │
│   失败: 不允许 LF-MECH-5 联系打样厂                               │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. Layer A — build123d-cad 三层验证(Dave 自检)

### 3.1 适用对象

每一个产物 STEP(`domains/mechanical/parts/*_v2.step`),共 4 件 + 3 梯度变体 + 装配体:
- `hip_bracket_left_v2.step` (PETG 仍打样)
- `hip_abductor_left_v2.step` (7075-T6)
- `femur_left_v2_w{2,3,4}.step` (壁厚 3 梯度)
- `tibia_left_v2_w{2,3,4}.step` (壁厚 3 梯度)
- `leg_v2_assembly.step` (装配)

### 3.2 三层断言(强制)

直接套用 `build123d-cad/SKILL.md §验证方法` 的"三层验证标准模式":

```python
# Layer 1 + 2: BRep 有效性 + 尺寸/体积断言
assert part.is_valid, f"{name}: BRep invalid"
bb = part.bounding_box()
vol = part.volume

# 尺寸 ±2 mm 容差(对照 leg-geometry.yaml 的 length_mm 字段)
assert abs(bb.size.X - expected_x) < 2.0, f"X 偏差 {bb.size.X:.2f} vs 期望 {expected_x}"
assert abs(bb.size.Y - expected_y) < 2.0
assert abs(bb.size.Z - expected_z) < 2.0
assert volume_lower < vol < volume_upper, f"体积超范围 {vol:.0f} mm³"
assert len(part.solids()) == 1, f"应只有 1 个 solid,实际 {len(part.solids())}"

# Layer 3: STEP 导出后重导入,体积差 < 0.1%
export_step(part, step_path)
ri = import_step(step_path)
diff = abs(ri.volume - vol) / vol
assert diff < 0.001, f"STEP 精度损失 {diff:.3%}"
```

### 3.3 通过门槛

| 断言 | 通过条件 | 失败处置 |
|---|---|---|
| `is_valid` | True(注意是属性不是方法) | 改代码,大概率是 boolean fuse 浮点误差 → 用 `max(part.solids(), key=...)` 过滤 |
| 尺寸偏差 | 三轴 ≤ 2 mm | 改 build123d 代码尺寸常量,与 leg-geometry.yaml 对齐 |
| 体积合理 | `volume_lower < vol < volume_upper`(从 yaml 估值 ±30%) | 改建模逻辑(空腔/壁厚/减重孔) |
| solids == 1 | 必须 1 个 | 用 `BuildPart() + add(main)` 重新包装 |
| STEP 精度 | < 0.1% | 大型非凸面不要一次 extrude,根实体+逐特征 Algebra Mode |

### 3.4 产出

`domains/mechanical/output/LF-MECH-7-verify/layer_a/`:
- `assert_log.txt` — 三层断言执行日志(每件一段)
- `geometry_report.json` — 实测尺寸/体积/质量,直接覆盖 `leg-geometry.yaml.links.*.mass_g_by_wall`
- `step_roundtrip.csv` — 每件 STEP 导出/重导入体积 diff

### 3.5 谁跑 / 何时跑

- 谁跑:**Dave**(我自己)。不需要外人。
- 何时跑:每次 `build_leg_v2.py` 重出 STEP 之后,在交给 testing 之前。
- 自动化:在 `build_leg_v2.py` 的 `main()` 末尾加入 `verify_layer_a()` 调用,失败抛 SystemExit;打样下单前最后一次构建必须跑通。

---

## 4. Layer B — cad-vision-verify 视觉验收(Dave 出图 + testing 评分)

### 4.1 模式选择

cad-vision-verify 的三种主模式,本场景走 **Mode 2 Classic**(自定义零件 + contract.yaml + 参考图):

| Mode | 是否适用 | 原因 |
|---|---|---|
| Mode 1 standard-part | ❌ | 单腿不是螺丝/轴承等通用件,不在 servos.yaml / bearings.yaml 覆盖内 |
| **Mode 2 Classic(参考图比对)** | ✅ **采用** | 自定义零件 + 有参考图(对标 Mini Cheetah 单腿渲染) + 有 spec(leg-geometry.yaml) |
| Mode 3 CLI standard-part | ❌ | 同 Mode 1 |

### 4.2 contract.yaml 起草(Layer 0)

需要为 v2 腿生成一份 `contract.yaml`,从 `leg-geometry.yaml` 派生。这是 **Dave 的活**(LF-MECH-7),套用 build123d-cad `references/verify/layer0-contract.md` 的格式:

```yaml
# domains/mechanical/output/LF-MECH-7-verify/layer_b/contract.yaml
features:
  hip_abductor:
    bbox_mm: [18, 14, 25]      # 来自 leg-geometry.yaml.links.hip_abductor
    bbox_tolerance_mm: 2
    constraints:
      - axis: Z
        type: length
        value_mm: 25
        tolerance_mm: 2
      - feature: magnet_seat_root
        type: hole_diameter
        value_mm: 6
        tolerance_mm: 0.1
      - feature: pitch_motor_seat
        type: cylindrical_boss
        radius_mm: 13
        length_mm: 18
  femur:
    bbox_mm: [18, 80, 24]
    bbox_tolerance_mm: 2
    # ... 含 knee 关节孔 / 磁铁孔 / 减重孔约束
  tibia:
    bbox_mm: [14, 70, 20]
    # ... 含 knee 端磁铁孔 / 足端半球
  hip_bracket:
    bbox_mm: [30, 30, 6]
    # ... 含 4× M3.5 孔 / abduction 电机座
```

每特征至少 3 条约束,覆盖 X/Y/Z 三轴(layer0-contract.md 强制)。

### 4.3 参考图采集

7-view 截图来源:
- 模型截图:对装配体跑 `cad-vision-verify/scripts/screenshot.py --output-dir ...`(7 个标准视角:front / back / top / bottom / left / right / iso)
- 参考图:Dave 在 `_inbox/` 里采集 3 张对标图(优先级):
  1. **必采**:Mini Cheetah 单腿照片(开源 https://github.com/mit-biomimetics)
  2. **必采**:Unitree A1 单腿渲染(产品页公开图)
  3. 可选:工业设计师手绘"3-DOF 腿应该长什么样"草图

### 4.4 比对模式与评分

cad-vision-verify 自动降级:`ai_vision → opencv → manual → skip`。

| 模式 | 触发条件 | 评分维度 |
|---|---|---|
| ai_vision (Claude Vision) | Anthropic SDK 可用 | per-feature shape / position / size 评分,每特征 0-100 |
| opencv | 装了 cv2 | area_ratio 25% + hu_moment 35% + centroid 20% + feature_count 20% |
| manual (PIL) | 装了 PIL 但没 cv2 | 生成 compare_{VIEW}.png 并排图,人工目检 |
| skip | 全没 | 直接 SKIP,**不算通过** |

**通过门槛**(对照 cad-vision-verify SKILL.md §Workflow Step 5):

| 评分均值 | 判定 | 处置 |
|---|---|---|
| ≥ 80 | PASS | 进 Layer C PM gate |
| 60-79 | WARN | testing 列出 issues(最多 3 条),mechanical 决定改不改 |
| < 60 | FAIL | 进 Step 6 根因诊断,**禁止下一步** |

### 4.5 根因诊断回路

cad-vision-verify Step 6 输出最多 3 条 issue,带 fix_size (S/M/L) 和 fix_action:

| 根因 | 含义 | 谁修 | 修哪 |
|---|---|---|---|
| **A 数据源错** | leg-geometry.yaml 估值不准 | mechanical | 改 yaml + 走 ECO |
| **B contract 错** | contract.yaml 本身约束写得太松/太严 | mechanical | 改 contract.yaml |
| **C 代码错** | build123d 代码与 yaml/contract 不一致 | mechanical | 改 `build_leg_v2.py` |

修复循环上限:Layer 1 自动修 ≤3 轮 / Layer 2 视觉修 ≤2 轮 / 跨层 ≤2 轮 / 总计 ≤5 轮。超过 5 轮 → 出诊断报告,**停下来开跨域 sync**,不允许硬冲。

### 4.6 谁跑 / 何时跑

- **Dave 跑**:contract.yaml 起草 + 7-view 截图生成 + cad-vision-verify 命令执行。
- **testing 评分(必须外部参与)**:狐妖在飞书把 7-view 截图 + 参考图 + cad-vision-verify report 一并审一遍,出"PASS / WARN / FAIL"判定。**testing 不直接动 yaml/code,只判定**。
- 何时跑:Layer A 通过之后,Layer C 之前。打样下单前的关键 gate。
- 自动化:`scripts/verify_loop.py --contract contract.yaml --ref-dir refs/ --output-dir output/LF-MECH-7-verify/layer_b/`

### 4.7 产出

`domains/mechanical/output/LF-MECH-7-verify/layer_b/`:
- `contract.yaml` — Layer 0 合同
- `screenshots/{front,back,top,bottom,left,right,iso}.png` — 7-view
- `references/{mini_cheetah,a1,sketch}.jpg` — 参考图
- `report.json` — cad-vision-verify 输出(评分 + per-view + issues)
- `compare_*.png` — manual 模式时的并排图
- `verdict.md` — testing 签字(PASS/WARN/FAIL + 一句话理由)

---

## 5. Layer C — PM gate(打样下单前最终签字)

### 5.1 触发条件

只有 Layer A + Layer B 都通过(或 WARN 但用户接受),才允许进入此 layer。

### 5.2 检查项

PM 不重新跑 CAD,只走流程检查:

- [ ] Layer A 三层断言全过(看 `assert_log.txt` 末尾 PASS)
- [ ] Layer B 评分 ≥ 80 或 WARN 经 mechanical/testing/PM 三方在飞书签字
- [ ] `geometry_report.json` 实测质量已回填到 leg-geometry.yaml 的 `mass_g`(覆盖估值)
- [ ] LF-MECH-6 标定 SOP 中提到的 ⌀4 / ⌀3 H7 标定孔已落到 CAD(对照 contract.yaml)
- [ ] 7-view 截图与 §4.3 参考图明显是同一类物体(没有再出"占位长方块" Bounding Box Proxy 的事故)

### 5.3 失败处置

PM gate FAIL → 写 `shared/fail-LF-MECH-7-<short>.md` RCA + 反向打回 mechanical。**严禁绕过此 gate 联系打样厂(LF-MECH-5)**。

### 5.4 谁签字

- mechanical(Dave):产物负责人
- testing(狐妖):Layer B 评分 + 外部视觉判定
- PM(芳芳):流程闭合 + 决定 LF-MECH-5 是否启动

三方在飞书签字(emoji ✅)即视为 gate 通过。

---

## 6. 任务计划补丁(给 PM 的修改建议)

`shared/plan-leg-lf-v2.md` 现状:LF-MECH-1~6 + LF-TEST-1/2/3,**中间没有 CAD 验收 gate**。建议加 2 个新任务,deadline 卡在 LF-MECH-5(联系打样,6/02)之前:

### 6.1 LF-MECH-7 (mechanical 自加,PM 收编)

| 字段 | 值 |
|---|---|
| 名称 | v2 CAD 三层验证 + 视觉验收 |
| Owner | mechanical (Dave) |
| Deadline | 2026-05-30(打样下单前 3 天) |
| 输入 | `build_leg_v2.py` + `leg-geometry.yaml` v2.0 + `parts/*_v2.step` |
| 产物 | `output/LF-MECH-7-verify/{layer_a,layer_b}/` 全套 |
| Skill | `build123d-cad`(Layer A)+ `cad-vision-verify`(Layer B) |
| 依赖 | LF-MECH-1/2/3/4 完成 |
| 阻塞 | LF-MECH-5 联系打样厂 |

### 6.2 LF-TEST-0 (testing 新增)

| 字段 | 值 |
|---|---|
| 名称 | CAD 视觉验收(打样前) |
| Owner | testing (狐妖) |
| Deadline | 2026-05-31 |
| 输入 | LF-MECH-7 layer_b 全部产物 + 7-view + 参考图 |
| 产物 | `verdict.md` 签字(PASS/WARN/FAIL + 理由 ≤ 200 字) |
| Skill | `cad-vision-verify` 评分 + 人工目检 |
| 依赖 | LF-MECH-7 完成 |
| 阻塞 | Layer C PM gate |

### 6.3 LF-MECH-5 增加前置检查

PM 在 LF-MECH-5(联系打样)启动前,必须看到 LF-MECH-7 + LF-TEST-0 + Layer C 三签 PASS,否则不允许联系打样厂(否则等于把"占位长方块"送去 CNC 烧 7075 料)。

---

## 7. 已知诚实边界

- **Layer B 在 headless 环境下**:沙箱内通常没 OCP CAD Viewer 也没 anthropic SDK,Dave 这边只能跑 opencv / manual,**真 ai_vision 评分必须 testing 在有 Viewer/SDK 的环境跑**。沙箱内只产 7-view 截图 + manual 并排图。
- **参考图缺位**:目前没有"v2 单腿应该长什么样"的标准参考图。建议 LF-PRD-1(小米)在 v0.2 里追加 1-2 张参考渲染(要求小米从 Mini Cheetah / A1 公开图拼一张"我们的 v2 应该接近这个"的 mood board,不需精确尺寸)。
- **build123d 不在系统 Python**:本仓 mechanical 沙箱里 `python3 -c "import build123d"` 直接 ModuleNotFoundError。LF-MECH-7 跑验证必须在装好 build123d 0.10.x + ocp_vscode + anthropic SDK 的环境(推荐起一个 venv,放在 `.venv-cad/`,加入 .gitignore;不污染主仓 Python)。环境搭建归 sysadmin。
- **大型非凸多边形渲染问题**:OCP viewer 对 300 点级非凸多边形会 `face ignored`,如果 femur/tibia 后续加复杂减重花纹,必须按 build123d-cad `assets/parts/08_gear_spur_v2.py` 的"根实体 + 逐特征 Algebra Mode 融合"模式建模,否则 7-view 截图会出现"透明顶面"假象,误导 testing 视觉评分。

---

## 8. 与既有任务/文档的关系

- `shared/plan-leg-lf-v2.md`:本文是 **§11 补遗**(把 §10 之后的空白补上),需 PM 加入计划。
- `shared/leg-calibration-sop.md`(LF-MECH-6):SOP §1.1 提到 ⌀4 / ⌀3 H7 标定孔必须落 CAD,本文 Layer B contract.yaml 里要把它们作为约束写出来,LF-MECH-7 跑 verify 时一并卡住。
- `shared/test-plan-leg-lf-v2.md`(LF-TEST-1/2/3):那是**实物台架**测试,本文是**CAD 模型**验收,**不冲突,互补**。狐妖在 LF-TEST-0 多接 1 件活,但产出物比实物台架轻得多(只看图打分)。
- `prd/leg-3dof-v2.md` v0.1(LF-PRD-1):建议小米在 v0.2 追加"参考渲染"段(§7 已说)。

---

## 9. 变更记录

| 日期 | 版本 | 作者 | 变更 |
|---|---|---|---|
| 2026-05-21 | v0.1 | Dave (mechanical) | 起草版,响应用户 5/21 质问 "重新的结构是谁来验收的 + 两个 skill 能否用上";建议 PM 加 LF-MECH-7 / LF-TEST-0 / LF-MECH-5 前置检查 |
