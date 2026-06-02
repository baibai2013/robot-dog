# Leg Geometry Spec — 字段说明 & 测量来源

**Spec 文件**: [`domains/mechanical/specs/leg-geometry.yaml`](../../specs/leg-geometry.yaml)
**版本**: v2.1 · 2026-05-26 · `frozen`(README 同步日 2026-06-02)
**所有人**: mechanical (Dave)
**适用范围**: 左前腿 3-DOF (v2 单腿原型)。整机 4 腿设计走 [`M1-rear-leg-design`](../M1-rear-leg-design/README.md) 翻装方案,共用本 spec。

本 README 解释 spec 文件每个字段的含义、单位、测量/计算来源,供下游(firmware / simulation / integration / hardware)在读取 YAML 前快速对齐语义。

> ⚠ v1.0 → v2.0 是大版本升级:DOF 2 → 3 / 舵机 → BLDC FOC / PETG → 7075-T6 / 单 PWM → 双 FFC + AS5047P。本 README 已重写到 v2.1 全量,旧 v1.0 文档作废。

---

## 0. 坐标系一图流(3-DOF 矢状面 + 冠状面)

```
矢状面(XY 平面)— hip_pitch + knee 在此运动:
        +X (forward)
         ↑
         │
         │   ╭─── hip pivot (origin)
         ●───┴────────── hip_bracket (anchor)
         │ θ_pitch                    abductor 沿 +Z 走 25mm 后才到 hip_pitch 旋转中心
         │   \                        (球关节式 — abduction/pitch 旋转中心共点 [0,0,0])
         │    \  femur (L1 = 80mm)
         │     \
         │      ● knee pivot (xyz = [80,0,0])
         │     / θ_knee
         │    /
         │   /  tibia (L2 = 70mm)
         │  /
         ● foot tip
         ↓
        +Y (down, gravity)

冠状面(YZ 平面)— hip_abduction 在此运动:
        +Z (lateral right) ─→
         │
         ● hip pivot
         │\
         │ \ θ_abduction (绕 +X)
         │  ●  abductor 臂端(L0 = 25mm)
         │  │
         │  ●  hip_pitch 旋转中心(球关节式与 abduction 共原点)
         │  │
         │  ↓ femur 在矢状面摆动
         ↓
        +Y (down)
```

- **原点** = hip_abduction 与 hip_pitch 共用旋转中心(球关节式串联,3-DOF 拓扑同 Mini Cheetah / Unitree A1)
- **+X** = 机器狗前进方向(也是 abduction 旋转轴)
- **+Y** = 重力方向(向下)
- **+Z** = 右侧(也是 hip_pitch 与 knee 共用的旋转轴,2 个轴向 [0,0,1])
- 所有足端目标点 `(x, y, z)` 都在腿局部坐标系内表示

---

## 1. 顶层元数据字段

| 字段 | 含义 | 当前值(v2.1) |
|---|---|---|
| `schema_version` | YAML 结构 schema 版本,下游解析器按此判断兼容性 | `"2.0"` |
| `spec_id` | 唯一 spec 标识符,跨域引用用 | `leg-geometry` |
| `spec_version` | 业务语义版本,数据变更升 minor,字段重排升 major | `v2.1` |
| `spec_date` | 冻结日期 | `2026-05-26` |
| `owner` | 维护者(出问题找谁) | `mechanical (Dave)` |
| `applies_to` | 适用对象 | `leg_left_front` (整机其余 3 腿走 [`M1-rear-leg-design`](../M1-rear-leg-design/README.md) 翻装) |
| `status` | `draft` / `frozen` / `deprecated` | `frozen`,改动走 ECO |
| `dof_per_leg` | 自由度数(v1=2,v2=3) | `3` |
| `dof_breakdown` | 三 DOF 名字 | `hip_abduction, hip_pitch, knee` |
| `units` | 全文单位约定 | `mm / deg / g` |

---

## 2. `links` — 连杆参数(4 个 link)

每个 link 的字段:

