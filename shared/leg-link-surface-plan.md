# 三 link 曲面工艺地图 — v0.1

**版本**: v0.1 — 2026-05-21(EOD 加急预备件)
**Owner**: mechanical (Dave)
**用途**: 为 L0/L1/L2 link 列**几何手段地图**(Loft / Spline / Fillet 各处),不依赖 5/23 风格锚 — 等小米参考图到位后直接套风格参数,代码骨架已就位。
**上游**:
- `leg-mech-build-process.md` C2 硬约束(每 link Loft+Spline+Fillet 出现次数 ≥ 5 处)
- `shared/qdd-envelope.md v0.1`(三关节 BoundingBox)
- `shared/parts-candidates.md v0.1`(抱箍方案锚定)
- `mechanical/specs/leg-geometry.yaml v2.0`(L0=25 / L1=80 / L2=70 / 走线槽要求)
**下游**:
- LF-MECH-2v2 femur 工业级 3 变体 → 直接消费本表 §5
- LF-MECH-3v2 abductor + tibia → 消费 §4 §6
- LF-MECH-4v2 hip_bracket → 消费 §3
- 风格锚到位后,本表 V1/V2/V3 三档参数填实 + 出代码

---

## 0. 这份文档解决什么

`leg-mech-build-process.md` C2 量化阈值:**每 link 必须出现 Loft / Spline / Fillet ≥ 5 处**。
5/21 v2.0-α 版 femur/tibia 是 472 行 grep **0 次** Fillet/Loft/Spline,纯 Box+Cylinder 拼接,被打回。

本文不等 5/23 风格锚到位,**先把"哪个面用哪种几何手段"这件事拆清楚**:

- **Loft 面**:跨截面差异化的主梁外侧 / 关节过渡区
- **Spline 边**:主梁外缘曲线 / 走线槽轮廓 / 美学线
- **Fillet 棱**:几何过渡硬棱 / 应力集中点 / 装配安全棱

5/23 风格锚到位后:
- 锚点定"折线工业感" → Loft 截面用方变方,Fillet R 取小(R1.5),Spline 取直线段拟合
- 锚点定"有机曲面" → Loft 截面用椭圆变椭圆,Fillet R 取大(R5),Spline 多段贝塞尔

骨架不变,**只改参数**。这就是预备工作的价值。

---

## 1. C2 量化阈值检查模板(每 link 通过条件)

| 检查项 | 通过判据 | 检查方法 |
|---|---|---|
| Loft 出现次数 | ≥ 1(主梁) | `grep -c "loft\|Loft" <link>.py ≥ 1` |
| Spline 出现次数 | ≥ 2(外缘 + 内槽) | `grep -c "Spline\|spline\|Bezier\|bezier" <link>.py ≥ 2` |
| Fillet 出现次数 | ≥ 3(过渡 + 装配 + 应力) | `grep -c "fillet\|Fillet" <link>.py ≥ 3` |
| 三者**合计** ≥ 5 | C2 硬约束 | 上述合计 |
| 0 个 Box/Cylinder 单独成形主梁 | 防"几何体堆叠"再发生 | 主梁段无独立 `Box(`/`Cylinder(` 出现 |

> Layer A 三层断言(LF-MECH-7-A)在 `assert_log.txt` 末尾输出本 5 项。任一不过 → 整 link 退回重做。

---

## 2. 通用几何手段(三 link 共用)

### 2.1 主梁 Loft 截面参数化

每 link 主梁段沿长度方向至少 3 个截面:**根 / 中 / 末**,Loft 串接。

```python
# 骨架伪代码(风格锚到位后填入截面尺寸)
with BuildPart() as femur:
    with BuildSketch(Plane.XY) as root:
        # 根截面(贴 hip_pitch QDD,Φ45 法兰适配)
        # V1 保守:Rectangle(28, 22) - 圆角 Fillet R3
        # V2 参考:Ellipse(a=14, b=11)
        # V3 加强:Rectangle(30, 24) - Spline 4 控制点 polish
        ...
    with BuildSketch(Plane.XY.offset(L1/2)) as mid:
        # 中截面(主梁中段,最瘦,减重)
        # V1 保守:Rectangle(20, 16) - Fillet R2
        # V2 参考:Ellipse(a=10, b=8)
        # V3 加强:Spline 8 控制点 拟合"骨头"形
        ...
    with BuildSketch(Plane.XY.offset(L1)) as tip:
        # 末截面(贴 knee QDD)
        # 同根截面策略
        ...
    loft([root.sketch, mid.sketch, tip.sketch])  # ← Loft 主梁
```

