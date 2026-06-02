# QDD 关节模组对外接口包络 — v0.1

**版本**: v0.1 — 2026-05-21(EOD 加急预备件,不依赖 5/23 风格锚)
**Owner**: mechanical (Dave)
**协签**: hardware (大法师) — 5/26 LF-MECH-design-1 截止前回签
**用途**: 冻结 QDD 模组对外几何接口,给 link 设计(LF-MECH-2v2/3v2/4v2)提供硬约束;让"凭空画"无处可逃。
**上游**:
- `/Users/liyijiang/work/build123d-parts-lib/build123d_parts_lib/parts/actuators/`(QDD 12 文件)
- `actuators/BOM.md`(模组目标参数)
- `actuators/PLAN.md`(关键尺寸)
- `actuators/assembly.py`(轴向堆叠真值)
- `mechanical/specs/leg-geometry.yaml v2.0`(三关节坐标 + clamp)
**下游**:
- `shared/parts-candidates.md`(复用清单消费本文)
- `shared/leg-link-surface-plan.md`(link 几何手段地图消费本文的安装面/通孔)
- LF-MECH-design-1 / LF-MECH-2v2/3v2/4v2 / LF-MECH-asm-v2 全部以本文为接口基准

---

## 0. 这份文档解决什么

`leg-mech-build-process.md` C1 硬约束:三关节必须 instance parts-lib QDD 模组,**不准自画电机座**。
但 Dave 要画的是 link(L0/L1/L2),link 跟 QDD 接口面是约束关系。本文把 QDD 对外接口尺寸全部硬冻结到工程图级别,link 设计阶段直接套用,不再凭空猜。

**本文不包含**:模组内部齿轮/磁铁/绕组(那些是 actuators 仓内部细节,不外露)。

---

## 1. 模组整体外形(envelope)

### 1.1 主体回转体

| 字段 | 值 | 来源 |
|---|---|---|
| 主壳体外径 | **Φ45 mm** | `BOM.md` 第 1 行 / `PLAN.md` `outer_dia=45.0` |
| 电机段最大外径 | **Φ47.5 mm**(外转子超出 Φ45 约 1.25 mm/侧) | `BOM.md` 关键参数表 / `housing_circular_spline.py` ≠ rotor_shell |
| 编码器后盖外径 | Φ30 mm | `encoder_cover.py:cover_od` |
| 模组目标重量(单个) | **≤ 120 g**(P1 完成后实测回填) | `BOM.md` 设计目标 |

**包络半径**:link 必须按 **Φ47.5 / 2 + 0.5 mm 装配间隙 = 半径 24.25 mm** 给 QDD 让位,**不是 Φ45/2**。

### 1.2 轴向堆叠(从输出端 z=-8 到电机端 z=+41)

来自 `actuators/assembly.py` 真实 Pos 链:

```
z = -8 ~  0    output_flange         8 mm   → 接 robot link 的输出法兰
z =  0 ~ 30    housing_circular_spline 30 mm → 主壳体 + 刚轮一体件
z = 30 ~ 35    motor_endcap_front     5 mm
z = 35 ~ 41    encoder_cover          6 mm
z = 41 ~       motor_controller       1.6 mm(贴在编码器盖外侧,可选)
─────────────────────────────────────────
机械总长(不含控制板)= 41 - (-8) = 49 mm
含控制板             = 50.6 mm
```

> **⚠️ 与 BOM "≤45 mm" 不一致**:`BOM.md` 写"轴向 ≤ 45 mm",`PLAN.md` 写 `axial_length=45.0`,但 `assembly.py` 真实堆叠是 49 mm(机械)。
> **裁定(本文,2026-05-21)**:link 设计按 **轴向 49 mm 让位**(保守值),5/26 LF-MECH-design-1 阶段 hardware 协签时确认是否打回 actuators 仓做轴向减薄。**不接受 45 mm 这个 BOM/PLAN 的过期数字**,assembly.py 是事实真值。