| 字段 | 含义 | 测量方式 |
|---|---|---|
| `role` | 角色:`anchor`(底盘锚点)/`abduction_arm`/`thigh`/`shank` | 设计语义 |
| `length_mm` | 该 link 上下游两个旋转轴心间距;`anchor` 为 0 | CAD 实测 + 固件硬编码反查 |
| `mass_g` | 实物/CAD 计算质量(7075-T6 件给 mass_g_by_wall 三梯度) | build123d 计算 + 打印件称重 |
| `material` | 当前材料 | `PETG`(bracket v2 阶段)/ `7075-T6 CNC`(其余 3 件) |
| `com_offset_mm` | 质心相对该 link 起点的位置 (XYZ) | build123d 计算 |
| `cad_part` | 主 STEP 路径 | `parts/<name>_v2.step` |
| `cad_part_variants` | 三梯度壁厚 STEP(femur/tibia 才有) | `_v2_w2.step` / `_w3.step` / `_w4.step` |
| `cad_part_v1` | 历史 v1 STEP 参考 | `parts/<name>.step`(PETG/PWM 时代) |

### 关键数字解读

| Link | length_mm | mass_g (默认) | 备注 |
|---|---|---|---|
| `hip_bracket` | 0 | 22 (PETG) | 锚点件,旋转副在它上;v2 仍 PETG 单腿原型阶段,v3 整机再上铝 |
| `hip_abductor` | **25 (L0)** | 36 (7075-T6) | **v2 新增**;abduction 旋转中心 → pitch 旋转中心,留 AS5047P 磁铁压入孔 |
| `femur` | **80 (L1)** | 55 (wall_3mm) | mass_g_by_wall: 44/55/65 g (build123d 计算,壁厚 2/3/4 mm) |
| `tibia` | **70 (L2)** | 37 (wall_3mm) | mass_g_by_wall: 29/37/43 g |

**测量来源**:
- L1=80, L2=70 取自现役固件 `domains/firmware/algo/ik_2dof.py:15-16`,CAD 复测一致
- L0=25 是 v2 新增,由 LF-MECH-2/3 hip_abductor v2 出图 + AS5047P ⌀6 磁铁孔 + 5mm 干涉余量 联合定下
- mass_g_by_wall 从 build123d 模型直接 `.volume * density` 计算(7075-T6 ρ=2.81 g/cm³)

### v2 单腿活动质量盘点

```
wall_2mm: abductor 36 + femur 44 + tibia 29 = 109 g  ← 超 70g 目标 55%
wall_3mm: abductor 36 + femur 55 + tibia 37 = 128 g  ← v2 baseline,超 70g 目标 83%
wall_4mm: abductor 36 + femur 65 + tibia 43 = 144 g  ← 超 70g 目标 106%
```

> SF_yield 当前 240–490× 严重过剩,Dave 已发飞书告知 PM,等决策是否启动二轮减重(预计 -40% 质量, SF 仍可保 50× 以上)。

---

## 3. `joints` — 关节定义(3 个旋转副 + 共用 joint_module_v4 物理模组)

每个关节含:

| 字段 | 含义 | 解读 |
|---|---|---|
| `type` | 仅 `revolute` | URDF 直翻 |
| `parent_link` / `child_link` | 运动学父子关系 | 决定 FK 链顺序 |
| `axis` | 旋转轴(单位向量,腿坐标系下) | abd=`[1,0,0]`,pitch/knee=`[0,0,1]` |
| `pivot_xyz_mm` | 旋转中心在腿坐标系下的位置 | abd/pitch 共原点 `[0,0,0]`,knee `[80,0,0]` |
| `cad_module` | 物理三件套(stator+rotor+磁铁座) | 全部 `joint_module_v4` |
| `actuator` | BLDC 型号(具体 hardware LF-HW-3 出) | `bldc_hip_abd` / `bldc_hip_pitch` / `bldc_knee` |
| `transmission` | 减速方式 | 全部 `direct`(FOC 直驱,无减速器) |
| `backlash_deg` | 实测齿隙;FOC 直驱无齿隙,此值给 IK 容差预留 | `0.1` |
| `zero_position` | motor 0° 对应的几何姿态 | 给固件做单位换算用 |
| `angle_sign_convention` | motor 增加方向对应的几何旋转方向 | 防止 IK 接错符号 |
| `feedback.sensor` | 关节角反馈传感器 | `AS5047P`(DEC-02) |
| `feedback.magnet_seat` | AS5047P ⌀6 H7 磁铁压入孔位置 | rotor 轴尾,同轴度 ≤0.25mm,深 2.5mm |
| `legacy_v1` | v1 mg996r 舵机时代的角度系(参考) | hip [60,120] / knee [0,90] |

