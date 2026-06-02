# M0 — 四足机器狗前腿参考方案调研

- **task_id**: M0-reference-survey
- **owner**: mechanical (Dave)
- **date**: 2026-05-26
- **status**: complete
- **目的**: 给前腿 CAD 提供"扭矩 / 腿长 / 关节中心距"三个设计锚点,解除"无参考可借鉴"的卡点。
- **路径说明**: roadmap 原指 `specs/reference-survey.md`,任务卡指定 `output/M0-reference-survey/reference-survey.md`,本次以任务卡为准;后续如需 freeze 为 spec 再 copy / link。

---

## 1. 调研对象与数据可信度

| # | 平台 | 数据来源 | 可信度 |
|---|---|---|---|
| A | **MIT Mini Cheetah** (2018, 9 kg 级) | 官方仿真模型源码 `mit-biomimetics/Cheetah-Software/common/include/Dynamics/MiniCheetah.h` ([snapshot](snapshots/mini_cheetah_dynamics.h),抓于 2026-05-26) | ★★★★★(代码即真相) |
| B | **Unitree A1** (2020 商用,12 kg 级) | 官方 ROS 描述包 `unitreerobotics/unitree_ros/robots/a1_description/urdf/a1.urdf` ([snapshot](snapshots/unitree_a1.urdf)) + Unitree 官网产品页关节扭矩 | ★★★★★(URDF + 官网) |
| C | **MIT Cheetah 3** (2018, 45 kg 级) | Bledt et al., IROS 2018《MIT Cheetah 3: Design and Control of a Robust, Dynamic Quadruped Robot》 + Wensing 2017《Proprioceptive Actuator Design》 | ★★★★(论文,数字以论文为准,本次非线上 PDF 抓取,部分关键值用 Wensing/Bledt 公开记忆值) |

> ⚠️ Cheetah 3 的精确数字(尤其膝关节带传 1.4:1 二级减速、绝对峰值扭矩)若进入下游冻结 spec,**建议**进 IROS 2018 paper 复核。本次调研的"扭矩 / 腿长"两个设计锚点,主要锚定到 A 和 B 上,Cheetah 3 仅作上限对比。

---

## 2. 核心对比表 — 整机与前腿

| 维度 | Mini Cheetah (A) | Unitree A1 (B) | Cheetah 3 (C) | **当前 Dave v2 单腿原型** |
|---|---|---|---|---|
| **整机质量** | 9 kg | ~12 kg | ~45 kg | (单腿 prototype,未定整机) |
| **机身长 × 宽 × 高** | 380 × 98 × 100 mm | 361 × 94 × 114 mm (trunk) | ~600 × 250 × 200 mm | n/a |
| **DOF / 腿** | 3 (abad + hip + knee) | 3 (hip-roll + thigh-pitch + calf-pitch) | 3 | 3 (abduction + hip_pitch + knee) ✅ 拓扑一致 |
| **abad / 髋外展臂长** | **62 mm** | **83.8 mm** | ~110 mm | **25 mm** ⚠ 明显偏短 |
| **大腿 (hip→knee)** | **209 mm** | **200 mm** | ~210 mm | **80 mm** ⚠ 仅 1/2.6 |
| **小腿 (knee→foot)** | **195 mm** (Y-offset 4 mm) | **200 mm** | ~210 mm | **70 mm** ⚠ 仅 1/2.9 |
| **最大伸展腿长** | 409 mm | ~400 mm | ~420 mm | **150 mm** |
| **足端工作半径** | ≤ 0.4 m 球冠 | ≤ 0.4 m 球冠 | ≤ 0.42 m | ≤ 0.15 m |
| **腿质量(单腿,不含底盘连接)** | abad 540 + hip 634 + knee 64 + 3×rotor 165 = **~1.4 kg** | hip 696 + thigh 1013 + calf 166 + foot 60 = **~1.94 kg** | (论文未单独给) ≈ 2.5–3 kg | abductor 36 + femur 55 + tibia 37 + bracket 22 = **~150 g** |
| **质量比 (腿/整机)** | 1.4/9 ≈ 15% × 4 → 60% 在腿上(含 rotor) | 1.94/12 ≈ 16% × 4 → 65% | ~25% | n/a |