### 1.3 包络 BoundingBox

```
X:  ±23.75 mm   (由 motor 段 Φ47.5 决定)
Y:  ±23.75 mm
Z:  -8 ~ +41 mm (49 mm 总长)
体积(回转体): π × 23.75² × 49 ≈ 86,800 mm³ = 86.8 cm³
```

link 设计阶段,本 BoundingBox **整段不可侵占**(0 干涉硬约束)。

---

## 2. 对外接口 ① — 输出法兰(robot link 安装面)

输出端是 link **必须紧固到 QDD** 的接口面。来自 `output_flange.py` 真值:

| 字段 | 值 | 公差/状态 |
|---|---|---|
| 法兰外径 | **Φ40 mm** | `flange_od=40.0` |
| 法兰高度 | 8 mm | `flange_h=8.0` |
| 中心通孔 | **Φ12 mm**(贯通) | 7001C 角接触轴承内圈让位,link 不可堵此孔 |
| 螺纹圈数 | **6× M2** | `m2_count=6` |
| 螺纹孔位 | **PCD 34 mm,60° 均布,起始角 0°** | `m2_pcd=34.0` |
| 螺纹孔类型 | clearance Φ2.4(法兰侧)→ link 侧需 M2 内螺纹/热嵌螺母 | `m2_clear_d=2.4` |
| 倒角 | 中心孔 / 外圆两端 C0.5 | `chamfer length=0.5` |
| 安装方向 | 法兰 z=-8 朝外(远离模组) | assembly Pos(0,0,-8) |

### 2.1 link 侧反向接口要求(硬约束)

任何接 QDD 输出端的 link 必须满足:
1. 安装面投影 Φ ≥ 40 mm(覆盖法兰外径)
2. 6 个 **M2 沉孔/热嵌孔位** 与法兰 PCD 34 mm 严格对齐(0° / 60° / 120° / 180° / 240° / 300°)
3. 中心 Φ12 mm 凹腔深 ≥ 2 mm,避让法兰中心孔台阶
4. 与法兰贴合面平面度 ≤ 0.05 mm(7075 CNC 默认可达)
5. 法兰与 link 接合后**禁止**在 PCD 34 圆周外切倒角伤及螺纹

---

## 3. 对外接口 ② — 主壳体电机端(parent link / 底盘安装面)

模组安装到 parent 一侧通过 **housing 顶面 z=30 平面**(motor_endcap_front 之前)。来自 `housing_circular_spline.py`:

| 字段 | 值 | 状态 |
|---|---|---|
| 顶面外径 | **Φ45 mm**(主壳体外径) | `housing_od=45.0` |
| 顶面 M3 热嵌孔 | **4× M3** | `m3_count=4` |
| M3 孔位 | **PCD 39 mm,90° 均布** | `m3_pcd=39.0` |
| M3 孔类型 | 热嵌螺母盲孔(housing 内嵌 M3 铜螺母) | `m3_insert_d=4.6` `m3_depth=5.5` |
| 现实接合 | 这 4 个孔是 motor_endcap_front → housing,**不是直接对外** | ⚠️ 见下 |

### 3.1 ⚠️ 关键裁定:parent link 安装面

**问题**:housing 顶面 4× M3 PCD 39 是**模组内部** motor_endcap_front 与 housing 的连接孔,不是给 parent link 用的。
**裁定**(2026-05-21):parent link 安装到模组的几何接口实际只有 **输出法兰(§2)那一面**。如果 parent 也要紧固模组(双端固定),需要在 housing 侧外圆开夹具槽 / 抱箍,**或** 在 LF-MECH-design-1 阶段委托 actuators 仓加一组 4× M2 顶面对外接口(由 hardware 协签后开 PR 到 parts-lib)。