### 2.2 Fillet 应用规则

| 棱位置 | R 范围(等风格锚定) | 强制度 |
|---|---|:---:|
| Loft 段两端与抱箍接合处 | R1 ~ R3 | **强制**(应力集中) |
| 主梁外圆 4 棱(矩形截面) | R1.5 ~ R5 | **强制** |
| 走线槽口部 | R0.5 | **强制**(线缆免割伤) |
| 抱箍剖切线 | R0.5 倒角 | **强制**(装配防伤) |
| 减重孔边 | R0.5 倒角 | **强制** |

### 2.3 Spline 应用规则

| 位置 | 控制点数 | 用途 |
|---|---:|---|
| 主梁外缘曲线(矢状面投影) | 4 ~ 8 | 美学锚 — 风格锚定 |
| 走线槽轮廓(非直槽) | 4 | 让线缆顺势走旋转轴附近 |
| 抱箍外缘(非纯圆) | 4 | 让模组与 link 视觉过渡平滑 |

---

## 3. L0 — hip_bracket(parent: 底盘)

### 3.1 几何任务

- bracket 是底盘到 hip_abduction 模组的安装支架。
- 一端固定到底盘(平板法兰 + 4× M3 螺孔 PCD ≈ 30 mm,与现行 v1 复用,**不做曲面**)
- 另一端抱箍 QDD 模组 Φ45(**做曲面 + 抱箍剖切**)
- 中间过渡段 = 主曲面区

### 3.2 Loft / Spline / Fillet 地图

| 几何手段 | 位置 | 数量 | 备注 |
|---|---|:---:|---|
| **Loft** | 底盘平板 → 抱箍圆环 截面渐变 | 1 | 矩形(60×30)→ Φ45 圆环,3 截面 |
| Spline | 抱箍外缘投影曲线(垂直于 Φ45 轴) | 1 | 6 控制点,风格决定凹凸 |
| Spline | bracket 顶视图外缘 | 1 | 4 控制点 |
| Fillet | 底盘连接面 4 角 | 1 | R3(应力集中) |
| Fillet | 抱箍剖切线两端 | 1 | R0.5 倒角 |
| Fillet | Loft 段与抱箍交线 | 1 | R2 |
| Fillet | M3 抱箍螺栓孔口 | 1 | R0.3 |
| **C2 计数** | Loft=1 / Spline=2 / Fillet=4 | **合计 7 ≥ 5** | ✅ |

### 3.3 关键尺寸约束

| 字段 | 值 | 来源 |
|---|---|---|
| 抱箍内径 | Φ45 + 0.10 mm 装配间隙 | qdd-envelope.md §6 |
| 抱箍长度(沿 QDD 轴向) | 25 ~ 30 mm | 覆盖 housing 主体段(z=0~30) |
| 抱箍剖切线 | 1 处,顶部(+Y 方向),配 2× M3 | parts-candidates.md §2.2 |
| 与底盘接合面 | 现 v1 hip_bracket 4 孔位继承(由 LF-MECH-4v2 设计时 read v1 STEP) | mechanical/parts/hip_bracket_left.step |

---

## 4. L0 续 — hip_abductor link(parent: hip_abduction QDD child / hip_pitch QDD parent)

### 4.1 几何任务

- 一端紧固到 hip_abduction QDD 输出法兰(6× M2 PCD 34 沉孔)
- 另一端抱箍 hip_pitch QDD 模组 Φ45(同 §3 抱箍)
- 中间臂长 = 25 mm 主曲面区(qdd-envelope.md §5.1 abductor 抱箍起点 leg z=+24.25)
- **难点**:25 mm 太短,Loft 截面变化空间被压缩

### 4.2 Loft / Spline / Fillet 地图