### `joint_module_cad` 顶层共享模组

v2.1 把 v1.0 的 qdd_module_v3 单实体 placeholder 升级为 **joint_module_v4**(stator/rotor 拆分):

| 字段 | 值 | 说明 |
|---|---|---|
| `shared_module` | `joint_module_v4` | 三关节共用同一物理模组 |
| `shared_step` | `parts/joint_module_v4.step` | 整体 STEP(交付件) |
| `stator_step` / `rotor_step` | `..._stator.step` / `..._rotor.step` | URDF link 切分的依据 |
| `envelope` | `Φ45 × 44 mm` | 占位包络,装配/线缆设计参考 |
| `stator_to_parent` | `4× M3 径向攻丝(harmonic 外壳 Φ45 BCD,depth 6mm)` | 接 parent_link |
| `rotor_to_child` | `4× M3 通孔(法兰顶面 Φ28 BCD)` | 接 child_link |
| `magnet_seat` | `rotor 轴尾端面 ⌀6 H7 × 2.5mm` | 与 stator encoder PCB 正对 |

详细出图与 sweep 渲染见 [`output/LF-MECH-joint-v4/`](../LF-MECH-joint-v4/)。

### 关键约定

- **abduction 零位 = motor 0°**: abductor 沿 +Z(冠状面中位),femur 在矢状面内
- **hip_pitch 零位 = motor 0°**: femur 沿 +Y(竖直向下,站立中位)。**v2 改电机角系 ±符号,v1 舵机 90° 对应的 motor 0°**
- **knee 零位 = motor 0°**: tibia 与 femur 共线、膝盖完全打直。**这是几何奇异点**,clamp 下限 = 5° 远离
- abduction 与 pitch **共原点 `[0,0,0]`**(球关节式串联),不是俩独立 pivot;abduction 臂长 25 mm 不进入 IK 主链,只贡献 abductor 自身惯量

### v1 → v2 角度系迁移(给 firmware 重映射用)

| 关节 | v1 (mg996r 舵机) | v2 (BLDC FOC) | 重映射 |
|---|---|---|---|
| hip_pitch | 0–180°,中位 90 | ±符号,中位 0° | `motor_v2 = servo_v1 - 90` |
| knee | 0–180°,中位 0 | 与 v1 一致(0° = 共线) | 无需重映射 |
| hip_abduction | — | ±符号,中位 0° | v2 新增 |

---

## 4. `joint_clamps` — 角度限位(含 5° 安全余量)

| 字段 | 含义 |
|---|---|
| `mechanical_limit_deg` / `_motor` | 物理硬限位,真正打死的角度 |
| `clamp_deg` / `_motor` | 软件强制限位,从硬限位向内收 ≥ 5° 安全余量。**下游直接用这一对值** |
| `safety_margin_deg` | 名义余量(实际 hip_pitch=5°,knee 下限=5° / 上限=7°,见 `rationale`) |
| `rationale` | 边界值的物理理由 |
| `legacy_v1_servo_clamp_deg` | v1 舵机角系参考(只在 hip_pitch 上有) |

### 三关节 clamp 总览

| 关节 | mechanical_limit | clamp(下游用) | rationale 摘要 |
|---|---|---|---|
| `hip_abduction` | ±25° | **±20°** | 再大 abductor 撞 bracket 边沿;留 5° 给定位误差 + 装配公差 |
| `hip_pitch` | motor ±35° | motor **±30°** | femur 撞 hip_bracket 前/后壁;v1 舵机 [60,120] 等价 |
| `knee` | [0, 95]° | **[5, 88]°** | 下限 5° 离开几何奇异;上限 88° = tibia 撞 femur 凸缘前 7° |