**对应到三关节**:
- hip_abduction:bracket(parent)→ abductor(child)。bracket 侧用**抱箍夹住模组主壳体外圆 Φ45**(类比 Mini Cheetah 抱箍式)
- hip_pitch:abductor(parent)→ femur(child)。同上,abductor 抱箍夹 Φ45
- knee:femur(parent)→ tibia(child)。同上,femur 抱箍夹 Φ45

**所有 link 在 parent 侧设计 = Φ45 内圆 + 抱箍螺栓夹紧结构**。这是 link 设计的一条强约束,直接进 §5 leg-link-surface-plan.md。

---

## 4. 对外接口 ③ — 编码器后盖(传感器线接出)

| 字段 | 值 | 状态 |
|---|---|---|
| 后盖外径 | Φ30 mm | `encoder_cover.py:cover_od` |
| 后盖高度 | 6 mm | `cover_h=6.0` |
| 内嵌后轴承座 | Φ8 H7 × 3 mm 深 | `bearing_seat_d=8` |
| AS5047P PCB 安装孔 | 3× M2 clearance Φ2.4,PCD 16 mm,120° 均布 | 不对外 |
| 对外裸露 | 后盖外圆 Φ30 + AS5047P SPI 线接出 | FFC/JST-SH 走线 |

### 4.1 link 侧反向接口要求

parent link 必须:
1. 在抱箍后侧留出 Φ30 圆形让位 + 至少 8 mm 后向空间(给 PCB + 接插件)
2. 走线槽对齐编码器 SPI 出线方向(默认 +Y 或 -Y,本文不限定;LF-HW-4 双 FFC 互连图给最终)
3. 编码器后盖**不承力**,parent link 不允许压在后盖上

---

## 5. 三关节 QDD 安装包络(BoundingBox 落到 leg-geometry.yaml 坐标系)

> 坐标系沿用 `leg-geometry.yaml`:hip pivot 原点,+X 前 / +Y 下 / +Z 右。
> 每关节给"模组本体可侵占的最小有效空间",link 设计避让此盒,**留 0.5 mm 装配间隙**。

### 5.1 关节 J1 — hip_abduction(bracket → abductor)

- **关节轴**:[1, 0, 0](绕 +X 旋转)
- **QDD 输出轴方向**:沿 +X(模组 z 轴贴在 leg coord +X 上)
- **模组 z 轴 → leg X 轴 映射**:模组 z=-8(法兰外)对应 leg x=+24.25(模组朝外,abductor 在 +Z 侧伸出)
- **包络盒**(模组本体占用,leg 坐标系):

| 维度 | 范围(mm) | 说明 |
|---|---|---|
| X | -24.75 ~ +24.25 | 模组轴向(z=-8→z=+41 → leg x:法兰外侧 +24.25 → 编码器后侧 -24.75) |
| Y | -24.25 ~ +24.25 | 回转体半径 23.75 + 0.5 装配间隙 |
| Z | -24.25 ~ +24.25 | 同上 |

> abductor 抱箍 link 的**起点**:leg z=+24.25(模组外圆切线右侧),长度 25 mm 沿 +Z 延伸到 hip_pitch 模组安装中心。

### 5.2 关节 J2 — hip_pitch(abductor → femur)

- **关节轴**:[0, 0, 1](绕 +Z 旋转)
- **QDD 输出轴方向**:沿 +Z(模组 z 轴贴在 leg Z 轴上)
- **模组 z=-8 朝向**:沿 +Z(指向 abductor),即模组主体在 z=-8 ~ z=+41 跨度内
- **空间冲突警告**:hip_pitch 与 hip_abduction 在 `leg-geometry.yaml` 中 `pivot_xyz_mm` **共原点 [0,0,0]**(球关节式串联),两 QDD 模组**不可能真共原点**。
- **本文裁定**:hip_pitch 模组中心实际位于 leg z = +25 mm 处(abductor link 长度 = 25),不是 0。abductor link 25 mm 全部用于"把 hip_pitch 模组架在 hip_abduction 模组旁边"。**spec 中 pivot 共原点是 IK 几何抽象,不是物理位置**。
- **包络盒**(leg 坐标系,模组中心在 z=+25):