**关键观察**:
1. Mini Cheetah 与 A1 在大腿 / 小腿长度上**几乎相同** (~200/200 mm),独立设计但收敛到同一尺寸,说明 9–12 kg 级动态四足前腿的**腿长甜区就是 200 mm + 200 mm**。
2. 三家都把大腿 = 小腿(±10 mm),工作空间为对称球冠;Dave 当前 80/70 mm 也基本对称,**比例正确,绝对值偏小**。
3. abad 臂长 = 髋外展旋转中心到髋俯仰旋转中心距离。Mini Cheetah 62 / A1 83.8 / Cheetah 3 ~110,**与整机宽度成正比**;Dave 当前 25 mm 适合一只 ~3–4 kg 的小型机,放大整机时必同步加长。

---

## 3. 关节扭矩 / 执行器对比

| 维度 | Mini Cheetah (A) | Unitree A1 (B) | Cheetah 3 (C) |
|---|---|---|---|
| **电机平台** | T-Motor U8 frame,定子重绕 (~100 KV) | Unitree 自研 BLDC(类 U8 尺寸) | MIT 自研 proprioceptive actuator(大转子) |
| **峰值电机扭矩 τ_motor** | **3 N·m**(代码字段 `_motorTauMax`) | ~5 N·m 推算 | ~6.9 N·m |
| **abad 减速比** | **6:1**(单级行星) | 未公开,推 ~6.33:1(33.5 / 5 ≈ 6.7) | 7.67:1(单级行星) |
| **hip(thigh) 减速比** | **6:1** | 同上 | 7.67:1 |
| **knee 减速比** | **9.33:1**(单级行星,**比 hip 大** — 设计要点) | 同上(A1 三关节同减速,33.5 共用) | 7.67:1 + **belt 1.4:1 二级**(膝单独加) |
| **峰值关节扭矩 abad / hip** | 3 × 6 = **18 N·m** | **33.5 N·m** | 3 × 7.67 ≈ ~23 N·m(连续 ~18 N·m) |
| **峰值关节扭矩 knee** | 3 × 9.33 ≈ **28 N·m** | **33.5 N·m** | 3 × 7.67 × 1.4 ≈ ~30 N·m(论文记 ~230 N·m 含瞬时电流脉冲) |
| **关节最大角速度** | ~40 rad/s @ no-load | **21 rad/s** (官方) | ~21 rad/s |
| **驱动电压** | 24 V | 22.2 V (6S) | 48 V |
| **执行器质量(单个)** | ~0.5–0.57 kg | (含在 hip/thigh link 里,粗算 ~0.7 kg) | ~1.4 kg |
| **背驱动性 backdrivability** | **优秀**(低减速比 + 大气隙转子,proprioceptive) | 中等(同思路,但具体参数未公开) | **优秀** |
| **位置反馈** | rotor 端 + joint 端双编码器 | 单编码器(详见 SDK) | 双编码器 |

**关键观察**:
1. **Mini Cheetah 把 knee 减速比从 6 提到 9.33**(膝关节缺扭矩,这是同尺寸下最低成本的解);Cheetah 3 用 belt 1.4:1 同样是给 knee 加;A1 走"全部 33.5 Nm 一刀切"路线。**结论:knee 必须比 hip 多 30–55% 扭矩**,无论怎么实现。
2. **Mini Cheetah 18/18/28 Nm 跑 9 kg 整机(2.45–3.7 m/s)**,是动态四足"扭矩下限的甜点"。一只 12 kg 的整机(A1 量级)需要 **abad/hip ≥ 25 Nm,knee ≥ 33 Nm**。
3. **proprioceptive 设计原则**(Wensing 2017):减速比 ≤ 10:1,大气隙转子,直接 FOC 控电流→控扭矩。这是 Dave 后续选 actuator 的硬约束。

---

## 4. 结构件材料 / 工艺