### 为什么要余量

1. **AS5047P 定位误差**: ±0.7° (14-bit 分辨率) — v1 MG996R 死区 ±1° 已收紧
2. **装配公差**: 7075 CNC 件 ±0.05mm + 3D 打印 bracket ±0.5° 累积可达 ±2°
3. **奇异点远离**: knee 在 0° 附近雅可比退化,5° 余量保 IK 数值稳定
4. **干涉裕度**: knee 上限离物理干涉留 7°,容纳形变 + 装配偏差

### 与现役固件的 diff

| 关节 | firmware v1 `leg_pwm.c` | 本 spec v2.1 `clamp_deg` | 处理 |
|---|---|---|---|
| hip_pitch | 舵机 [60, 120] | motor [-30, +30] | v2 启动 leg_foc.c + ik_3dof.py 时直接重映射,不动 v1 leg_pwm.c |
| knee | [0, 90] | [5, 88] | v2 ik_3dof.py 用本 spec 值,v1 leg_pwm.c 保持 |
| hip_abduction | 不存在 | [-20, +20] | v2 新增,固件 LF-FW-1 加 |

---

## 5. `workspace` — 工作空间

### 5.1 几何裸边界(忽略关节限位,只看连杆长度)

- `geometric_outer_radius_mm = L1 + L2 = 150`(双关节同向打满,膝盖完全打直)
- `geometric_inner_radius_mm = |L1 - L2| = 10`(膝盖完全反折,理论最近)

### 5.2 矢状面有效边界(加 clamp,与 v1 一致 — 主链未变)

由余弦定理算 hip pivot 到足端距离 `d`:

```
d² = L1² + L2² − 2·L1·L2·cos(knee_inner)
knee_inner = 180° − knee_motor    (v2 knee_motor 等价 v1 knee_servo)
knee_motor ∈ [5°, 88°]  →  knee_inner ∈ [92°, 175°]
```

- `effective_outer_radius_mm = 149.4` (knee=5°,接近全伸直)
- `effective_inner_radius_mm = 108.7` (knee=88°,折到极限) — 远大于 `|L1−L2|`

### 5.3 `reachable_region_xy.bbox_mm` — 矢状面 AABB(v2 改电机角系)

通过扫描 `hip_pitch ∈ [-30,+30] × knee ∈ [5,88]`、步长 1° 的足端 (x,y) 凸包外接盒:

| 边 | 值 | 出现条件 |
|---|---|---|
| `x_min: -75` | hip_pitch=+30°(后摆), knee=5° | femur 后摆 + 近全伸直 |
| `x_max: 130` | hip_pitch=-30°(前摆), knee=5° | femur 前摆 + 近全伸直 |
| `y_min: 55`  | hip_pitch=0°, knee=88° | 竖直折叠到极限,足端最高 |
| `y_max: 149` | hip_pitch=0°, knee=5°  | 竖直近全伸直,足端最低 |

bbox 给 IK 做**快速预筛**;精确可达点云交给 simulation 域用本 spec 跑扫描后产出。

### 5.4 `reachable_region_yz` — 冠状面 AABB(v2 新增)

abduction 摆幅 ±20° 在站立姿态(foot_y=130 mm)下足端偏移:

| 边 | 值 | 计算 |
|---|---|---|
| `z_min: -44.5` | abduction=-20° | `130 × sin(-20°) ≈ -44.5` |
| `z_max:  44.5` | abduction=+20° | `130 × sin(+20°) ≈ +44.5` |
| `y_lift_max: 8` | abduction=±20° | `(1 - cos(20°)) × 130 ≈ 8` |

> abduction 不进矢状面 IK 主链:simulation 把它作为外层关节,先做 abduction → 再做 pitch+knee 平面 IK。

### 5.5 `singularity_cutoff` — 奇异/干涉点提前截断表

4 类截断,任一触发即返回错误:

- **`full_extension`**: knee_motor ≤ 5°,雅可比退化
- **`full_fold`**: knee_motor ≥ 88°,tibia 撞 femur 凸缘
- **`hip_pitch_endstop`**: hip_pitch_motor 超 ±30°,femur 撞 bracket
- **`hip_abduction_endstop`**(v2 新增): abduction_motor 超 ±20°,abductor 撞 bracket 内/外侧壁

---

## 6. `cable_routing` — 线缆走向约束(v2 改双 FFC 架构,DEC-03)

v1 的 3 路独立线(hip_servo / knee_servo / imu)被 v2 的两条 FFC 替代:

| FFC | 起点 | 终点 | 信号 | 关键约束 |
|---|---|---|---|---|
| `power_ffc` | body-side 12-in-1 driver UVW × 3 | abd/pitch/knee 三相绕组 | 9 信号 + 屏蔽 (Molex 0.5mm 10P) | bend_radius ≥ 8 mm,3 处旋转轴服务环 |
| `signal_ffc` | body-side 主控 SPI bus + LDO_3V3_ENC | AS5047P × 3 (磁铁座旁) | 8 信号 + 屏蔽 (JST-SH 8P 兼容) | bend_radius ≥ 5 mm,与 power 中间夹 GND |
| `imu_cable`(留 v1) | MPU6050 (femur 中段) | 主控 I2C | 4 线 | v2 是否保留待 LF-HW-2 决策 |

### 服务环(跨关节冗余)

每条 FFC 在 3 个旋转轴附近做服务环,直径覆盖该关节摆幅:

| 关节 | 服务环直径 | 摆幅 |
|---|---|---|
| `hip_abduction` | ≥ 25 mm | ±20° |
| `hip_pitch` | ≥ 25 mm | ±30° |
| `knee` | ≥ 20 mm | [5, 88]° |

### 字段含义

- `path`: 走线路径分步描述(给装配工 + CAD 走线槽设计)
- `forbidden_zones`: 禁区(走这里会被反复磨/挤;典型: 摆动外缘)
- `bend_radius_min_mm`: 最小弯折半径,小于此值会损伤线芯
- `service_loops_required`: 需要服务环的关节列表

**设计原理**: 线缆走旋转轴附近,弧长变化最小;走外缘则 R·θ 拉伸大。失效模式是焊点疲劳脱焊,不是线芯断裂。Power 与 Signal **物理分层**(电源底层、信号顶层、中间 GND)避免 BLDC PWM 串扰 SPI。

---

## 7. 测量来源(`sources`)与冲突裁定(`known_inconsistencies`)

### 测量来源链

- **连杆长度**: 现役 v1 firmware IK 硬编码 (L1=80, L2=70) → CAD 复测 → 本 spec 沿用
- **L0=25**: Dave v2 估算,LF-MECH-4 hip_bracket_v2 出图后回填实测
- **关节限位**:
  - hip_pitch motor ±30° 重映射 v1 舵机 [60, 120]
  - knee [5, 88] 沿用 v1 收紧值
  - hip_abduction ±20° 是 Dave 给 PM 的建议值(plan-leg-lf-v2.md)
- **质量**: build123d 模型 .volume * density 计算(7075-T6 ρ=2.81 g/cm³),v2 单腿打样回件后实测覆盖
- **PRD 锚点**: `prd/leg-3dof-v2.md` + `prd/leg-cf-shank-decision.md`(DEC-04)
- **决策锚点**: DEC-01 ~ DEC-07(详见 yaml `sources.decisions_anchor`)

### 已知冲突 + 裁定

1. **simulation `leg_inertia_baseline.py` L2=90** vs **本 spec L2=70**
   裁定: 取 70(对齐现役固件 + PETG 实物);simulation 在 LF-ALGO-2 重跑时按本 spec 更新

2. **本 spec v0.1 草案 femur=50, tibia=60** vs **本 spec v1.0+ femur=80, tibia=70**
   裁定: v0.1 把 `parts/tibia_left.json` 的 explode_offset(50mm) 误读成 femur 长度;v1.0 已对齐现役固件

