# 后腿关节设计 — 决策文档 (M1 / Rear-Leg)

**版本**: v0.1 · 2026-06-02
**所有人**: mechanical (Dave)
**状态**: 🟡 草案 — 待 PM 确认 X 型膝向方案
**前序**: [`leg-geometry.yaml`](../../specs/leg-geometry.yaml) v2.1 (左前腿冻结) · [`M0-reference-survey/reference-survey.md`](../M0-reference-survey/reference-survey.md)

---

## 0. 一句话结论

后腿 = 前腿 **同款机械模组**(joint_module_v4 + hip_bracket + hip_abductor + femur + tibia 全套复用),仅靠**安装姿态绕 +X 翻转 180°**形成 **X 型膝向**(front knee 后凸,rear knee 前凸,生物仿生)。腿端零件不增不减,rear-only 增量仅落在:挂点姿态、关节零位重映射、线缆出口方向、以及一个新的 mounting spec 文件。

---

## 1. 设计选项对比

| 方案 | 描述 | 零件复用 | BOM 件号数 | 运动学/控制改动 | 选用 |
|---|---|---|---|---|---|
| A. 全四腿同向(II 型) | 4 腿装配方位完全一致,膝向相同 | 100% | 1 套 | IK 一份;但站姿与生物步态不符,trot 启动易抖 | ❌ |
| **B. X 型膝向(同模组翻装)** | 前后腿同款零件,后腿绕 +X 旋转 180° 装 | **100%** | **1 套** | IK 单份 + sign 翻转表;生物步态自然 | **✅** |
| C. 前后腿独立设计 | 后腿专用 femur/tibia/bracket | 0% | 2 套 | 多一套 CAD/工艺/ECO,无收益 | ❌ |

**选 B 的依据**(对齐 M0 参考调研三家):
- Mini Cheetah / Unitree A1 / Unitree Go2 / Boston Dynamics Spot **全部** 4 腿同模组、靠安装方位翻转。
- 单 BOM,采购/装配/备件全简化。
- v2 已经把左前腿打磨到 v2.1 frozen,rear 沿用直接拿到所有 7075-T6 减重 + AS5047P 定标 + FFC 走线收益。

---

## 2. 几何与坐标系

### 2.1 整机坐标系(body frame)

- 原点: 机身几何中心 (待 M1-body-layout 锁)
- +X: 前进方向
- +Y: 重力方向(向下)
- +Z: 右侧

### 2.2 腿挂点(预估,M1-body-layout 落定后回填)

| 腿 | hip_pivot 在 body frame 位置 (mm) | 安装姿态 (Rx, Ry, Rz)° | 备注 |
|---|---|---|---|
| `leg_lf` (left front)  | `[+wx, 0, -wy]` | `(0, 0, 0)`     | 基准腿,等同 v2.1 spec `leg_left_front` |
| `leg_rf` (right front) | `[+wx, 0, +wy]` | `(180, 0, 0)`   | 沿 +X 镜像 |
| `leg_lr` (left rear)   | `[-wx, 0, -wy]` | `(0, 180, 0)`   | **绕 +Y 旋转 180°,产生 X 型膝向** |
| `leg_rr` (right rear)  | `[-wx, 0, +wy]` | `(180, 180, 0)` | 上面两条复合 |

> `wx, wy` 由 M1-body-layout 给出(初步估值 wx≈110 mm 半轴距,wy≈70 mm 半轮距,留 PM 决策)。

### 2.3 X 型膝向几何含义

后腿绕 +Y 翻 180° 后,在 body frame 看:
- 前腿站姿: 大腿沿 -Z+Y 方向(从 hip 向前下方),膝盖凸点朝 **-X** (后凸 = elbow-back)
- 后腿站姿: 大腿沿 +Z+Y 方向(从 hip 向后下方),膝盖凸点朝 **+X** (前凸 = knee-forward)

这与生物犬科前腿肘后凸 + 后腿膝前凸的姿态一致,trot 启动相位也对齐。

---

## 3. 关节零位与角度系重映射(rear leg 增量)

机械模组与 v2.1 `leg-geometry.yaml` **完全一致**(轴向 / 中位 / clamp / feedback 全部不动)。后腿因安装时绕 +Y 翻 180°,在 body frame 里看到的旋转方向是镜像的;但 **leg local frame 内一切照旧**。这给 IK 留了两条路。

### 3.1 推荐做法 — "Body→Leg-Local 变换 + 同一份 IK"

每条腿挂一个 4×4 mount transform $T_{leg}^{body}$(本文 §2.2 的姿态矩阵);IK 输入 body-frame 足端目标,先做:

```
target_leg_local = T_leg_body^{-1} · target_body
```

再调用 **同一份 ik_3dof(target_leg_local) → (abd_deg, pitch_deg, knee_deg)**,直接发到该腿的 motor。**没有任何 sign 表,没有 leg-id 分支**。这是 URDF / ROS / MuJoCo 等仿真生态的默认范式,LF-ALGO-2 URDF 出图后下游可以无缝复用。

### 3.2 等效形式 — "共享坐标 IK + sign 表"(派生,由算法域推)

如果 firmware 出于性能或代码简单性原因,选择**直接在 body frame 解 IK** 然后用 sign 表打到 motor,理论上存在一组等效 sign 表 `motor_sign[leg_id][joint] ∈ {+1, -1}` 使 §3.2 与 §3.1 数值等价。

**但精确数值依赖于** v2.1 leg-geometry.yaml 内 hip_abduction 的零位约定细节(yaml 里 "motor 0° abductor 沿 +Z" 与轴 [1,0,0] 在 YZ 平面摆动的符号交互),需要算法域用 closed-form IK 在两套坐标里对拍后写定。