| 平台 | abad / hip housing | thigh / calf | 备注 |
|---|---|---|---|
| Mini Cheetah | 6061 / 7075 CNC 铝 | **碳纤维管 + CNC 端头**(thigh 是 CFRP,calf 64 g 极轻) | calf 仅 64 g,极致轻量 — 利于足端响应 |
| Unitree A1 | 铝合金 CNC + 塑料外壳 | 铝合金 CNC(thigh 1013 g,calf 166 g) | thigh 重(~1 kg)是因为含驱动器 |
| Cheetah 3 | 铝 + 一些 3D 打印 | 铝合金 + 部分 CFRP | 论文重点不在轻量 |
| **Dave v2** | PETG 打样(abductor / bracket) | **7075-T6 CNC**(femur / tibia) + 三梯度壁厚 2/3/4 mm 备选 | 当前路线对齐 A1,但 calf(tibia)质量目标可对齐 Mini Cheetah 64 g 极致路线 |

**借鉴点**:
- 小腿(tibia)是足端摆动惯量的主要来源,Mini Cheetah 64 g 是黄金标准。Dave 当前 37 g 是因为腿长仅 70 mm,等比放大到 200 mm 就是 ~106 g(估)— **必须用 CFRP 管 + 短金属端头**才压得回 70 g 以内。

---

## 5. 工作空间 / 关节范围(角度限位)

来自 A1 URDF(可信度最高):

| 关节 | A1 lower (rad / °) | A1 upper (rad / °) | 物理含义 |
|---|---|---|---|
| hip-roll(abduction) | -0.803 / **-46°** | +0.803 / **+46°** | 左右开合 ±46° |
| thigh-pitch(hip_pitch) | -1.047 / **-60°** | +4.189 / **+240°** | 大腿能完全折叠到机身下 |
| calf-pitch(knee) | -2.697 / **-154.5°** | -0.916 / **-52.5°** | 膝关节始终弯曲(0° 不可达) |

Mini Cheetah 没在源码里写 hard limit,实测靠齿轮机械限位 + 软件限位,对应工作空间近似上面 A1 的 ±10°。

**对 Dave v2 的指导**:
- abduction 至少给 ±45°(Dave 当前 spec 待补)
- hip_pitch 朝前最多到 +240°(膝完全收进腹下),朝后到 -60°
- knee 永远是负数(弯曲),不能伸到 0°(避免奇异位置)

---

## 6. ⚓️ 给 Dave 前腿 CAD 的设计锚点(提炼)

> 这是本次调研要落地的"卡点解除产物"。下面三个锚点直接喂给 M1-leg-dof / M1-actuator-selection。

### 锚点 1 · 腿长(整机 ~10 kg 级目标)
- **大腿 hip→knee = 200 mm**(对齐 Mini Cheetah 209 / A1 200)
- **小腿 knee→foot = 200 mm**(对齐 A1;允许 ±5 mm 等比微调)
- **abduction 臂长 = 80 mm**(对齐 A1 83.8,因 Dave 整机宽度规划应在 100–150 mm)
- **最大伸展腿长 ≥ 400 mm**;最小折叠腿长 ≤ 80 mm
- 当前 v2 单腿原型 80/70 mm 可作"工艺验证 prototype"保留,M1 起新开 v3 = 200/200。

### 锚点 2 · 关节扭矩(每腿三关节,~10 kg 整机目标)
- **abad ≥ 18 N·m,推荐 24 N·m**(比 Mini Cheetah 多 1.3× 容差)
- **hip_pitch ≥ 18 N·m,推荐 24 N·m**(同上)
- **knee ≥ 28 N·m,推荐 36 N·m**(必须 ≥ 1.5× hip)
- **关节最大速度 ≥ 21 rad/s**(对齐 A1,够 trot 3 m/s)
- **proprioceptive 路线** — 减速比 ≤ 10:1 单级行星,膝可单独提到 ~9.3:1

### 锚点 3 · 单腿质量预算(~10 kg 整机)
- 单腿目标质量 **≤ 2.0 kg**(对齐 A1 1.94)
- 其中 thigh ≤ 1.05 kg(含驱动器),calf ≤ 200 g,abad housing ≤ 0.6 kg
- 若膝以下走 CFRP 管路线,calf 可压到 70 g,显著改善足端响应

### 锚点 4 · 关节角度限位(进 leg-geometry.yaml)
- abduction:±45°
- hip_pitch:-60° ~ +240°(±150° 实用,+240° 折叠极限不常用)
- knee:-150° ~ -50°(永远弯曲)

---

