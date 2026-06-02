# 四足机器狗 — 左前腿 3-DOF v2

**版本**: v0.2（草案）· 2026-05-21
**所有人**: product_manager（小米）
**状态**: 🟡 PRD 草案 — 待 LF-MECH-1 几何 v2.0 与 OPEN-02 子 MCU 选型回填后升 v1.0
**前序**: [`prd/leg-2dof-v1.md`](leg-2dof-v1.md) · [`shared/plan-leg-lf-v2.md`](../shared/plan-leg-lf-v2.md)

---

## 用户故事

> 「在 v1 单腿（2-DOF / PWM / PETG）跑通全链路的基础上，把左前腿升到接近真实步态所需的能力：
>   3-DOF 可侧展、BLDC + FOC 力矩闭环、AS5047P 关节角反馈、CAN-FD 总线、
>   主控本地 IK + jerk 限幅，250 Hz 闭环，单腿 ≤ 70 g。
>   作为 v3 整机扩展（4 腿步态闭环）的最小验证单元。」

非目标：

- 不做整机（4 腿）—— 留给 v3。
- 不做步态层算法（trot / walk / pronk）—— 留给 v3。
- 不做能量回收 / 软触地等高阶特性 —— 与 v2 范围解耦。

## 功能要求

### 自由度与运动学

- **3-DOF 单腿**：hip_abduction（侧展）+ hip_pitch（俯仰）+ knee（膝）。
- 关节角范围（详细包络见 [`mechanical/specs/leg-geometry.yaml`](../domains/mechanical/specs/leg-geometry.yaml)）：
  - hip_abduction：±30°（v2 初始范围，待 LF-MECH-1 锁定）
  - hip_pitch：60°–120°（中位 90°，沿用 v1）
  - knee：0°–90°（沿用 v1）
- 运动学求解：主控本地解析 IK，3-DOF 闭式解 + jerk 限幅 + 三级降级（L1 软限幅 / L2 RSS 缩放 / L3 hold-pose）。

### 反馈与控制

- 每关节 1× **AS5047P 14-bit 磁编码器**，⌀6 H7 磁铁压入关节末端（同轴度 ≤ 0.25 mm）。
- 每腿 1× IMU（沿用 MPU6050，I²C；用于姿态前馈）。
- 控制环 **250 Hz 闭环**（v1 为 50 Hz 开环），主控发期望关节角 + 前馈力矩，子 MCU 负责 FOC 与电流环。

### 通讯

- **CAN-FD 2 Mbps**，主控 ↔ 腿子 MCU。帧定义最终化由 firmware 落 [`firmware/specs/can-fd-frames.md`](../domains/firmware/specs/can-fd-frames.md)。
- 腿端 ↔ 躯干互连：双 FFC（Power 层 + Signal 层分层走线，避免 BLDC 桥与 SPI 共地干扰）。

### 物理与功率

- 单腿机械活动质量 **≤ 70 g**（不含躯干侧 driver）。
- 单腿持续功耗预算：≤ 30 W @ 24 V（站立保持），峰值 ≤ 80 W（动态步态阶跃）。
- 工作温度：-10 ~ 60 ℃（与 v3 整机环境一致）。

## 选型约束（DEC- 锁定决策）

下列 7 项决策已在头脑风暴 + 各域 RFC 中锚定，本 PRD **直接引用**，不再在选型层重新评估。变更需走 ECO（`shared/eco-*.md`）并反向影响 [`plan-leg-lf-v2.md`](../shared/plan-leg-lf-v2.md) 排期。

