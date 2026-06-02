# 左前腿 v2 工业级制作流程 + 验收方案

**版本**: v1.0 — 2026-05-21
**Owner**: project_manager (芳芳) 起草流程,mechanical (Dave) 执行,testing (狐妖) + user 联合验收
**起草触发**: 用户 5/21 吐槽"几何体演示 + 没用 parts lib 关节模组 + 缺曲面美感"
**关联**:
- 现状坐实:`shared/leg-mech-verify-pipeline.md`(Dave 起草的 verify 流水线,已 v0.1)
- 上游 spec:`mechanical/specs/leg-geometry.yaml v2.0`
- skill 池:`~/.agents/skills/build123d-cad`(P1→P4 多部件 Playbook + verify 三层) / `~/.agents/skills/cad-vision-verify`(Mode 2 Classic)
- 复用资源:`/Users/liyijiang/work/build123d-parts-lib/build123d_parts_lib/parts/actuators/`(QDD 谐波关节模组,12 文件 + assembly + verify_m23_m26_visual.py 模板)

---

## 0. 这份文档解决什么

`leg-mech-verify-pipeline.md` 只覆盖了"产物已出 → 三层验收"段。用户吐槽的根因发生在更前面 — **设计阶段就 wrong**:
- ❌ Box + Cylinder 几何体演示(Dave 已确认 472 行 grep 0 个 Fillet/Loft/Spline)
- ❌ 没 instance parts-lib actuators 已有的 QDD 关节模组(自己画了占位电机座)
- ❌ 没参考图就动手建模 → 没有"工业级"判据锚点

本文补的就是 **设计阶段 + 制作工艺 + 美学 gate 的全流程**,从用户拍参考图开始,到打样下单结束。Dave 那份 verify-pipeline 作为本流程 §Phase 4 的内嵌实现,不重复写。

---

## 1. 设计哲学(三条不退让的硬约束)

| # | 约束 | 反面例子 | 强制度 |
|---|---|---|---|
| **C1** | **关节模组必须 instance parts-lib actuators**(QDD Φ45×45 谐波减速),不自画电机座 | 5/21 v2.0-α 在 hip_bracket / hip_abductor 自画 ⌀22 BLDC 圆筒 | 硬 |
| **C2** | **Link(L0/L1/L2)必须用 Loft + Spline + Fillet** 出曲面,不用 Box+Cylinder 拼 | 5/21 v2.0-α tibia/femur 中空盒梁 = 长方体减厚 | 硬 |
| **C3** | **设计前必须有用户拍板的参考图 + 1 个工业级正向案例** | 5/21 v2.0-α 0 张参考图 → 美学评分缺锚点 | 硬 |

C1/C2 任一不满足 = 流程整段不通过,直接打回 Phase 1/2 重做。C3 在 Phase 0 卡门,缺参考图禁止启动后续 Phase。

---

## 2. 五阶段流程总表

```
┌─────────────────────────────────────────────────────────────────────┐
│ Phase 0  参考图 + 风格锚点    [PM + product_manager + user]         │
│   产物: prd/refs/<slug>.jpg + style_anchor.md(用户签字)            │
│   Gate: user 在飞书 ✅ 拍板 → 才进 Phase 1                          │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 1  关节模组复用 + 标准件清单    [mechanical + hardware]       │
│   产物: parts_candidates.md(actuators QDD + 螺丝/轴承/磁铁清单)    │
│   Gate: hardware 签字"BOM 与 LF-HW-2/3 一致" → 才进 Phase 2          │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 2  Link 工业级建模(每件 3 变体)   [mechanical Dave]           │
│   产物: parts/leg_links/{l0,l1,l2}.py + 3 变体 STEP + 选型 md        │
│   Gate: AI 自动 + Dave 自检 + user 在 V1/V2/V3 中圈选 → 才进 Phase 3 │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 3  装配 + 关节绑定   [mechanical Dave]                         │
│   产物: leg_v2_assembly.py(用 build123d Joint API)+ 7 视图渲染图  │
│   Gate: OCP 预览无碰撞 + render_joints=True 通过 → 才进 Phase 4      │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 4  三层验证 + 美学 gate   [Dave + 狐妖 + user + PM]           │
│   产物: layer_a/assert_log + layer_b/verdict + aesthetic_score      │
│   Gate: A 全过 + B ≥ 80 + 美学 user ✅ + PM Layer C → 才进 Phase 5  │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 5  打样下单(LF-MECH-5)   [mechanical + cost]                  │
│   前置: Phase 4 三方 + user 共四签 ✅                                │
└─────────────────────────────────────────────────────────────────────┘
```