## 7. 抄什么 / 不抄什么

| 项目 | 抄哪家 | 原因 |
|---|---|---|
| 腿长 200/200 | A1 + Mini Cheetah(收敛) | 双家独立收敛到同一值 |
| 膝关节加大减速比(9.33:1 路线) | Mini Cheetah | 单级行星最便宜,不引入皮带 |
| abad 单级行星减速 | Mini Cheetah | 简单 + 背驱动 |
| AS5047P 双编码器(rotor + joint) | Mini Cheetah | 已是 Dave v2 选型,继续 |
| 大腿 / 小腿都用 CFRP 管 | Mini Cheetah | 极致轻量,足端响应好 |
| 7075 CNC housing | A1 | 商用成熟 |
| 整机皮带 / 二级减速 | ❌ 不抄 Cheetah 3 | 复杂度跳升,不适合首版 |
| ±240° hip 大量程 | ❌ 不抄 A1 | 给 cable 走线带来麻烦,首版 ±150° 足够 |
| 33.5 Nm 三关节同扭矩 | ❌ 不抄 A1 | 浪费在 abad/hip 上,膝偏紧;Mini Cheetah 18/18/28 路线更经济 |

---

## 8. 与下游 spec 的对接

| 下游 spec | 当前值 (v2) | 本调研建议(v3 目标值) | 触发条件 |
|---|---|---|---|
| `specs/leg-geometry.yaml` `links.femur.length_mm` | 80 | **200** | M1 启动 v3 时 |
| `specs/leg-geometry.yaml` `links.tibia.length_mm` | 70 | **200** | 同上 |
| `specs/leg-geometry.yaml` `links.hip_abductor.length_mm` | 25 | **80** | 同上 |
| `specs/leg-geometry.yaml` joint angle limits | 待补 | 见 §6 锚点 4 | 立即可补(本调研产物) |
| `specs/actuator-spec.md`(M1-actuator-selection,未创建) | n/a | abad/hip ≥ 24 N·m,knee ≥ 36 N·m,21 rad/s,≤10:1 减速 | M1-actuator-selection 启动时 |

---

## 9. 归档文件清单

```
output/M0-reference-survey/
├── reference-survey.md                    ← 本文档
└── snapshots/
    ├── mini_cheetah_dynamics.h            ← MIT Mini Cheetah 官方仿真模型(L8-L114),腿长 / 减速比 / 质量 / 转动惯量金标准
    └── unitree_a1.urdf                    ← Unitree A1 官方 ROS URDF,链长 / 限位 / 扭矩限金标准
```

> ⚠ **STEP 文件未归档**。MIT 没在 mit-biomimetics 公开 Mini Cheetah 完整 STEP;A1 同样不公开 STEP(URDF 里也只用 placeholder mesh)。Cheetah 3 完全闭源。
> 替代方案:已归档 URDF / C++ 头作为"尺寸链 + 惯量"的金标准,等价信息密度 ≥ STEP。后续若 M1 阶段需要可视参考件,可用 URDF + STL(unitreerobotics/unitree_ros 自带 dae mesh)直接载入 build123d 做对比。

---

## 10. 引用

1. Katz, B., Di Carlo, J., Kim, S. *Mini Cheetah: A Platform for Pushing the Limits of Dynamic Quadruped Control.* ICRA 2019.
2. Katz, B. *A Low Cost Modular Actuator for Dynamic Robots.* MIT MS Thesis, 2018. <https://dspace.mit.edu/handle/1721.1/118671>
3. Wensing, P. M. et al. *Proprioceptive Actuator Design in the MIT Cheetah.* IEEE T-RO 2017.
4. Bledt, G. et al. *MIT Cheetah 3: Design and Control of a Robust, Dynamic Quadruped Robot.* IROS 2018.
5. mit-biomimetics/Cheetah-Software, `common/include/Dynamics/MiniCheetah.h`. <https://github.com/mit-biomimetics/Cheetah-Software>
6. unitreerobotics/unitree_ros, `robots/a1_description/urdf/a1.urdf`. <https://github.com/unitreerobotics/unitree_ros>
7. Unitree A1 product page, joint torque 33.5 N·m / max joint speed 21 rad/s. <https://www.unitree.com/a1/>
