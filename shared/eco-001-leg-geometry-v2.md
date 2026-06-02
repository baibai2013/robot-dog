# ECO-001: leg-geometry.yaml v1.0 → v2.0(加 hip_abduction + tibia 7075-T6)

**ECO ID**: ECO-001-leg-geometry-v2
**发起人**: Dave(mechanical)
**日期**: 2026-05-21
**状态**: 🟡 在途 — geometry 文件**今天起改动**,下游请按下文重新消费
**关联**: `shared/plan-leg-lf-v2.md` LF-MECH-1
**Deadline**: 5/26(geometry 冻结)

---

## 1. 变更摘要

| 字段 | v1.0 | v2.0 |
|---|---|---|
| `dof_per_leg` | 2 | **3** |
| `links` | hip_bracket / femur / tibia | + **`hip_abductor`** 新增 link |
| `joints` | hip(pitch) / knee | + **`hip_abduction`** 新增 joint(矢状面之外) |
| 坐标系 | XY 平面运动 | hip_abduction 绕 +X 轴 → 引入 Z 方向运动 |
| `tibia.material` | "PETG (v1) → 7075/CF 待决策" | **"7075-T6 CNC"**(DEC-04 锁) |
| `actuator` | mg996r_hip / mg996r_knee | 全部改 BLDC FOC(DEC-01,具体型号 hardware 出) |
| 反馈 | 无 / IMU | 关节末端 ⌀6 H7 磁铁压入孔 → AS5047P SPI |

## 2. hip_abduction 关节参数(本次冻结)

| 项 | 值 | 备注 |
|---|---|---|
| `axis` | `[1, 0, 0]`(绕 +X 轴 = 前进方向) | 让 femur 在 YZ 平面摆动,即"侧向开合" |
| `pivot_xyz_mm` | `[0, 0, 0]`(共 hip pitch 原点) | 球关节式联动:abduction 在 pitch 之外串联 |
| `mechanical_limit_deg` | `[-25, +25]` | 硬限位 |
| `clamp_deg` | `[-20, +20]` | 软限位,留 5° 余量(与 hip_pitch 同约定) |
| `zero_position` | 0° = femur 在矢状面内(同 v1) | |

### 范围建议(给 PM 反馈)

PM 在 plan 里写"±20° 估,需要的话给我提个建议值"。**Dave 建议保持 ±20° 软限位**:

- **够用**:静态侧向偏置 + 单腿防滑足够,v2 是单腿原型不做整机侧向迈步
- **不冒进**:abduction 加大臂长会让 hip_bracket 与底盘干涉,且会让 abduction 电机扭矩需求暴涨
- **可扩**:若 simulation(LF-ALGO-2 URDF + 工作空间扫描)发现 ±20° 不够侧向稳定,v3 整机阶段再放到 ±30°(机械上 hip_bracket 已预留)
- **对标**:Mini Cheetah ±45° / A1 ±60° 是整机侧向迈步用,与 v2 单腿原型场景不同

如 algorithm/simulation 出工作空间分析后认为 ±20° 不够,**5/26 冻结前**通过本 ECO 留言反馈,我可以放到 ±30°(机械层硬限位也只需放到 ±35°,不需要重做 hip_bracket)。

## 3. 对下游的影响

| 域 | 影响项 | 应对 |
|---|---|---|
| **algorithm**(喵喵球) | LF-ALGO-2 URDF 需消费 v2.0 字段(3-DOF;hip_abductor link;joint axis [1,0,0]) | 等 5/26 v2.0 冻结后启动;之前可参考本 ECO 提前 stub URDF 模板 |
| **firmware**(大头) | LF-FW-1 IK 常量从 2-DOF 改 3-DOF;ik_3dof.py 替换 ik_2dof.py | 5/26 后跟进;v1.0 旧值(L1=80,L2=70)**保持不变**,只是新增 abduction |
| **integration** | 装配检查需考虑 hip_abductor 旋转面 | 等 hip_bracket_v2.step(5/29) |
| **hardware** | LF-HW-2 主控板 SPI 通道 = 3 × 12 = 36 路(改原先 8 路) | 已在 encoder-arch-bom 表里(c 架构)预留,无新影响 |

## 4. 不变项(下游可继续假定)

- `femur.length_mm = 80`,`tibia.length_mm = 70`(L1/L2 不变,只是材料改铝)
- hip_pitch / knee clamp_deg 不变(60-120 / 5-88)
- 坐标系约定不变(原点在 hip,+X 前,+Y 下,+Z 右)
- workspace bbox(矢状面 XY 部分)不变;Z 方向新增 ±20° 对应的 ±55 mm 摆幅(粗估)

## 5. 流程

1. **今天(5/21)**:本 ECO 发出 → 下游可在评论区追问
2. **5/22-5/25**:Dave 在 mechanical 域内先实施(geometry yaml + hip_bracket_v2),期间下游可参考本 ECO 写 stub
3. **5/26**:geometry yaml v2.0 冻结(`status: frozen`),下游正式消费
4. **5/26 后**:任何反向变更需走 ECO-002+

## 6. 反馈渠道

- **algorithm / firmware / simulation 评论**:在本文件 `## 7. 评论` section 追加(用 `mcp__company__doc_append`)
- **紧急冲突**:飞书群 @Dave + @project_manager

## 7. 评论

(空,等下游追加)

---

**变更记录**

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-21 | v1.0 | 初版,通知下游 geometry v1.0 → v2.0 升级范围 |