每 Phase 出口都有用户/外部 reviewer 签字门,Dave 不能自己跳。

---

## 3. Phase 0 — 参考图 + 风格锚点

### 3.1 输入
- 用户在飞书拍 1-2 张工业级正向参考图(Mini Cheetah / A1 / B1 / 自定义工业设计稿)
- 落地 `prd/refs/`,product_manager(小米)起 `prd/refs/style_anchor.md` 写"风格描述 ≤ 200 字"

### 3.2 产物
| 文件 | 内容 |
|---|---|
| `prd/refs/<slug>.jpg ×2` | 来源 URL + "fair use for internal design reference" |
| `prd/refs/style_anchor.md` | 风格关键词(曲线/折线/工业感/有机感/包覆度...)+ 用户签字 |
| `prd/refs/anti_patterns.md` | "我们**不要**长这样"反面例 ≥ 1 张(防 Dave 又冲偏) |

### 3.3 Gate
**user 在飞书回 ✅ + 注明"以这张为风格锚"**。无此签字禁止进 Phase 1。
小米禁止用 AI 生成参考图,只能贴公开渲染/产品图(避免又造一张占位长方块)。

### 3.4 失败回路
user 拍完反悔 → 走 ECO `shared/eco-002-leg-style.md`,所有下游 Phase 重启,Phase 4 已签字作废。

### 3.5 Owner / Deadline
- Owner: product_manager (小米)
- Deadline: **2026-05-23**(周六,2 天内拿下)
- Skill 不需要,纯采集 + 用户拍板

---

## 4. Phase 1 — 关节模组复用 + 标准件清单

### 4.1 输入
- Phase 0 ✅ 的风格锚点
- `mechanical/specs/leg-geometry.yaml v2.0`(L0/L1/L2 长度 + DOF 限位)
- `build123d-parts-lib/parts/actuators/`(QDD 模组现成)

### 4.2 产物
| 文件 | 内容 |
|---|---|
| `domains/mechanical/output/LF-MECH-design/parts_candidates.md` | 标准件清单:3× QDD 模组 + 螺丝/轴承/磁铁/FFC connector |
| `domains/mechanical/output/LF-MECH-design/qdd_envelope.md` | QDD Φ45×45 模组在 hip_abduction / hip_pitch / knee 三处的安装坐标 + 可达包络 |
| `domains/mechanical/output/LF-MECH-design/actuators_instance.py` | 一个 sanity script:`from build123d_parts_lib.parts.actuators.assembly import ...` 实例化 3 套 QDD 摆出三轴 |

### 4.3 Skill 用法
**走 `build123d-cad/references/protocols/multi-part-playbook.md` Phase P1.5(标准件候选清单)**:
```bash
# AI 基于 P1 装配关系推断 + halt for user 确认
SKILL=~/.agents/skills/build123d-cad
cat $SKILL/references/protocols/multi-part-playbook.md | grep -A 30 "Phase P1.5"
```

QDD 模组直接复用 actuators 的 `assembly.py`,**禁止自画电机座**(C1 硬约束)。

### 4.4 Gate
- hardware (大法师) 签字:"QDD 模组与 LF-HW-2/3 主控板/驱动板 BOM 一致"
- mechanical (Dave) 签字:"3 套 QDD 在三关节坐标安装可达,无干涉"
- 飞书 2 ✅ 即放行

### 4.5 失败回路
QDD Φ45×45 不适用某关节(比如 hip_abduction 空间不够) → Dave 起 ECO 写"为什么这关节不能用 QDD",**经用户同意才允许该关节自画**。其他 2 关节仍必须用 QDD。

### 4.6 Owner / Deadline
- Owner: mechanical (Dave),hardware (大法师) 协签
- Deadline: **2026-05-26**(周二,3 天)

---

## 5. Phase 2 — Link 工业级建模(每件 3 变体)

### 5.1 输入
- Phase 1 ✅ 的 actuators_instance.py + parts_candidates.md
- Phase 0 风格锚点(决定走"折线工业感" vs "有机曲面")

### 5.2 产物
落到 **build123d-parts-lib 仓**(用户拍板 a/b 二选一,默认 a):