| 几何手段 | 位置 | 数量 | 备注 |
|---|---|:---:|---|
| **Loft** | 法兰侧 Φ40 圆形 → 抱箍 Φ45 圆环 截面渐变 | 1 | 极短 Loft(25 mm),3 截面:法兰 / 中过渡 / 抱箍 |
| Spline | 主臂矢状面投影外缘 | 1 | 4 控制点 |
| Spline | 走线槽轮廓(沿臂内侧 +Y 面) | 1 | 4 控制点,容许 abduction 摆 ±20° 服务环 |
| Fillet | 法兰与主臂交线 | 1 | R2(应力 + 美学) |
| Fillet | 抱箍剖切线两端 | 1 | R0.5 |
| Fillet | 走线槽边缘 | 1 | R0.5(线缆免割) |
| Fillet | M2 沉孔口部 | 1 | R0.3 |
| **C2 计数** | Loft=1 / Spline=2 / Fillet=4 | **合计 7 ≥ 5** | ✅ |

### 4.3 关键尺寸约束

| 字段 | 值 | 来源 |
|---|---|---|
| 法兰侧 PCD | M2×6 沉孔 PCD 34 | qdd-envelope.md §2 |
| 中心 Φ12 凹腔 | 深 ≥ 2 mm,避让 QDD 轴承内圈 | qdd-envelope.md §2.1 |
| 抱箍内径 | Φ45 + 0.10 mm | qdd-envelope.md §6 |
| 走线槽 | 4 mm 宽 × 6 mm 深,沿臂内侧 | leg-geometry.yaml `cable_routing.power_ffc.path` |
| 服务环让位 | abduction 摆 ±20° → 槽口张角 ≥ 50° | leg-geometry.yaml `joint_clamps.hip_abduction` |

---

## 5. L1 — femur(parent: hip_pitch QDD child / knee QDD parent)

### 5.1 几何任务

- 一端紧固到 hip_pitch QDD 输出法兰
- 另一端抱箍 knee QDD 模组 Φ45
- 中间臂长 80 mm,但**两端各被 QDD 占 22.5 mm 半径**,主梁可用长度 ≈ 35 mm(qdd-envelope.md §7)
- **重点**:35 mm 主梁要塞下 Loft 三截面 + 减重孔 + 走线槽 + AS5047P 信号过路
- **风格自由度最大**(三 link 中曲面戏最足,user 圈选 V1/V2/V3 时主要看这件)

### 5.2 Loft / Spline / Fillet 地图

| 几何手段 | 位置 | 数量 | 备注 |
|---|---|:---:|---|
| **Loft** | 主梁 root → mid → tip 三截面渐变 | 1 | 35 mm 长 Loft,V1 矩形渐变 / V2 椭圆渐变 / V3 Spline 自由形 |
| Spline | 主梁矢状面投影外缘(顶视图) | 1 | 6 控制点 |
| Spline | 主梁冠状面投影外缘(侧视图) | 1 | 6 控制点 |
| Spline | 走线槽轮廓 | 1 | 4 控制点,沿主梁内侧 -Y 走 |
| **Loft** *(可选)* | 减重孔形状沿厚度变化(锥形减重) | 1 | V3 加强 only |
| Fillet | 法兰侧 → 主梁过渡 | 1 | R2 ~ R5 |
| Fillet | 抱箍 → 主梁过渡 | 1 | R2 ~ R5 |
| Fillet | 主梁外缘 4 棱(矩形截面情况) | 1 | R1.5 ~ R5 |
| Fillet | 走线槽边缘 | 1 | R0.5 |
| Fillet | 减重孔边 | 1 | R0.5 倒角 |
| Fillet | M2 / M3 沉孔口部 | 1 | R0.3 |
| **C2 计数(V1/V2)** | Loft=1 / Spline=4 / Fillet=6 | **合计 11 ≥ 5** | ✅ |
| **C2 计数(V3)** | Loft=2 / Spline=4 / Fillet=6 | **合计 12 ≥ 5** | ✅ |

### 5.3 关键尺寸约束