| ID | 决策 | 依据来源 |
|---|---|---|
| **DEC-01** | 总线架构 = (c) 分腿 4 子 MCU + CAN-FD（与 (a) 集中式 12-in-1、(b) 经典 CAN 横向比较后择优） | [`encoder-arch-bom/arch-bom.md`](../domains/electronics/output/encoder-arch-bom/arch-bom.md) — 比 (b) 仅贵 ¥7.5/台 拿到 5× 带宽 |
| **DEC-02** | 关节编码器 = AS5047P（14-bit SPI，AEC-Q100，FOC 标配） | 同上文档 — MT6701 留作 -72% 成本备选，v2 不启用 |
| **DEC-03** | Driver 拓扑 = body-side 12-in-1 + 双 FFC（Power+Signal 分层） | [`drive-relocation-v1`](../domains/electronics/output/drive-relocation-v1/) — 把 BLDC 驱动从腿端搬到躯干侧，腿端只剩子 MCU + 编码器，便于减重 + 散热 |
| **DEC-04** | tibia 材料 = 7075-T6 CNC（v2 阶段不引入 CFRP） | [`leg-cf-shank-decision.md`](leg-cf-shank-decision.md) §5 — 风险匹配、疲劳曲线已知、Gate 1（D7+D8）通过 |
| **DEC-05** | 几何 spec 单一信源 = [`leg-geometry.yaml`](../domains/mechanical/specs/leg-geometry.yaml)，扩 3-DOF 升 v2.x | mechanical（Dave）作为机械几何 owner |
| **DEC-06** | DLS（Damped Least Squares）不做（v2 单腿原型范围内） | [`dls-trigger-rate`](../domains/simulation/output/dls-trigger-rate/) — 三场景触发率 < 5%，真实痛点是舵机/电机饱和而非 IK 奇异 |
| **DEC-07** | jerk 限幅 = 14000 rad/s³/joint，50000 rad/s³ aggregate | [`ik-constraints-spec`](../domains/firmware/output/ik-constraints-spec/) |

> **未决项**（不阻塞 PRD 立项，跟踪在 plan §4）：腿子 MCU 选型（OPEN-02）、子↔主 IK 任务划分（OPEN-03）、hysteresis 双重触发仲裁（OPEN-01）。落地后回填本 PRD v1.0。

## 验收清单

> 验收颗粒度对齐 v1 PRD：每条都对应一个产物链接 + 状态。**全部勾选** = PRD 可冻结至 v1.0，进入 v3 整机扩展立项。

### 设计与建模

- [ ] **几何**：`mechanical/specs/leg-geometry.yaml` v2.0（含 hip_abduction link/joint）冻结
- [ ] **CAD**：femur / tibia / hip_bracket v2 STEP + GLB（铝制件 3 个壁厚梯度并存以备 D1 选型）
- [ ] **URDF**：`simulation/models/leg_left_v2.urdf`（消费几何 v2.0，与 CAD 一致性 lint 通过）

### 电子

- [ ] **主控板原理图**：主 MCU + CAN-FD 收发器 + AS5047P×3 SPI（KiCad 源 + SVG）
- [ ] **腿子板原理图**：子 MCU + 3× FOC 三相桥 + 电流采样（KiCad 源 + SVG）
- [ ] **互连规范**：双 FFC connector PN + pinmap 定稿（`electronics/specs/leg-ffc-interconnect.md`）
- [ ] **BOM**：v2 单腿 BOM 落 1k MOQ 实价（vs v1 增量 ≤ 预算）

### 固件与算法

- [ ] **IK 常量**：jerk 限幅 + 三级降级实现到 `firmware/src/leg_ik_runtime.c`
- [ ] **CAN-FD 帧定义**：`firmware/specs/can-fd-frames.md` 与 simulation `ik-interface-design` 对齐
- [ ] **FOC 闭环**：子 MCU 上 AS5047P 闭环 + 电流环（台架 1 关节静态保持力矩误差 ≤ 5%）
- [ ] **主控 IK 运行时**：3-DOF 闭式解 + jerk 限幅，250 Hz 周期内完成

### 仿真与测试

- [ ] **仿真预演**：PyBullet 单腿台架站立 → 抬腿 → 收腿 5 周期
- [ ] **实测台架**：firmware e2e 跑通同样动作，关节角误差 vs URDF 模型 ≤ 2°
- [ ] **测试报告**：站立保持 / 抬腿 / 收腿 / 抗跌落 4 项通过（`integration/output/.../bench-report/`）

### 跨域一致性

- [ ] **contract lint** 通过（assembly.json / connectivity.json / wiring.json 三件套与 BOM、CAD 一致）
- [ ] **成本汇总**：v2 单腿成本 + 4 腿外推（vs v1 增量分布）
- [ ] **完工报告**：`shared/reports/log.md` 追加 v2 单腿台架 e2e 完成记录