3. **v1 firmware 舵机角系** vs **v2 spec BLDC 电机角系**
   裁定: v1 leg_pwm.c 不动;v2 启动时另起 leg_foc.c + ik_3dof.py(LF-FW-1/3),不污染 v1 已验证代码

---

## 8. 给下游的对接建议

### Firmware (LF-FW-1)

- 直接读 `links.*.length_mm` 替换 ik_3dof.py 硬编码(`L0=25, L1=80, L2=70`)
- 直接读 `joint_clamps.*.clamp_deg` / `clamp_deg_motor` 填 leg_foc.c 限位
- 角度系重映射: hip_pitch motor 系 = (v1 舵机 - 90),knee 与 v1 一致
- AS5047P 角度反馈接入 `feedback.sensor`,SPI 总线 + 3 路 CS

### Simulation / Algorithm (LF-ALGO-2)

- 读 `links.*.length_mm` + `joints.*.pivot_xyz_mm` + `axis` 直接生成 URDF
- joint_module_v4 stator → parent_link / rotor → child_link 自动 link 切分
- 读 `joint_clamps.*.clamp_deg` 填 URDF `<limit lower upper>`
- `workspace.reachable_region_xy.bbox_mm` 做矢状面 IK 预筛;`reachable_region_yz` 给 abduction 外层 IK
- 4 腿装配走 [`M1-rear-leg-design`](../M1-rear-leg-design/leg-mounting-skeleton.yaml) 的 mount transform

### Hardware (LF-HW-3/4)

- BLDC 选型按 actuator 名 `bldc_hip_*` / `bldc_knee` 占位,扭矩/速度需求由 simulation 后回填 yaml
- AS5047P 磁铁压入孔位置/同轴度引用本 spec `feedback.magnet_seat`
- FFC 双层走线遵循 `cable_routing.power_ffc` + `signal_ffc`,服务环直径见 §6

### Integration

- 在 cross-domain contract lint 中加:
  - `firmware.L0 == spec.links.hip_abductor.length_mm` 等等值检查
  - URDF link 数 = (4 link × 4 leg) + body
  - cad_part 路径下文件存在性
- 装配检查时用 `cable_routing.*` 验证 BOM 中的 FFC 长度是否够 ±20° 摆幅 + 服务环冗余

---

## 9. 变更与决策追溯

完整 changelog 见 spec 文件末尾 `changelog:` 段。本 README 同步到 v2.1 的关键决策:

1. **DOF 2 → 3**: hip_abduction 加入,trot 步态启动条件具备(v1 单平面腿无法侧展)
2. **PETG → 7075-T6 CNC**: DEC-04 锁定;femur/tibia/abductor 全 7075,bracket v2 阶段仍 PETG
3. **mg996r 舵机 → BLDC FOC**: DEC-01 锁定;角度系 0–180° → ±符号
4. **encoder 0 路 → AS5047P × 3**: DEC-02 锁定;关节角闭环 250 Hz
5. **PWM 多线 → 双 FFC**: DEC-03 锁定;body-side 12-in-1 driver,腿端只剩子 MCU + encoder
6. **qdd_module_v3 单实体 → joint_module_v4 stator/rotor**: v2.1 升级,URDF 自动 link 切分
7. **冲突显式化**: known_inconsistencies 列出 L2=90 等历史残留,可追溯不偷偷改

### v1.0 → v2.1 字段对照(已剔除的 v1 概念)

| v1 概念 | v2.1 替代 |
|---|---|
| `actuator: mg996r_hip` | `actuator: bldc_hip_pitch` + `feedback.sensor: AS5047P` |
| `hip_servo_cable` / `knee_servo_cable` | `power_ffc` + `signal_ffc` |
| 舵机角系 [60, 120] | motor 角系 ±30°(以 `legacy_v1_servo_clamp_deg` 形式保留) |
| 仅 2-DOF 矢状面 | 3-DOF + `reachable_region_yz` 冠状面 AABB |
| `qdd_module_v3` 单实体 placeholder | `joint_module_v4` stator/rotor 拆分 + ⌀6 H7 磁铁座 |