| 字段 | 值 | 来源 |
|---|---|---|
| 主梁最大截面(根) | 28×22 ~ 30×24 mm(V1/V2/V3 不同) | leg-geometry.yaml v2.0(femur 25×18 v2.0-α 太瘦,v2 加大) |
| 主梁最小截面(中) | 20×16 ~ 18×14 mm | 减重锚点(spec §1 注释中 `wall_2mm 18×14 减 40% 质量` 启发) |
| 减重孔 | 2 ~ 3 处 ⌀10 ~ ⌀12,沿主梁中线 | leg-geometry.yaml `mass_g_by_wall` 注释 |
| 走线槽 | 4 mm 宽 × 6 mm 深,沿主梁内侧(-Y 面) | leg-geometry.yaml `cable_routing.power_ffc.path` |
| 抱箍内径 | Φ45 + 0.10 mm | qdd-envelope.md §6 |
| 三梯度壁厚 | 2 mm / 3 mm / 4 mm(沿用 v2.0-α 三档) | LF-MECH-2v2 三变体定义 |

### 5.4 V1 / V2 / V3 风格分支(等 5/23 风格锚到位填具体参数)

| 变体 | Loft 截面 | Spline 控制点 | Fillet R | 视觉锚 |
|---|---|---|---|---|
| V1 保守 | 矩形 → 矩形(根 30×24,中 20×16,末 30×24) | 直线 4 点 | R1.5 ~ R2 | 折线工业感 |
| V2 参考 | 椭圆 → 椭圆(根 a=15,中 a=10,末 a=15) | 贝塞尔 6 点 | R3 | Mini Cheetah 风 |
| V3 加强 | Spline 自由截面(每截面 8 控制点) | 自由 8 点 | R5 | "骨头" 有机感 |

> 风格锚到位后,LF-MECH-2v2 阶段 user 在飞书圈选 V1/V2/V3,选 1 出 STEP。

---

## 6. L2 — tibia(parent: knee QDD child)

### 6.1 几何任务

- 一端紧固到 knee QDD 输出法兰(6× M2 PCD 34)
- 另一端连接足端橡胶垫(球形端 + 沉孔安装)
- 主梁长 70 mm,但近 knee 端被 QDD 占 22.5 mm 半径,主梁可用长度 ≈ 47 mm
- **足端**:Spline 球面过渡到平整橡胶安装面,**美学第二关键件**(足端外露,直接看)

### 6.2 Loft / Spline / Fillet 地图

| 几何手段 | 位置 | 数量 | 备注 |
|---|---|:---:|---|
| **Loft** | 主梁 root → mid → 足端附近 截面渐变 | 1 | 47 mm 长 Loft |
| **Loft** | 主梁末段 → 足端球形过渡 | 1 | 球形过渡用 Loft |
| Spline | 主梁矢状面投影外缘(顶视图) | 1 | 6 控制点 |
| Spline | 主梁冠状面投影外缘(侧视图) | 1 | 6 控制点 |
| Spline | 足端球形外缘 | 1 | 闭合 Spline,8 控制点 |
| Fillet | 法兰侧 → 主梁过渡 | 1 | R2 ~ R5 |
| Fillet | 主梁 → 足端过渡 | 1 | R3(美学关键) |
| Fillet | 主梁外缘 4 棱 | 1 | R1.5 ~ R5 |
| Fillet | 减重孔边 | 1 | R0.5 倒角 |
| Fillet | M2 沉孔口部 | 1 | R0.3 |
| **C2 计数** | Loft=2 / Spline=3 / Fillet=5 | **合计 10 ≥ 5** | ✅ |

### 6.3 关键尺寸约束

| 字段 | 值 | 来源 |
|---|---|---|
| 主梁根截面 | 22×15 ~ 24×17 mm | leg-geometry.yaml v2.0 注释 |
| 主梁末截面 | 14×11 ~ 18×13 mm | 同上 |
| 减重孔 | 2 处 ⌀8 ~ ⌀10 | spec §1 注释 |
| 足端橡胶垫接触面 | 平面 ⌀15 mm + 球形过渡 R5 | v1 沿用 |
| 足端球面 | R8 ~ R12(美学锚定) | 风格决定 |

### 6.4 V1 / V2 / V3 风格分支(同 §5.4 模板)