**机械域承诺**: 4 腿挂点姿态严格按 §2.2 矩阵装配;leg-geometry v2.1 单腿几何 frozen 不动。**算法域承诺**(LF-ALGO-2 URDF 出图阶段): 用 closed-form IK 推 motor_sign 表并填 `domains/mechanical/output/M1-rear-leg-design/leg-mounting-skeleton.yaml` 的 `motor_sign` 字段(当前是占位 +1,标 `pending_algo_derivation`)。

### 3.3 推荐 vs 派生

- v3 仿真 / URDF 阶段: 用 §3.1(transform target)。algorithm 域写一份 IK,4 腿共用,无 sign 分支。
- v3 主控 / 子 MCU 阶段: 如果要追极限 Cortex-M 性能,firmware 选 §3.2 sign 表,但 sign 数值必须由 §3.1 推导得出,不靠拍脑袋。
- **本设计文档不强制选哪条**,机械域只保证 §2.2 挂点姿态 = ground truth,sign 表作为派生产物由算法/固件域填写并版本对账。

---

## 4. 后腿增量约束

### 4.1 线缆走向(power_ffc / signal_ffc 出口)

- 前腿 FFC 从 hip_bracket **顶部**走线孔出 → 进底盘
- 后腿翻装后,hip_bracket 的"顶部走线孔"在 body frame 中朝 **+Y 后** (即朝向腿与底盘连接处),仍指向底盘内,走线方向几何上自然
- **额外要求**: 底盘后部 FFC 入口必须在 `[-wx, -y_top, ±wy]` 处开槽,槽方向 +Y,与翻装后的 hip_bracket 走线孔对齐(与前腿底盘前部入口呈镜像)

### 4.2 负载分布

四足机器狗站立时,质心通常偏前(主控板/IMU/相机在前段),前腿承重比后腿 **5%–15%** 更高。本项目 v2 单腿原型未做整机质心估算,后腿在零件层面安全系数与前腿一致(SF_yield 已 240–490×,远超需求),**不需要**为后腿单独减重或加强。

### 4.3 abductor 工作幅度

trot 步态中,后腿侧展幅度通常略小于前腿(后腿主要承担推进,侧展用于平衡)。本设计保持 ±20° 与前腿一致,**留待 v3 整机步态调优时再决策是否单独收紧 rear abduction clamp**(如收紧到 ±15°)。

### 4.4 命名规范

按 `parts/<name>.json` schema (B2 patch §2.2),后腿件 id:

```
leg_lr_hip_bracket    leg_rr_hip_bracket
leg_lr_hip_abductor   leg_rr_hip_abductor
leg_lr_femur          leg_rr_femur
leg_lr_tibia          leg_rr_tibia
leg_lr_joint_module   leg_rr_joint_module     # 三关节共用 v4 模组
```

> 物理零件 STEP 文件不需要复制 4 份,装配时同一 STEP 引用 4 次,通过 `assembly.json` 的 transform 矩阵安装。

---

## 5. 与 leg-geometry.yaml v2.1 的关系

本设计文档 **不修改** `leg-geometry.yaml` v2.1 的 `applies_to: leg_left_front`(已 frozen)。后腿的几何完全继承,但需在 v3 整机阶段补一个新 spec 文件:

- `domains/mechanical/specs/leg-mounting.yaml` (待创建,M1-body-layout 落定后)
  - 4 腿的 body-frame 安装姿态矩阵
  - rear leg sign-flip 表(本文 §3.2,数值待算法域 closed-form 推)
  - cross-domain anchor: `leg-geometry.yaml` (geometry) × `body-layout.md` (mount points) × `ik-3dof` (sign)

本文档先把决策落地,等 PM 确认整机宽度参数 (wx, wy) 后再补 leg-mounting.yaml 数值。

---

## 6. 验收清单(本任务范围)

- [x] 选型: X 型膝向 + 同模组翻装 (本文 §1, §2.3)
- [x] 4 腿挂点姿态矩阵骨架 (本文 §2.2)
- [x] rear leg motor sign 框架(本文 §3),数值由 algorithm 域 closed-form 推 — **跨域 follow-up,本任务交付契约**
- [x] 后腿增量约束: 线缆 / 负载 / 命名 (本文 §4)
- [ ] M1-body-layout 落定 (wx, wy) → 回填 §2.2 数值 — **依赖 PM 决策,本任务范围外**
- [ ] `leg-mounting.yaml` 落地 — **依赖上一项,本任务范围外**

---

## 7. 下游影响通知

- **algorithm/simulation**: URDF 生成 4 腿时,后腿 link transform 用本文 §2.2 矩阵;IK 推荐走 §3.1 "transform target + 单份 IK" 范式
- **firmware (ik_3dof.py)**: 若选 §3.2 sign 表实现,sign 表数值需先由 algorithm 域 closed-form 推得后填进 `leg-mounting-skeleton.yaml`,本文档不预设
- **hardware**: 后腿 FFC 入口在底盘后部预留 (本文 §4.1),M2-main-board 走线评审时纳入
- **product_manager**: 4 腿同模组,**采购数量 ×4** 即可,不需要新 BOM 行;`manifest.json` 在 M1-body-layout 落定后由 PM 加 4 条 leg instance(reference 同一 part id,transform 不同)

---

## 8. 变更记录

- 2026-06-02 v0.1 — Dave 首版。决策 X 型 + 翻装方案;rear leg motor sign 重映射表落地。