**a) 落 parts-lib(推荐)**:`build123d_parts_lib/parts/leg_links/`
```
leg_links/
├── README.md
├── PLAN.md
├── BOM.md
├── l0_hip_abductor.py     # 3 变体 V1 保守/V2 参考/V3 加强
├── l1_femur.py
├── l2_tibia.py
├── contracts/
│   ├── l0_contract.yaml
│   ├── l1_contract.yaml
│   └── l2_contract.yaml
├── cache/                  # 每件 STEP×3 + 7 视图 PNG×3
└── verify_links_visual.py  # 复用 verify_m23_m26_visual.py 模板改写
```

**b) 留在 robot-dog 仓**:`domains/mechanical/output/LF-MECH-design/leg_links/`(同上结构)
- 用 a 的好处:可被其他 robot 复用、parts-lib 已有视觉验收模板可直接抄
- 用 b 的好处:无需 cross-repo PR,改起来快

### 5.3 Skill 用法
走 `build123d-cad multi-part-playbook Phase P2`(每部件 3 变体对比):
- **Step 2.0**:Dave 在 `parts_candidates.md` 加"代码库巡查"段(借鉴 actuators rotor_shell 的曲面手法)
- **Step 2a**:每件出 V1 保守/V2 参考/V3 加强 3 变体,**用 Loft + Spline + Fillet**(C2 硬约束)
- **Step 2b**:AI 自动比对(质量 / 工艺难度 / 美学评分)
- **Step 2c**:Dave 跑三层断言(`is_valid` / 尺寸 / volume / STEP 重导入 < 0.1%)
- **Step 2d**:**user 在飞书圈选 V1/V2/V3**(每件独立选,不强制三件同档)

### 5.4 Gate
- Dave 自检:三层断言全过 + grep Fillet/Loft/Spline 出现次数 ≥ 5(C2 硬约束量化)
- AI 自动比对:V1/V2/V3 对比表给出推荐
- **user 在飞书圈选**:每件独立选 1 个变体
- 三方齐备才进 Phase 3

### 5.5 失败回路
- 三层断言挂:Dave 改代码,**不允许跳过**
- 美学不过(用户三件都不满意):Dave 重出 V4/V5/V6,**最多 2 轮**,2 轮还不过 → 跨域 sync 重新对齐 Phase 0 风格锚

### 5.6 Owner / Deadline
- Owner: mechanical (Dave)
- Deadline: **2026-06-02**(周二,7 天 — 3 件 × 3 变体 = 9 个 STEP + 验证)

---

## 6. Phase 3 — 装配 + 关节绑定

### 6.1 输入
- Phase 2 ✅ 用户选定的 3 件 link STEP
- Phase 1 actuators QDD 模组 STEP

### 6.2 产物
| 文件 | 内容 |
|---|---|
| `domains/mechanical/output/LF-MECH-asm/leg_v2_assembly.py` | 替换现 `LF-MECH-asm-preview/build_leg_v2.py`(标记为 v2.0-α 归档,不删) |
| `LF-MECH-asm/leg_v2_assembly.{step,stl}` | 装配 STEP/STL |
| `LF-MECH-asm/joint_to_crossref.md` | Joint 名 ↔ leg-geometry.yaml 字段 ↔ URDF link/joint 名 三向映射 |
| `LF-MECH-asm/views/{iso,front,side,top,bottom,left,right}.png` | 7 视图渲染 |

### 6.3 Skill 用法
走 `build123d-cad multi-part-playbook Phase P3`:
- **必须用 build123d Joint API**(RevoluteJoint × 3 + RigidJoint),不准用裸 Pos/Rot 拼
- **必须 `show(..., render_joints=True)` 出预览**
- 碰撞检测:三关节扫到极限位姿,无干涉
- 出爆炸动画(可选,但加分)

### 6.4 Gate
- Dave 跑 collision check:0 干涉
- 7 视图渲染图上传飞书,user 视觉初判
- mechanical(Dave)签字 → 进 Phase 4

### 6.5 Owner / Deadline
- Owner: mechanical (Dave)
- Deadline: **2026-06-04**(周四,2 天)

---

## 7. Phase 4 — 三层验证 + 美学 gate(细化 Dave verify-pipeline)

### 7.1 内嵌 leg-mech-verify-pipeline.md 三层

| Layer | 内容 | 详细规范 | 通过门槛 |
|---|---|---|---|
| **A** Dave 自检 | BRep / 体积 / STEP 重导入 三层断言 | `leg-mech-verify-pipeline.md` §3 | 全过 |
| **B** 视觉验收 | cad-vision-verify Mode 2 Classic 7 视图 + 参考图比对 | 同 §4 | 评分 ≥ 80 |
| **C** PM gate | 流程闭合 + 5 项 checklist | 同 §5 | 全过 |