| 维度 | 范围(mm) | 说明 |
|---|---|---|
| X | -24.25 ~ +24.25 | 矢状面回转体半径 |
| Y | -24.25 ~ +24.25 | 同上 |
| Z | +0.75 ~ +49.75 | 模组沿 +Z 跨度(z=-8 ~ z=+41 加 +25 偏移) |

### 5.3 关节 J3 — knee(femur → tibia)

- **关节轴**:[0, 0, 1](与 hip_pitch 共轴向)
- **关节 pivot**:`leg-geometry.yaml` `joints.knee.pivot_xyz_mm: [80, 0, 0]`(femur 末端)
- **QDD 输出轴方向**:沿 +Z(同 hip_pitch)
- **包络盒**(leg 坐标系,模组中心在 (x=80, z=+25)):

| 维度 | 范围(mm) | 说明 |
|---|---|---|
| X | +55.75 ~ +104.25 | x=80 ± 24.25 |
| Y | -24.25 ~ +24.25 | 同 hip_pitch |
| Z | +0.75 ~ +49.75 | 沿 +Z 跨度,与 hip_pitch 模组在 +Z 方向并排不重叠 |

> **knee QDD 模组与 hip_pitch QDD 模组的 Z 位置**:本文先假定两者在 +Z 方向并排同侧。具体是否需要在 femur 上做 Z 错位避让(knee 模组贴 femur 内侧 vs 外侧)留给 LF-MECH-design-1 阶段 + 后续 LF-MECH-2v2 femur 设计决定。

### 5.4 三关节模组合计占用

```
J1 hip_abduction:  约 86.8 cm³ + 周围 Φ50 圆柱 = ~96 cm³
J2 hip_pitch:      同上 ~96 cm³(z+25 偏移)
J3 knee:           同上 ~96 cm³(x+80, z+25 偏移)
─────────────────────────────────
合计:约 290 cm³(三模组本体)+ 抱箍/连接结构
```

---

## 6. 同轴度 / 公差摘要(给 link 工艺图)

| 接口 | 公差 | 来源 |
|---|---|---|
| 法兰 Φ40 外圆 vs link 安装面 | 同轴度 ≤ **0.05 mm** | 7075 CNC 默认精度 |
| 法兰 6× M2 PCD 34 vs link 沉孔 | 位置度 ≤ **±0.10 mm** | M2 螺纹本身有 ±0.2 间隙,公差锁紧到这级足够 |
| 抱箍 Φ45 vs 模组主壳体 | 间隙 **+0.05 ~ +0.15 mm**(过渡配合) | 装配/拆模考虑,过盈难拆易裂 |
| AS5047P 磁铁压入孔 vs 关节旋转中心 | 同轴度 ≤ **0.25 mm** | `leg-geometry.yaml feedback.magnet_seat`(已 spec) |
| Φ12 中心通孔 vs 法兰外圆 | 同轴度 ≤ **0.05 mm**(actuators 仓内部) | 不影响 link 侧 |

---

## 7. 与 leg-geometry.yaml v2.0 的对账

| 字段 | spec 值 | QDD 实测 | 一致? |
|---|---|---|---|
| L0 (hip_abductor 长度) | 25 mm | QDD Φ45 ⇒ 抱箍中心间距至少 25 mm,**刚好** | ✅(贴线,无余量) |
| L1 (femur 长度) | 80 mm | hip_pitch 中心 → knee 中心 80 mm,knee QDD Φ45 占 22.5 mm 半径,femur 主梁可用长度 ≈ 35 mm | ✅(主梁短,曲面要在主梁段集中) |
| L2 (tibia 长度) | 70 mm | knee 中心 → 足端 70 mm,knee QDD 占 22.5 半径,tibia 主梁可用 ≈ 47 mm | ✅ |
| 法兰 ⌀6 H7 磁铁压入孔 | spec 在 abductor/femur/tibia 根部 | **QDD 输出法兰中心是 Φ12 通孔**,不是 ⌀6 磁铁孔 | ❌ **冲突** |