## 与 v1 的差异（PM 视角速览）

| 维度 | v1 (2-DOF) | v2 (3-DOF) | 性质 |
|---|---|---|---|
| DOF | 2 | 3（+ hip_abduction） | **增量** |
| 执行器 | 2× MG996R PWM | 3× BLDC + FOC（躯干侧 driver） | **替换** |
| 反馈 | IMU only | IMU + 3× AS5047P SPI | **增强** |
| 总线 | PWM 直驱 | CAN-FD 2 Mbps | **替换** |
| 控制环 | 50 Hz 开环 | 250 Hz 闭环 | **质变** |
| 结构 | PETG 全打印 | 7075-T6 CNC（hip_bracket 仍 PETG 打样） | **替换** |
| 单腿质量 | 88 g | ≤ 70 g | **指标下移** |

> v1 跑通了"全链路最小闭环"，v2 跑通"接近真实步态所需的执行器/反馈/总线/控制带宽"。v3 才进入"4 腿 + 步态算法"。

## 参考渲染 / mood board

> **用途**：本节给 LF-MECH-7 Layer B（[`shared/leg-mech-verify-pipeline.md`](../shared/leg-mech-verify-pipeline.md) §4，cad-vision-verify Mode 2 Classic）+ Layer D 美学 gate（[`shared/leg-mech-build-process.md`](../shared/leg-mech-build-process.md) §6）提供"v2 单腿大致应该长什么样"的视觉对照锚点。
> **范围声明**：仅做**形态 / 比例 / 关节布置**对照，**不要求精确尺寸**，**不进 [DEC- 决策表](#选型约束dec-锁定决策)**。任何尺寸冲突以 [`mechanical/specs/leg-geometry.yaml`](../domains/mechanical/specs/leg-geometry.yaml) v2.0 为准（DEC-05）。
> **Phase 0 卡门**（LF-PRD-3，2026-05-23 deadline）：本节配对 [`refs/style_anchor.md`](refs/style_anchor.md)（正向锚）+ [`refs/anti_patterns.md`](refs/anti_patterns.md)（反面例），**用户在飞书 ✅ 之后**才允许下游 Phase 1 / LF-MECH-design-1 启动。

### 形态对标（必采）

| # | 图 | 关注点 |
|---|---|---|
| 1 | ![Mini Cheetah](refs/mini_cheetah_leg.jpg) | 髋侧展电机（同轴大盘）+ 髋俯仰 + 膝三段腿；铝制结构、足端橡胶半球；hip 模组沿躯干轴向并排 |
| 2 | ![Unitree A1](refs/unitree_a1_leg.jpg) | 单腿 3-DOF 同源拓扑；股 / 胫长比例、足端形态、整腿与躯干的视觉占比 |

### 视觉锚点（Layer B 评分参考）

cad-vision-verify 渲染的 7-view 截图，**接近以下形态**视为视觉 PASS（≥ 80 分），偏离明显（如出现"长方块腿"、关节同轴度失真、股胫比例倒挂）视为 FAIL：

- **三段式分明**：hip_abductor / femur / tibia 三段视觉上是独立结构件，不是一根直棍。
- **关节集中**：3 个旋转关节中心点清晰可辨，电机/编码器盘明显。
- **股胫比例**：femur ≈ tibia 长（v2 几何 80 mm vs 70 mm），不允许出现一段明显长出 2× 的畸形。
- **足端有终止特征**：tibia 末端有半球/凸台,不是切平的方棍头。

### 来源 & fair use

- `refs/mini_cheetah_leg.jpg` — MIT Biomimetic Robotics Lab 主页轮播图。来源：<https://biomimetics.mit.edu/static/carousel_1-e9b9c70b233760e361581e27d94c8b5e.jpg>。**Fair use for internal design reference only**，不做对外发布、不做产品宣传素材。
- `refs/unitree_a1_leg.jpg` — Unitree A1 产品页公开渲染图。来源：<https://oss-global-cdn.unitree.com/static/2674fb4031bd41f6ba43a556d71ef358_1094x1042.png>（已 transcode 至 JPEG）。**Fair use for internal design reference only**。

> **诚实边界**：以上两张为四足整机视图（非"单腿独立"特写）；选用整机视图是为了让评分时能看到 hip 关节相对躯干的安装方位与"三段式分明"的整体语义。**不使用 AI 生成的占位渲染**——5/21 的"长方块腿"事故就是占位图被当成最终设计的反例。

### 风格锚 + 反面例（LF-PRD-3 必读）

| 文件 | 内容 |
|---|---|
| [`refs/style_anchor.md`](refs/style_anchor.md) | 正向风格关键词 ≤ 200 字（曲面/工业感/CNC 铝本色/QDD 大盘/桁架减重/橡胶足端）+ **用户飞书 ✅ 签字槽位** |
| [`refs/anti_patterns.md`](refs/anti_patterns.md) | 反面例 ≥ 1 张：v2.0-α 几何体演示 `LF-MECH-asm-preview/leg_v2_iso.png`("长方块腿"事故现场)+ 7 项通用禁忌 |

> **Gate 规则**：LF-MECH-7 Layer B / Layer D 评分时，须同时引用 style_anchor 关键词作为 PASS 判据 + anti_patterns 7 项禁忌作为 FAIL 一票否决。

### 后续

- LF-MECH-7（Dave）从本目录拷贝到 `domains/mechanical/output/LF-MECH-7-verify/layer_b/references/`，作为 `contract.yaml#visual_verification.reference_images_required` 的输入；**同步**拷 `style_anchor.md` + `anti_patterns.md`。
- 工业设计草图（可选 `design_sketch.jpg`）暂缺；如 v2.x 阶段产出再补，**非 v0.2 升版阻塞项**。

## 风险与开放项

- **R1 — 7075 打样延期**：备件方案 = PETG 件先验证控制环（无负载），不阻塞 firmware 进度。
- **R2 — 子 MCU 缺货**：硬件需在 OPEN-02 选型时给 ≥ 2 个 footprint 兼容的方案。
- **R3 — SPI 与 BLDC 共地干扰**：硬件做单点星地 + 屏蔽线（已记入 `encoder-feedback-comparison`）。
- **R4 — PRD 变更**：任何 OPEN-* 落地若推翻 DEC-* 中的某项，需起 ECO 反向影响排期。
- **未决项**（不阻塞）：OPEN-01 / OPEN-02 / OPEN-03，跟踪在 [`plan-leg-lf-v2.md`](../shared/plan-leg-lf-v2.md) §4。

## 下一步（v3 预告）

- 腿型 ×4 复制 → 整机
- 步态算法层（trot / walk / pronk）+ MPC 控制
- 整机减重 spike：方案 B（CFRP 板/管 + 铝接头），见 [`leg-cf-shank-decision.md`](leg-cf-shank-decision.md) §5 v3 路径
- 整机能耗 / 续航闭环测试

---

**变更记录**

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-21 | v0.1 | 初稿。基于 v1 PRD 结构 + `shared/plan-leg-lf-v2.md` 收口的 7 项 DEC- 决策。OPEN-* 与执行细节（deadline / 子任务拆分）保留在 plan，不进 PRD。 |
| 2026-05-21 | v0.2 | 响应 plan v1.2 §11.5 范围微调,新增 §7 参考渲染 / mood board(Mini Cheetah + Unitree A1 公开图各一张),给 LF-MECH-7 Layer B 视觉评分一个"接近这种形态就 PASS"的锚点。声明仅做形态对照、不要求精确尺寸、不进 DEC- 决策表。图片落 `prd/refs/`,Dave 从此拷到 `domains/mechanical/output/LF-MECH-7-verify/layer_b/references/`。 |
| 2026-05-21 | v0.2.1 | LF-PRD-3 Phase 0 卡门收口：§7 加 `refs/style_anchor.md`(正向风格关键词 + 用户飞书签字槽位) + `refs/anti_patterns.md`(v2.0-α 几何体反面例 + 7 项通用禁忌)，把 LF-PRD-1 v0.2 mood board 段并入。下游 Phase 1 / LF-MECH-design-1 启动须等用户在飞书 ✅ 风格锚。 |
