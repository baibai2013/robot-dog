# LF-MECH-leg-front — 左前腿最终装配

| 字段 | 值 |
|---|---|
| 任务 id | LF-MECH-leg-front |
| 版本 | v1.0 |
| 日期 | 2026-05-26 |
| owner | mechanical (Dave) |
| 状态 | frozen |
| spec 锚点 | `domains/mechanical/specs/leg-geometry.yaml v2.1` |
| 受力分析锚点 | `domains/mechanical/specs/leg-load-analysis.md v1.0` |

---

## 1. 交付物

| 文件 | 用途 |
|---|---|
| `leg_front_final.step` | 整腿装配 STEP — 给 simulation/cost/integration 消费 |
| `leg_front_final.stl` | 整腿三角网 — 给 PyBullet / 渲染消费 |
| `placed.json` | 各零件在 leg 坐标系的 placement + 关键点坐标 |
| `asm_parts/asm_*.stl` | 单零件带姿态 STL — 渲染分色用 |
| `leg_front_iso.png` | ISO 视图 |
| `leg_front_side.png` | 矢状面侧视(主 IK 平面) |
| `leg_front_front.png` | 正面(YZ 冠状面) |
| `leg_front_top.png` | 俯视(XZ 平面) |
| `leg_front_exploded.png` | 关节模块 rotor 沿轴外抛爆炸图 |
| `build_leg_front_final.py` | 装配脚本(可重跑) |
| `render_views.py` | 渲染脚本 |

---

## 2. 装配组成

### 连杆(v3 工业级 Loft + Spline + Fillet)
- `parts/hip_bracket_left_v3.step` — 70×53 法兰底座 + Loft 弧形过渡到 abduction motor 座
- `parts/hip_abductor_left_v3.step` — L0 = 25 mm 椭圆腰身臂(abduction → pitch)
- `parts/femur_left_v3.step` — L1 = 80 mm,8 段 Loft 骨头形,中段收腰
- `parts/tibia_left_v3.step` — L2 = 70 mm,7 段锥形收尖 + Φ16 球冠足端

### 关节模块(v4 stator/rotor 拆分)
- `parts/joint_module_v4_stator.step` — 实例化 ×3(hip_abduction / hip_pitch / knee)
- `parts/joint_module_v4_rotor.step`  — 实例化 ×3
- 每实例:Φ45 × 44 mm,160 g 估值上限,AS5047P ⌀6 H7 × 2.5 mm 磁铁座

---

## 3. 装配姿态(站立中位)

| 关节 | 角度 | 说明 |
|---|---|---|
| hip_abduction | 0° | abductor 臂在矢状面内(无侧展) |
| hip_pitch | 0° | femur 沿 +Y 竖直向下 |
| knee | 45° | tibia 与 femur 成 135° 内夹角(对齐受力分析工况) |

### 关键点(leg 坐标,原点 = hip pivot)

| 点 | x_mm | y_mm | z_mm |
|---|---|---|---|
| hip_pivot | 0 | 0 | 0 |
| pitch_pivot(abd→pitch 共原点 + 沿 +X 偏 L0+JOINT_TOTAL_H) | 69.0 | 0 | 0 |
| knee_pivot | 69.0 | 80.0 | 0 |
| foot_tip | 118.5 | 129.5 | 0 |

**矢状面足端深度** = 129.5 mm(对齐受力分析报告 §1 站立高度)
**矢状面足端水平偏移** = |118.5 − 69.0| = 49.5 mm(对齐 leg-load-analysis.md `foot_position_mm.x = ±49.5`,符号差仅取决于 X+ 约定)

---

## 4. 受力校验(无需重算)

装配 pose(pitch=0, knee=45°)= `leg-load-analysis.md` §1 工况。报告 v1.0 全部结论**直接适用本装配**:

| 检查项 | 临界量 | 结论 |
|---|---|---|
| knee / hip_pitch 峰值扭矩 | 17.5 N·m | 🔴 决定 joint_module_v4 选型,需 ≥ 6:1 减速 |
| hip_abduction 峰值扭矩 | 13.7 N·m | 同上 |
| femur (wall_3mm) | SF_yield 30.1 | ✅ |
| tibia (wall_3mm) | SF_yield 18.3 | ✅ |
| 关节 M3 螺栓 | SF_shear 11~18 | ✅ |
| ⌀6 销孔承压 | SF_bearing 35.7 | ✅ |
| femur 屈曲 | SF_buckling 2947 | ✅ |

**结论**:整腿在 12 kg 整机 + k_imp=3.0 工况下力学合格;**瓶颈仍是关节模块的扭矩输出能力**(等 hardware LF-HW-3 选具体减速器 / 电机型号)。

---

## 5. 可打印性(给 hardware / cost)

| 零件 | 推荐工艺 | 备注 |
|---|---|---|
| hip_bracket / hip_abductor / femur / tibia | 7075-T6 CNC(DEC-04) | v2 单腿原型可先 PETG / PLA 打样验装配 |
| joint_module_v4 stator | 7075-T6 CNC | 4× M3 径向攻丝(BCD45)+ 内孔 Φ8.6(rotor 轴贯穿) |
| joint_module_v4 rotor | 7075-T6 CNC | 中心 Φ8 主轴 + 4× M3 通孔法兰 + ⌀6 H7 磁铁座 |

3D 打印验装(PETG/PLA)阶段:STL 已附,所有零件无支撑可打,壁厚 ≥ 2 mm,推荐喷嘴 0.4 mm / 层高 0.2 mm。

---

## 6. 下游接口

| 消费方 | 用法 |
|---|---|
| **simulation** | 拿 `leg_front_final.stl` 当 PyBullet visual mesh;按 `placed.json.placed[]` 拆 6 个 link;关节 axis/limit 取 `leg-geometry.yaml v2.1` |
| **integration** | `leg_front_final.step` 用作整机装配的左前腿子装配体;镜像得右前 / 左后 / 右后 |
| **hardware** | joint_module_v4 接口尺寸已冻结;选 motor + harmonic 减速器时按 stator BCD45 + rotor BCD28 + 磁铁座 ⌀6 H7 对齐 |
| **cost** | 所有零件 STEP/STL 齐全,可直接询价 7075 CNC + 谐波减速器 + AS5047P 模组 |
| **firmware** | leg `placed.json.key_points` 给 ik_3dof.py 当 forward_kinematics 校验值 |

---

## 7. 已知近似 / 未覆盖

- 装配中关节模块 rotor 法兰沿 leg -Z 方向偏置,假设腿外侧装配空间充裕;v3 整机阶段做侧向干涉检查。
- 关节模块 stator/rotor 物理尺寸是 7075 上限;真实 motor + harmonic + encoder PCB 后实际质量分布在 v5 阶段拆出。
- Knee=45° 只是"中位代表姿态";其他姿态(swing top / 落地极限)可改 `KNEE_DEG` 重跑 build 脚本。

---

## 8. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-26 | v1.0 | 首版收口。整合 LF-MECH-v3 连杆 + LF-MECH-joint-v4 关节,出整腿 final STEP + 5 视角渲染。受力分析 v1.0 直接适用。 |
