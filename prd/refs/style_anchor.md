# 风格锚点 — Robot Dog 单腿 v2

> Phase 0 卡门产物（[`shared/leg-mech-build-process.md`](../../shared/leg-mech-build-process.md) §3）。
> 用户在飞书 ✅ 之前，下游 Phase 1 / LF-MECH-design-1 不准启动。

## 风格关键词（≤ 200 字）

**整体语调**：工业感 / 功能裸露 / 准产品级 — 不是玩具、不是 Lego 积木。

- **结构语义**：三段式分明（hip_abductor / femur / tibia），不是一根直棍。关节中心点清晰，电机+编码器盘外露作为视觉焦点。
- **几何语言**：以**有机曲面 + 圆角过渡**为主（参考 Mini Cheetah 股胫的 Loft 收腰、A1 髋臂的包覆曲面），允许局部直边但**禁止整体长方块**。
- **材质暗示**：CNC 铝本色 / 阳极黑 / 局部 CFRP；不允许塑料感色块（蓝/橙/红裸 PLA）。
- **减重策略**：内部桁架 + 适度减重孔（Mini Cheetah 大盘镂空风格），孔形规整、不堆砌。
- **足端**：橡胶半球 / 圆头收尾，禁止切平方棍头。
- **包覆度**：电机+编码器**模组化**（QDD 大盘风格），不是裸露螺丝堆。

## 锚定参考图

- `refs/mini_cheetah_leg.jpg` — MIT Mini Cheetah，**首选风格锚**（铝本色 + 大盘 QDD + 三段腿）。
- `refs/unitree_a1_leg.jpg` — Unitree A1，**比例参考锚**（黑色包覆 / 股胫比例 / 整腿与躯干视觉占比）。

## 用户拍板槽位

> ⚠️ 此节须用户**亲自**在飞书回复确认，AI 不得代签。

- **签字日期**：________________
- **签字人**：________________ (飞书 user)
- **指定首选锚**（勾选其一）：
  - [ ] Mini Cheetah（铝本色工业感）
  - [ ] Unitree A1（黑色包覆产品感）
  - [ ] 混合：Mini Cheetah 结构语义 + A1 比例
- **追加修正词**（可选，由用户填写）：________________

签字 ✅ 一旦落定，反悔走 [`shared/eco-002-leg-style.md`](../../shared/eco-002-leg-style.md)（Phase 0 重启），不允许"小修补"。

## 关联

- 反面例：[`anti_patterns.md`](anti_patterns.md)
- PRD §7 mood board：[`../leg-3dof-v2.md#参考渲染--mood-board`](../leg-3dof-v2.md)
- 美学 gate 应用：[`shared/leg-mech-build-process.md`](../../shared/leg-mech-build-process.md) §6 Phase 4 Layer B / D
