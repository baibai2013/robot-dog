# LF-ALGO-2 — 左前腿 v2 单腿 URDF(3-DOF)

**产物**:`domains/simulation/models/leg_left_v2.urdf`
**真值来源**:`domains/mechanical/specs/leg-geometry.yaml` **v2.1(frozen, 2026-05-26)**
**交付日**:2026-06-02 · **owner**:simulation(喵喵球)

## 这是什么

左前腿 v2 原型的 3-DOF URDF:`hip_abduction → hip_pitch → knee`,供 PyBullet
工作空间扫描、IK 验证、后续扭矩 profiling 使用。`hip_bracket` 经 `fixed` 关节
钉在 `world`,单腿台架构型。

| 关节 | 父→子 | 轴 | clamp(电机角) | URDF limit(rad) |
|---|---|---|---|---|
| hip_abduction | hip_bracket→hip_abductor | +X `[1,0,0]` | ±20° | [-0.3491, 0.3491] |
| hip_pitch | hip_abductor→femur | +Z `[0,0,1]` | ±30° | [-0.5236, 0.5236] |
| knee | femur→tibia | +Z `[0,0,1]` | [5°, 88°] | [0.0873, 1.5359] |

连杆长度 L1(femur)=80 mm,L2(tibia)=70 mm,L0(abductor 臂)=25 mm。
质量(wall_3mm baseline):bracket 22 + abductor 36 + femur 55 + tibia 37 = **150 g**。

## 怎么跑

```bash
python3 build_leg_urdf.py       # 重新生成 URDF(确定性,改 spec 后重跑)
python3 fk_selfcheck.py         # 纯 stdlib 运动学自检 + 工作空间扫描
```

## 已验证(verification before completion)

- stdlib XML 解析 + PyBullet `loadURDF` 均通过;4 关节(1 fixed + 3 revolute),
  limit 与总质量 150 g 与 spec 对齐。
- FK 自检全 PASS:
  - zero 位足端 = (0, 150, 0) mm —— 与 spec `zero_position`(femur/tibia 沿 +Y)一致。
  - 三关节符号约定与 spec `angle_sign_convention` 一致(pitch+ 向后、knee+ 后折、abd+ 外展 +Z)。

## 坐标系与帧约定

腿坐标系:+X 前 / +Y 重力向下 / +Z 右(沿用 spec)。
本 URDF 让每个 link 帧与腿坐标系轴向对齐(不旋转),link 沿 +Y 向下延伸。
spec 的 `com_offset` 写在"link 本地系(+X = 连杆方向)";因 zero 位 femur/tibia
都指向 +Y,等价映射为本帧的 +Y 分量(`[40,0,0]→[0,40,0]` 等),已在
`build_leg_urdf.py` 注释逐条标注。`hip_abduction` 与 `hip_pitch` 共原点
(spec `pivot_xyz_mm [0,0,0]`,球关节式串联),abductor 25 mm 臂长只贡献惯量、
不进 IK 主链。

## ⚠️ 给 mechanical 的回报:spec workspace.bbox_mm 三处偏差

`leg-geometry.yaml` 的 `workspace.reachable_region_xy.bbox_mm` 自带说明"仅作
IK 预筛,精确点云由 LF-ALGO-2 URDF 扫描生成"。本次扫描(clamp 内步长 1°)
给出真实可达 bbox,与预筛值对比:

| 字段 | spec 预筛 | URDF 扫描 | 说明 |
|---|---|---|---|
| x_max | 130 | **69.6** | 130 mm 对 150 mm 腿在 ±30° pitch 下**几何不可能**(最大水平投影 ≈150·sin30 ≈ 75 mm)。疑似笔误或 3-DOF 前的旧估值。 |
| x_min | -75 | **-110** | 后摆 + 折膝(pitch+30°,knee 88°)可达更负 x,实际工作空间比预筛更大。 |
| y_min | 55 | **36.4** | 同上,折膝抬足端更高。 |

y_max(149.86 vs 149)与冠状面 z 摆幅(±51 mm @ 站立)与 spec 自洽。
**建议**:mechanical 复核并更新 `workspace.bbox_mm`,或确认 pitch 范围是否
应放大。不影响本 URDF —— 连杆长度/轴/限位均严格照 spec,可达区是下游计算产物。

## 已解决的历史不一致

spec `known_inconsistencies[0]`:`leg-inertia-baseline` 早期用 L2=90 mm(PLA 草案残留)。
本 URDF 取 spec 值 **L2=70 mm**,该不一致在此重跑中已对齐。

## 已知近似 / refine 路径

- **惯量**:当前用 spec 截面尺寸做 box 近似(质量来自 build123d 实体,可信;
  但 spec 未发布惯量张量)。精确张量可从 STEP 用 build123d
  `Solid.matrix_of_inertia` 回填(二轮 dynamics 精修)。
- **effort/velocity**:占位值 effort=3.0 Nm、vel=20 rad/s。BLDC FOC 型号待
  LF-HW-3 选型;真实扭矩需求由本 URDF 跑步态扭矩扫描后回填(spec 约定)。
- **质量梯度**:默认 wall_3mm(128 g 活动质量)。若 PM 决策走二轮减重或
  接受 wall_2mm @ 109 g,改 `build_leg_urdf.py` 的 `LINKS[*].mass_g` 重生成即可。