### 7.2 新增 Layer D — 美学 gate(本流程关键创新)

cad-vision-verify Mode 2 Classic 评的是"几何 vs spec",**评不出"美感 vs 用户偏好"**。所以加一道 user 主观签字门:

#### 7.2.1 输入
- Phase 0 风格锚点 `prd/refs/style_anchor.md` + 反面例 `anti_patterns.md`
- Phase 3 7 视图渲染 + 装配 STEP

#### 7.2.2 评分维度(user 在飞书逐项 ✅ / ❌)
| 维度 | 通过判据 |
|---|---|
| 形态完整度 | 看着像"腿",不像"几何体堆叠" |
| 曲面美感 | 至少 3 处可见 Fillet/Loft 曲面过渡 |
| 工业感 | 与 style_anchor.md 关键词一致 |
| 反面例排除 | 不长成 anti_patterns.md 里的样子 |

4 项至少 3 项 ✅ 才通过。3 项以下 → 退回 Phase 2 改 link 变体。

#### 7.2.3 Owner
- 评分:**user 本人**(不可代签)
- 协助:product_manager (小米) 在飞书贴图 + 列对比表

### 7.3 总 Gate(Phase 4 出口)
**A 全过 + B ≥ 80 + C 流程闭合 + D 美学 user ✅ — 四签齐才进 Phase 5。** 任一缺失禁止打样。

### 7.4 Owner / Deadline
- Layer A:Dave / 2026-06-05
- Layer B:Dave 出图 + testing(狐妖)评分 / 2026-06-06
- Layer C:PM(我)/ 2026-06-07
- Layer D:user / 2026-06-07

---

## 8. Phase 5 — 打样下单(LF-MECH-5)

### 8.1 前置
Phase 4 四签 ✅(A/B/C/D)+ cost(兔子精)D7 报价回填完成。

### 8.2 产物
- `domains/mechanical/output/LF-MECH-5/rfq.md` 升级版(7075-T6 + 阳极氧化 + 倒角 R0.5 工艺要求)
- 工厂打样合同(cost 主导)

### 8.3 Owner / Deadline
- Owner: mechanical (Dave) RFQ + cost (兔子精) 报价 + PM 签合同
- Deadline: **2026-06-09**(周二,3 天 — 留一天做打样厂沟通缓冲)
- 打样回件:**2026-06-19**(顺延原 6/12 计划 7 天 — Phase 1-4 多花 7 天的代价)

---

## 9. 工具与脚本一览

### 9.1 build123d-cad skill
| 用法 | 文件 |
|---|---|
| Phase 1 P1.5 标准件候选 | `references/protocols/multi-part-playbook.md` Phase P1.5 |
| Phase 2 3 变体建模 | 同上 Phase P2 + `references/protocols/single-part-playbook.md` |
| Phase 3 装配 + Joint | 同上 Phase P3 |
| Layer A 三层断言 | `references/verify/cadcodeverify.md` + `layer1-verification.md` |

### 9.2 cad-vision-verify skill
| 用法 | 命令 |
|---|---|
| 7 视图截图 | `scripts/screenshot.py --step ...step --output-dir views/` |
| Layer 0 contract | `scripts/auto_contract.py --spec leg-geometry.yaml ...` |
| Layer 2 视觉验证 | `scripts/verify_loop.py --contract --ref-dir --output-dir` |
| 根因诊断 | `scripts/diagnose.py`(失败时自动调) |

### 9.3 复用模板
- 视觉验证脚本:`build123d_parts_lib/parts/actuators/verify_m23_m26_visual.py`(改 PARTS = [(...l0...), (...l1...), (...l2...)] 即可)
- contract 起草:`build123d_parts_lib/parts/actuators/cache/*.json`(如有 contract.yaml 抄结构)

### 9.4 环境(已委托 sysadmin)
`.venv-cad/`:build123d 0.10.x + ocp_vscode + anthropic + cv2 + pillow + pyyaml(见 `LF-MECH-7-verify/README.md`)

---

## 10. 与现有任务的关系

### 10.1 LF-MECH-2/3/4(已交,5/21)产物降级
| 件 | 旧定位 | 新定位 |
|---|---|---|
| `parts/femur_left_v2*.step` | LF-MECH-2/3 交付件 | **v2.0-α 几何体演示**,作工艺/质量基线对比,不删 |
| `parts/tibia_left_v2*.step` | 同上 | 同上 |
| `parts/hip_abductor_left_v2.step` | 同上 | 同上 |
| `parts/hip_bracket_left_v2.step` | LF-MECH-4 交付件 | 同上 |

