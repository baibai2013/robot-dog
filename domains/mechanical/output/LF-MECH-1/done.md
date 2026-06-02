# LF-MECH-1 done

**完成日期**: 2026-05-21
**Owner**: mechanical (Dave)
**Deadline**: 2026-05-26 (提前 5 天)
**状态**: ✅ done(等下游评审 + 5/26 正式冻结)

## 产物

- `domains/mechanical/specs/leg-geometry.yaml` v1.0 → v2.0(in-place 扩字段)
- `shared/eco-001-leg-geometry-v2.md`(下游通告 + 反馈渠道)
- 本文件 `domains/mechanical/output/LF-MECH-1/done.md`

## 主要变更

### 新增字段(扩展)

- `dof_per_leg` 2 → 3
- `dof_breakdown` 数组(hip_abduction / hip_pitch / knee)
- `links.hip_abductor`(新增 link,L0=25mm,7075-T6 CNC,18 g 估)
- `joints.hip_abduction`(新增 joint:axis [1,0,0],绕 +X 冠状面开合)
- 三关节 `joints.*.feedback`(AS5047P + ⌀6 H7 磁铁压入孔规格)
- `joint_clamps.hip_abduction`(软 ±20° / 硬 ±25°)
- `workspace.reachable_region_yz`(冠状面摆幅 ±44.5mm @ 站立姿态)
- `links.femur.mass_g_by_wall` / `links.tibia.mass_g_by_wall`(三梯度估值表)
- `cable_routing.power_ffc` / `signal_ffc`(替代 v1 的舵机线方案)

### 变更字段

| 字段 | v1.0 | v2.0 |
|---|---|---|
| `tibia.material` | "PETG → 待决策" | "7075-T6 CNC"(DEC-04) |
| `femur.material` | "PETG" | "7075-T6 CNC" |
| `hip_pitch.actuator` | mg996r_hip | bldc_hip_pitch |
| `knee.actuator` | mg996r_knee | bldc_knee |
| `hip_pitch` 角度系 | 舵机 0-180(中位 90) | 电机 ±30°(中位 0) |
| `cad_part` 路径 | `*_left.step` | `*_left_v2.step`,旧值移到 `cad_part_v1` |
| 关节名 hip | → hip_pitch(区分新增的 hip_abduction) | |

### 不变字段(下游可继续假定)

- L1 = 80 mm,L2 = 70 mm
- 坐标系约定(原点在 hip,+X 前 / +Y 下 / +Z 右)
- knee 角度系与 clamp_deg [5, 88]
- workspace 矢状面 effective_outer/inner_radius

## 给 PM 的反馈(plan 里要的建议值)

**hip_abduction 范围建议保持 ±20° 软限位**:

- 够用:静态侧向偏置 + 单腿防滑足够;v2 是单腿原型不做整机侧向迈步
- 不冒进:abduction 加大臂长会让 hip_bracket 与底盘干涉,且会让 abduction 电机扭矩需求暴涨
- 可扩:若 simulation(LF-ALGO-2 URDF + 工作空间扫描)发现 ±20° 不够,5/26 冻结前在 ECO-001 留言反馈,我可以放到 ±30°(机械层硬限位也只需放到 ±35°,不需要重做 hip_bracket)
- 对标:Mini Cheetah ±45° / A1 ±60° 是整机侧向迈步用,与 v2 单腿原型场景不同

## 下游影响

| 域 | 任务 | 影响 |
|---|---|---|
| algorithm | LF-ALGO-2 URDF | 改 3-DOF + 新 axis 字段;hip_abduction 在 pitch 之前串联 |
| firmware | LF-FW-1 IK | 改 ik_3dof.py;角度系重映射(hip_pitch 舵机 → 电机 ±30°) |
| integration | 装配检查 | 等 hip_bracket_v2.step(LF-MECH-4,5/29 出) |
| hardware | LF-HW-2 | 已对齐 SPI 通道(36 路对应 12 关节)无新影响 |

## 待办

- [ ] 5/26 冻结前若有下游反馈调整 hip_abduction 范围
- [ ] LF-MECH-4 出 hip_bracket_v2 后验证 ±25° 硬限位实际可达
- [ ] LF-MECH-5 打样回件后用实测 mass 覆盖 mass_g_by_wall 估值

## 触发的 shared/reports/log.md 行(待 sysadmin delegate 追加)

```
[2026-05-21] LF-MECH-1 [mechanical (Dave)]: leg-geometry.yaml v1.0 → v2.0(扩字段不破坏)。新增 hip_abductor link(L0=25mm,7075-T6,18g)+ hip_abduction joint(轴 [1,0,0],软 ±20°/硬 ±25°,Dave 给 PM 建议保持 ±20°);三关节加 AS5047P 反馈 + ⌀6 H7 磁铁压入孔(深 2.5mm,同轴度 ≤0.25mm);tibia/femur 改 7075-T6(DEC-04),三梯度壁厚 2/3/4mm 估值;cable_routing 改双 FFC(DEC-03);workspace 加冠状面摆幅;hip_pitch 角度系重映射电机 ±30°,knee 不变;L1=80/L2=70/坐标系不变。下游影响 + 反馈 → shared/eco-001-leg-geometry-v2.md。
```