| 变体 | 主梁截面 | 足端形态 | 视觉锚 |
|---|---|---|---|
| V1 保守 | 矩形渐变 | 直接 R5 倒角 + 平面 | 折线 |
| V2 参考 | 椭圆渐变 | 球面 R8 自然过渡 | Mini Cheetah |
| V3 加强 | Spline 自由 | "脚趾"形 + 双 R 复合 | 有机 |

---

## 7. C2 计数总表

| link | Loft | Spline | Fillet | 合计 | 通过 ≥ 5? |
|---|:---:|:---:|:---:|:---:|:---:|
| L0a hip_bracket | 1 | 2 | 4 | 7 | ✅ |
| L0b hip_abductor | 1 | 2 | 4 | 7 | ✅ |
| L1 femur(V1/V2) | 1 | 4 | 6 | 11 | ✅ |
| L1 femur(V3) | 2 | 4 | 6 | 12 | ✅ |
| L2 tibia | 2 | 3 | 5 | 10 | ✅ |

四件 link 全部通过 C2 量化阈值预审。**实际 STEP 出图后由 Layer A `assert_log.txt` 复核 grep 计数**(LF-MECH-7-A)。

---

## 8. 与上下游的对账

### 8.1 与 qdd-envelope.md

- 三关节 BoundingBox(§5)→ 本表 link 主梁让位规则(本文 §3.3 / §4.3 / §5.3 / §6.3)
- 法兰接口 6× M2 PCD 34(§2)→ 本表所有 link 法兰侧沉孔位置一致
- 抱箍 Φ45 + 0.10 mm(§6)→ 本表所有抱箍件统一尺寸

### 8.2 与 parts-candidates.md

- 紧固件 M2×6 / M3×16(§2)→ 本表 link 沉孔深度 / 螺纹通孔尺寸取自这两件
- 抱箍方案(§2.2)V1 攻牙 / V2 螺母 → 本表 §3 / §4 抱箍剖切线对应给出两案

### 8.3 与 leg-geometry.yaml v2.0

- L0 / L1 / L2 长度直接消费 spec(25 / 80 / 70)
- 走线槽要求 → 本表 §4.2 / §5.2 / §6.2 内侧 4×6 mm 槽
- 关节 clamp ±20° / ±30° / [5,88] → 本表 §4.3 服务环张角

---

## 9. 风格锚到位后的下一步(5/23 后)

1. user 在飞书贴参考图(Mini Cheetah / A1 / 自定义工业稿)→ small style_anchor.md
2. Dave 把本表 §5.4 / §6.4 V1/V2/V3 风格分支表填具体参数
3. Dave 用 build123d-cad multi-part-playbook Phase P2 出 3 件 × 3 变体 = 9 个 STEP
4. AI 自动比对 + Dave 自检 + user 圈选 → 进 Phase 3 装配

---

## 10. 风险

| ID | 风险 | 缓解 |
|---|---|---|
| **R-S1** | 风格锚迟迟不到 → 本表 V1/V2/V3 参数填不实 | 5/23 之后每天追小米一次;最坏 5/26 仍无锚 → 用 Mini Cheetah 公开渲染图作 fallback,user 同意后启动 |
| **R-S2** | C2 grep 计数过得了机器,过不了人眼审美 | Layer D(美学 gate)单独签字,与 C2 不重合;C2 是下限,不是上限 |
| **R-S3** | 35 mm femur 主梁段太短,Loft 三截面挤不开 | V3 加强分支允许 Loft 跨整条主梁(从根贴 hip 到末贴 knee),不局限 35 mm 段 |
| **R-S4** | 抱箍剖切线削弱主梁强度 | 抱箍剖切只在 link 与 QDD 抱箍交界段(25 ~ 30 mm),不进主梁;主梁实心 |

---

## 11. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-21 | v0.1 | 加急预备件首版。三 link(L0a/L0b/L1/L2)Loft/Spline/Fillet 几何手段地图,C2 计数预审全过(7/7/11/10);V1/V2/V3 风格分支表骨架到位,等 5/23 风格锚后填参数;不依赖最终风格,只锚定"哪个面用哪种几何手段"。 |