**STEP/JSON 文件保留**,改名加 `_alpha` 后缀(LF-MECH-2v2 出工业级版后,默认指针指 v2)。

### 10.2 plan-leg-lf-v2.md 任务变化(下一步 v1.3 落)
| 任务 ID | 状态 | 备注 |
|---|---|---|
| LF-MECH-2 | done(α 版) | 5/21 已交,降级 |
| LF-MECH-3 | done(α 版) | 同上 |
| LF-MECH-4 | done(α 版) | 同上 |
| **LF-MECH-2v2**(新) | pending | Dave / 6/02 / Phase 2 工业级 femur+tibia |
| **LF-MECH-3v2**(新) | pending | Dave / 6/02 / Phase 2 工业级 abductor + 关节孔 |
| **LF-MECH-4v2**(新) | pending | Dave / 6/02 / Phase 2 工业级 hip_bracket |
| **LF-MECH-asm-v2**(新) | pending | Dave / 6/04 / Phase 3 装配 |
| LF-MECH-7 | 升级 | 加 Layer D 美学 gate,deadline 6/05-07 |
| LF-TEST-0 | 升级 | 评 Layer B 也评 Phase 1 standard-parts 复用 |
| LF-MECH-5 | deadline 顺延 | 6/02 → 6/09(7 天工业级重做代价) |
| **LF-PRD-3**(新) | pending | 小米 / 5/23 / Phase 0 参考图 + style anchor |
| LF-PRD-1 | 升级 | v0.2 加 mood board + style anchor 链入 |

### 10.3 关键路径影响
**v2 单腿台架 e2e(LF-FW-5 / LF-TEST-3)deadline 6/18 → 顺延至 6/25**(7 天)。
缓解:firmware (LF-FW-1/2/4) 不依赖 v2 工业级件,可继续走;LF-FW-5 用 PETG α 件做无负载控制环验证(R1 风险备件方案,本来就准备的)。

### 10.4 与 v1.2 §11 的关系
v1.2 §11 的 LF-MECH-7 / LF-TEST-0 **不取消,扩容**:
- 原"layer A/B/C 三层" → 升级为本文 Phase 4(加 Layer D 美学)
- 评 v2.0-α 还是 v2 工业级件 → **评 v2 工业级件**(α 件已是基线对比)

---

## 11. 风险

| ID | 风险 | 缓解 |
|---|---|---|
| **R6** | user 拍参考图反复变 → Phase 2 重做 | Phase 0 一次性签字门;反悔走 ECO 重启,不允许"小修补" |
| **R7** | QDD 模组 Φ45 与 hip_abduction 空间冲突 | Phase 1 ECO 接口预留;实在不行该关节走自画 + user 同意 |
| **R8** | Dave 一人三件 × 3 变体 7 天压力大 | 允许 Phase 2 跨周,LF-MECH-5 顺延至 6/09(已做 7 天 buffer) |
| **R9** | 美学评分主观 → user 反复 ❌ | Phase 0 用 anti_patterns.md 做反面例锚定;最多 2 轮重做后跨域 sync 决断 |
| **R10** | parts-lib 落地 a 路径 → cross-repo PR 慢 | b 路径作 fallback;先在 b 跑通再 cherry-pick 到 a |

---

## 12. 决策门一览(谁签字 → 什么放行)

| Gate | 签字人 | 放行的下游 |
|---|---|---|
| **Phase 0 风格锚** | user | Phase 1 启动 |
| **Phase 1 standard-parts** | hardware + mechanical | Phase 2 启动 |
| **Phase 2 link 选型** | user(每件独立选) | Phase 3 启动 |
| **Phase 3 装配** | mechanical | Phase 4 启动 |
| **Phase 4-A** | mechanical | Phase 4-B |
| **Phase 4-B** | testing | Phase 4-C |
| **Phase 4-C** | PM | Phase 4-D |
| **Phase 4-D 美学** | user | Phase 5(打样)放行 |
| **Phase 5 打样合同** | mechanical + cost + PM | LF-MECH-5 完成,等回件 |

任何一道门 ❌ → **整段回退到上一 Phase**,**绝不允许跳门或多件不同 Phase 并行**。

---

## 13. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-21 | v1.0 | 初版,响应用户 5/21 "制作流程和验收方案,做好" 指令。串起 build123d-cad multi-part-playbook P1→P4 + cad-vision-verify Mode 2 Classic + 美学 gate;LF-MECH-2/3/4 v2.0-α 降级处理 |