### 7.1 ⚠️ 关键冲突:磁铁压入孔位置

**冲突点**:`leg-geometry.yaml` 写 "AS5047P 磁铁 ⌀6 H7 压入孔在关节末端 abductor/femur/tibia 根部",但 QDD 模组**自带编码器**(`encoder_cover.py` + `encoder_pcb_d=20` + `encoder_mag_d=6` 在转子轴端).

**两种解读**:
- **A** spec 沿用 v1 PETG 方案,关节末端用独立 AS5047P + 磁铁(不用 QDD 自带编码器)→ 浪费,且与 C1 "用 QDD 模组" 强约束冲突
- **B** 用 QDD 自带编码器,spec 中"磁铁压入孔"字段实际指向 QDD `rotor_shaft` 末端的 M3 螺纹/⌀6 磁铁定位(已是 QDD 内部完成)

**本文裁定**(2026-05-21):走 **B**。`leg-geometry.yaml` `feedback.magnet_seat` 在 v2.0 阶段要更新为"QDD 模组自带 AS5047P,关节末端 link 侧无需再开磁铁压入孔"。本条**写入 LF-MECH-design-1 协签时由 Dave + hardware 同步给 PM**,可能需要发 ECO-002。

---

## 8. 对应到 BOM 的 part_id(给 §parts-candidates.md 引用)

| 接口对象 | parts-lib path | 实例化方式 |
|---|---|---|
| 整模组装配 | `build123d_parts_lib.parts.actuators.assembly` | `import_step("cache/qdd_module.step")` 或重新加载子件 |
| 输出法兰 | `parts.actuators.output_flange.make_output_flange()` | `import_step("cache/output_flange.step")` |
| 主壳体 | `parts.actuators.housing_circular_spline.make_housing_circular_spline()` | `import_step("cache/housing_circular_spline.step")` |
| 电机端盖 | `parts.actuators.motor_endcap_front.make_motor_endcap_front()` | `import_step("cache/motor_endcap_front.step")` |
| 编码器后盖 | `parts.actuators.encoder_cover.make_encoder_cover()` | `import_step("cache/encoder_cover.step")` |

> Phase 1 落地(LF-MECH-design-1)时,Dave 写一份 `actuators_instance.py`,从这 5 个之一(优先用 assembly)实例化 3 套 QDD,定位到三关节坐标。

---

## 9. 不确定项(留 LF-MECH-design-1 阶段消化)

1. **assembly 真实长度 49 mm vs BOM/PLAN 45 mm**:谁对?是否要 Push parts-lib 改 BOM 文档,或反向把 link 设计按 49 mm 走。Dave 倾向后者(assembly 是事实)。
2. **parent link 紧固到模组**:抱箍 vs 在 housing 顶面对外开 4× M2(需要 PR 到 parts-lib)。Dave 倾向抱箍(零侵入性)。
3. **knee 模组与 hip_pitch 模组在 Z 方向是否同侧**:影响 femur 内/外侧 Z 错位。Phase 0 风格锚到位后再决定。
4. **磁铁压入孔字段**(§7.1):是否走 ECO-002 删除 spec 里的磁铁孔字段。

四项**今天 EOD 前不裁定**,只列出来,5/26 LF-MECH-design-1 截止前清完。

---

## 10. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-21 | v0.1 | 加急预备件首版。从 actuators 仓 12 文件 + assembly.py 萃取对外接口尺寸,给三关节 BoundingBox,标记 4 项待裁定。本文不涉及 link 内部曲面工艺(见 leg-link-surface-plan.md)和复用清单(见 parts-candidates.md)。 |
