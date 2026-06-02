# 反面例 — 我们**不要**长这样

> Phase 0 反面锚（[`shared/leg-mech-build-process.md`](../../shared/leg-mech-build-process.md) §3.2）。
> 与 [`style_anchor.md`](style_anchor.md) 配对：正向锚说"长成这样 PASS"，反面例说"长成这样直接 FAIL，禁止过 Phase 4 Gate"。

## 反例 #1：v2.0-α 几何体演示（5/21 事故现场）

**图源**：`domains/mechanical/output/LF-MECH-asm-preview/leg_v2_iso.png`
**生成方式**：Dave 5/21 LF-MECH-2/3/4 first pass — 用纯 Box / Cylinder + 朴素 hole 拼出占位几何，**当作了最终设计提交**。

![v2.0-α 反面例](../../domains/mechanical/output/LF-MECH-asm-preview/leg_v2_iso.png)

### 为什么这是反面例

| # | 问题 | 与 [style_anchor](style_anchor.md) 冲突 |
|---|---|---|
| 1 | **长方块腿** — femur 是裸露蓝色矩形 Box，没有任何收腰/曲面/Loft | 违反"有机曲面 + 圆角过渡"，违反"禁止整体长方块" |
| 2 | **塑料感色块** — 蓝/橙/红裸色，看起来像玩具/Lego | 违反"CNC 铝本色 / 阳极黑"材质暗示 |
| 3 | **关节裸露原始圆柱** — 没有 QDD 模组的大盘外壳，只有同轴 cylinder | 违反"电机+编码器模组化(QDD 大盘风格)" |
| 4 | **减重孔**为简单 2 个圆孔，未走桁架/规整阵列 | 违反"内部桁架 + 适度减重孔" |
| 5 | **足端**是切平方棍 + 红块，无半球/收尾特征 | 违反"足端橡胶半球 / 圆头收尾" |
| 6 | **比例失调** — femur 视觉远长于 tibia(且 tibia 像被斜拍出去的方块) | 违反 PRD §7"股胫比例(80mm vs 70mm)，不允许一段长出 2× 畸形" |
| 7 | **整体没有"准产品级"语义** — 看就像 CAD tutorial 截图 | 违反"工业感 / 功能裸露 / 准产品级" |

### 复盘要点

- 这套 STEP 在 5/21 被用户当场吐槽「长方块」 → 触发 plan v1.3 工业级制作流程上线（`shared/plan-leg-lf-v2.md` §12）。
- v2.0-α 已**降级为几何基线**，不作为最终产物。Dave 的 LF-MECH-2v2/3v2/4v2 必须 Loft + Spline + Fillet 重做，每件 ≥ 3 变体，按 [build-process](../../shared/leg-mech-build-process.md) §6 Layer D 美学 gate 评审。

## 反例 #2 通用禁忌项（无图，只锚词）

| 禁忌 | 描述 |
|---|---|
| 一根直棍腿 | 三段不分明、关节没有视觉断点 |
| 同轴度失真 | 髋两个轴可见错位、看起来要散架 |
| 足端切平方棍头 | tibia 末端无半球/凸台/收尾 |
| 股胫比例倒挂 | tibia ≥ 2× femur 或反之，畸形 |
| 螺丝裸露阵列 | 表面布满 M2/M3 沉头孔，无外壳/无包覆 |
| 整腿同一颜色裸 PLA | 看起来像 3D 打印 demo 而非产品 |
| 用 AI 生成"假占位渲染" | 5/21 事故第二种形态 — **绝对禁止** |

## Gate 应用

- LF-MECH-7 Layer B（cad-vision-verify Mode 2）：渲染图与本反例**任一**特征匹配 → 直接 FAIL，回 LF-MECH-2v2/3v2/4v2 重做。
- LF-MECH-7 Layer D（美学 gate）：用户 ✅ / 三选一时，本反例的所有禁忌项**不允许在候选 V1/V2/V3 任何一版中出现**，否则 Dave 须先自检。

## 关联

- 正向锚：[`style_anchor.md`](style_anchor.md)
- PRD §7 mood board：[`../leg-3dof-v2.md#参考渲染--mood-board`](../leg-3dof-v2.md)
- 制作流程：[`shared/leg-mech-build-process.md`](../../shared/leg-mech-build-process.md)
