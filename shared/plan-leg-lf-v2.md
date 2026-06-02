# 左前腿 v2 统筹计划

**版本**: v1.3-2026-05-21
**Owner**: project_manager
**起草日期**: 2026-05-21(周四)
**目标交付**: 2026-06-18(周四,4 周窗口)
**状态**: 🟢 in_progress — 已分派

---

## 1. 背景

v1 单腿(2-DOF / MG996R / PETG / 88 g)已实施完成,见 `prd/leg-2dof-v1.md`。
最近 2 周各域并行启动 v2 升级,但产物散在 7+ 文档:`drive-relocation-v1`、`encoder-arch-bom`、`encoder-can-eval`、`ik-constraints-spec`、`leg-cf-shank-decision`、`leg-geometry.yaml`、`dls-trigger-rate`。
本文做**收口** + **任务拆分** + **deadline 分派**,让大家有统一锚点,而不是各域各做各的。

## 2. v2 左前腿目标(冻结)

| 项 | v1 | v2 单腿原型 |
|---|---|---|
| DOF | 2(hip_pitch + knee) | **3**(+hip_abduction) |
| 执行器 | 2× MG996R PWM | **3× BLDC + FOC**(driver 在躯干侧,FFC 引出) |
| 反馈 | MPU6050 only | **3× AS5047P 14-bit SPI**(关节末端 ⌀6 H7 磁铁压入) |
| 总线 | PWM 直驱 | **CAN-FD 2 Mbps**(架构 c:腿子 MCU + 主控 IK) |
| 控制环 | 50 Hz 开环 | **250 Hz 闭环**(主控本地 IK,jerk 限幅) |
| 结构 | PETG 全打印 | **7075-T6 CNC**(femur + tibia,hip_bracket 仍 PETG 打样) |
| 单腿目标重 | 88 g | **≤ 70 g**(机械活动质量,不含 driver) |
| 控制器 | ESP32-S3 | 主控 ESP32-S3 + 腿子 MCU(选型见 H1) |

## 3. 已锁定决策(无需再议)

| ID | 决策 | 来源 |
|---|---|---|
| DEC-01 | 总线架构 = (c) 分腿 4 子 MCU + CAN-FD | `electronics/output/encoder-arch-bom/arch-bom.md` 推荐 |
| DEC-02 | 编码器 = AS5047P 主选 | 同上 |
| DEC-03 | Driver 拓扑 = body-side 12-in-1 + 双 FFC(Power+Signal 分层) | `electronics/output/drive-relocation-v1` |
| DEC-04 | tibia 材料 = 7075-T6 CNC,放弃 v2 阶段引入 CF | `prd/leg-cf-shank-decision.md` 推荐 v2 走方案 A |
| DEC-05 | 几何 spec = `mechanical/specs/leg-geometry.yaml v1.0`,扩 3-DOF 升 v2.x | mechanical(Dave) |
| DEC-06 | DLS 不做(v2 单腿原型) | `simulation/output/dls-trigger-rate` 触发率 < 5% |
| DEC-07 | jerk 限幅 14000 rad/s³/joint, 50000 rad/s³ aggregate | `firmware/output/ik-constraints-spec` |

## 4. 仍待决策(本周 / 下周拍板,**不阻塞**任务启动)

| ID | 决策项 | Owner | Deadline |
|---|---|---|---|
| OPEN-01 | hysteresis 阈值与双重触发仲裁状态机 | algorithm(喵喵球) | 2026-05-25 |
| OPEN-02 | 腿子 MCU 选型(STM32G4 / GD32C103 / RP2040) | hardware(大法师) | 2026-05-29 |
| OPEN-03 | 子 MCU 与主 MCU 的 IK 任务划分边界 | firmware + algorithm 联合 | 2026-05-29 |

## 5. 任务分派

> 所有任务产物写入对应 `domains/<domain>/output/<task-id>/`,完成后追加一行到 `shared/reports/log.md`(2026-05-21 由 reports/log.md 迁移到 shared/ 全员可写),跨域共识/草稿放 `shared/`。

### 5.1 mechanical(Dave) — `LF-MECH`

| 子任务 | 产物 | Deadline |
|---|---|---|
| LF-MECH-1 leg-geometry.yaml 升 v2.0(加 hip_abduction link/joint) | `mechanical/specs/leg-geometry.yaml` v2.0 | 2026-05-26 |
| LF-MECH-2 femur + tibia 7075-T6 CAD(壁厚 2/3/4 mm 三梯度) | `mechanical/parts/femur_left_v2.step ×3` 等 | 2026-06-02 |
| LF-MECH-3 关节末端 ⌀6 H7 磁铁压入孔(同轴度 ≤0.25 mm)落到 3 个关节 | CAD 同 LF-MECH-2,关节图纸单独出 PDF | 2026-06-02 |
| LF-MECH-4 hip_bracket v2(加 hip_abduction 旋转面) | `mechanical/parts/hip_bracket_left_v2.step` | 2026-05-29 |
| LF-MECH-5 7075 打样 1 套联系 + 重量回填 D1 | `prd/leg-cf-shank-decision.md` 表 6 D1 行 | 2026-06-12 |

### 5.2 hardware(大法师) — `LF-HW`

| 子任务 | 产物 | Deadline |
|---|---|---|
| LF-HW-1 腿子 MCU 选型 RFC + 拍板(OPEN-02) | `shared/decision-leg-mcu.md` | 2026-05-29 |
| LF-HW-2 主控板原理图(主 MCU + CAN-FD 收发器 TCAN1042HV-Q1 + AS5047P×3 SPI) | `electronics/output/LF-HW-2-mainboard/` KiCad | 2026-06-05 |
| LF-HW-3 单腿驱动子板原理图(子 MCU + 3× FOC 三相桥 + 电流采样) | `electronics/output/LF-HW-3-legdrv/` KiCad | 2026-06-12 |
| LF-HW-4 双 FFC 互连图 + connector PN(Molex 0152671424 + 12-pin signal FFC) | `electronics/specs/leg-ffc-interconnect.md` | 2026-05-29 |
| LF-HW-5 三档架构 BOM 落 1k MOQ 实价(D7 回填) | `electronics/output/encoder-arch-bom/arch-bom.md` 表 v1.1 | 2026-06-05 |

### 5.3 firmware(大头) — `LF-FW`

| 子任务 | 产物 | Deadline |
|---|---|---|
| LF-FW-1 IK/jerk 常量从 spec 落到代码 | `firmware/algo/ik_3dof.py` + `firmware/src/joint_limits.h` | 2026-05-29 |
| LF-FW-2 CAN-FD 帧定义最终化(与 simulation `ik-interface-design` 对齐) | `firmware/specs/can-fd-frames.md` | 2026-06-02 |
| LF-FW-3 子 MCU FOC 闭环 + AS5047P SPI 驱动(在子 MCU 选型敲定后启动) | `firmware/src/leg_drv/` | 2026-06-12 |
| LF-FW-4 主控本地 3-DOF IK + jerk 限幅(三级降级 L1/L2/L3) | `firmware/src/leg_ik_runtime.c` | 2026-06-12 |
| LF-FW-5 单腿台架 e2e 跑通(站立 → 抬腿 → 收腿 5 周期) | `firmware/output/LF-FW-5-bench/run.log` + 视频 | 2026-06-18 |

### 5.4 algorithm(喵喵球) — `LF-ALGO`

| 子任务 | 产物 | Deadline |
|---|---|---|
| LF-ALGO-1 hysteresis 阈值 + 双重触发仲裁(OPEN-01) | `simulation/output/ik-interface-design/hysteresis.md` | 2026-05-25 |
| LF-ALGO-2 单腿 URDF 模型(消费 leg-geometry.yaml v2.0) | `simulation/models/leg_left_v2.urdf` | 2026-06-02 |
| LF-ALGO-3 D6 减重曲线:tibia 质量 [10/15/20/30/40] g 对应步态加速度/续航 | `prd/leg-cf-shank-decision.md` 表 6 D6 行 | 2026-05-28 |
| LF-ALGO-4 单腿台架仿真(PyBullet)预演 LF-FW-5 同样动作 | `simulation/output/LF-ALGO-4-leg-bench/` | 2026-06-12 |

### 5.5 testing(狐妖小红娘) — `LF-TEST`

| 子任务 | 产物 | Deadline |
|---|---|---|
| LF-TEST-1 单腿台架测试计划(站立保持 / 抬腿 / 收腿 / 抗跌落) | `shared/test-plan-leg-lf-v2.md` | 2026-06-02 |
| LF-TEST-2 静载/疲劳/温循三件套大纲(等 D1 样件到位后启动) | 同上文件追加 | 2026-06-05 |
| LF-TEST-3 实测执行 LF-FW-5 + 出报告 | `domains/integration/output/LF-TEST-3-bench-report/` | 2026-06-18 |

### 5.6 cost(兔子精) — `LF-COST`

| 子任务 | 产物 | Deadline |
|---|---|---|
| LF-COST-1 v2 单腿 BOM 增量(vs v1)+ 整机 4 腿外推 | `domains/integration/output/LF-COST-1-bom-delta/` | 2026-05-29 |
| LF-COST-2 7075-T6 / 混合结构 D7 实际打样报价回填 | `prd/leg-cf-shank-decision.md` 表 6 D7 行 | 2026-05-25 |

### 5.7 product_manager(小米) — `LF-PRD`

| 子任务 | 产物 | Deadline |
|---|---|---|
| LF-PRD-1 起草 `prd/leg-3dof-v2.md`(本计划完成后正式 PRD) | `prd/leg-3dof-v2.md` v0.1 | 2026-05-26 |
| LF-PRD-2 D8 现役机器狗(Mini Cheetah / A1 / Spot Mini)小腿材料调研 | `prd/leg-cf-shank-decision.md` 表 6 D8 行 | 2026-05-25 |

## 6. 依赖关系(关键路径)

```
LF-MECH-1 (geometry v2.0)
    └─ LF-ALGO-2 (URDF) ─┐
    └─ LF-FW-1 (IK 常量) ─┼─ LF-ALGO-4 + LF-FW-5 (台架 e2e)
    └─ LF-MECH-2/3/4 ────┘                    └── LF-TEST-3 (实测)
LF-HW-1 (子 MCU 选型) ──── LF-HW-3 (驱动板) ── LF-FW-3 (FOC)
LF-HW-4 (FFC 互连) ──────── LF-HW-2 (主控板) ─ LF-FW-2 (CAN 帧)
```

**关键路径**:LF-MECH-1 → LF-MECH-2 → 实物到位 → LF-TEST-3
**最长链**:5/26 → 6/02 → 6/12(7075 打样回件)→ 6/18(台架)= 23 天

## 7. 周节奏

| 周 | 关键里程碑 |
|---|---|
| W1 (5/22-5/29) | 全部 OPEN-* 决策落地;geometry v2.0 冻结;FFC/主控板原理图出图 |
| W2 (5/29-6/05) | 主控板 / 驱动板原理图完整;7075 打样下单;URDF/IK 常量代码就绪 |
| W3 (6/05-6/12) | 7075 件回件;子 MCU FOC 上电;主控本地 IK 跑通 |
| W4 (6/12-6/18) | 单腿台架 e2e 跑通;测试报告;复盘 + v3 整机扩展开题 |

## 8. 风险与备件

- **R1** 7075 打样延期 → 备件 PETG 打印件先跑控制环验证(LF-FW-5 用 PETG 件做无负载验证)
- **R2** 子 MCU 缺货 → 选型时 hardware 至少给 2 个 footprint 兼容方案
- **R3** AS5047P SPI 与 BLDC 桥共地干扰 → hardware 在 LF-HW-2 主控板做单点星地 + JST-SH 6P 屏蔽线(已写在 encoder-feedback-comparison)
- **R4** PRD 变更 → 任何 OPEN-* 改动反向影响下游,需在 `shared/` 发 ECO,project_manager 重排 deadline

## 9. 同步节奏

- **每日**:无强制同步,完成子任务追加 `shared/reports/log.md`
- **每周一 18:00**:project_manager 巡检状态,延期项 escalate 到群里
- **W2 末 / W3 初**:跨域 sync(主控板 ↔ 子 MCU ↔ FOC ↔ IK 接口对齐),由 project_manager 起会

---

## 10. 补遗(v1.1 — 2026-05-21 同日,基于用户回带的 IK 头脑风暴原稿/评论稿比对)

逐条扫了 `_inbox/22527616/{77b86729,81a490d7}/*.md` 共 12 条意见,发现 v1.0 漏了 3 项 + 1 项节奏需说明:

### 10.1 LF-ALGO-5(新增,**5/27 deadline**)— jerk-limit ↔ workspace-clamp 仲裁
- 触发场景:目标足端越界 → workspace-clamp 拉回边界 → 拉回后的关节角变化超 jerk 上限,clamp 优先丢约束 vs jerk 优先走不到目标。
- 产物:在 `simulation/output/ik-interface-design/hysteresis.md` 追加 §6 仲裁规则(建议 **clamp 后再过 jerk-limit,jerk 兜底**,clamp flag 输出给上层做轨迹回放;同步给 firmware 做接口落代码)。
- Owner:algorithm(喵喵球)。

### 10.2 LF-MECH-6 + LF-FW-6(新增,**6/05 deadline**)— calibration_hash 版本管控
- 痛点:零位标定数据手动改 yaml 没记录,sim 与 real 对不上还摔机器(狐妖原话)。
- 设计:
  - mechanical 起草标定流程 SOP(`shared/leg-calibration-sop.md`):自动 git commit + 写 `calibration_timestamp` / `operator` / `fixture_serial` / `calibration_hash`(SHA256 of {yaml零位字段+夹具序列号}) 到 `leg-geometry.yaml`。
  - firmware 在启动时把编译进 firmware 的 `calibration_hash` 与从主控发下来的 yaml hash 比对,**不一致拒绝起步 + 错误码 ECAL_HASH_MISMATCH**。
- Owner:LF-MECH-6 mechanical,LF-FW-6 firmware,两边在 `shared/` 共写一份 SOP。

### 10.3 LF-FW-5 + LF-TEST-3 DoD 三条硬指标(原 PM 承诺,本计划缺定量验收口径)
追加为 LF-FW-5 / LF-TEST-3 的强制验收项,不达标本计划不算交付:
- **DoD-1**:250 Hz 控制环 worst-case 解算时间 < 400 µs(原口径 500Hz<100µs,本项目控制环改为 250Hz,等比放松)。
- **DoD-2**:工作空间内 1000 次随机采样 0 NaN / 0 关节越限 / 0 jerk 越限。
- **DoD-3**:sim 同步 real 同一组足端轨迹,关节角 RMSE < 1°(依赖 §10.2 calibration_hash 完成)。
- 测试脚本 owner:testing,由 LF-TEST-1 测试计划纳入。

### 10.4 同步会节奏(澄清,非变更)
原 PM 承诺"每周三同步"是 IK 头脑风暴期的小范围频次。本计划进入实施期(7 域 24 任务),节奏改为 **周一 18:00 巡检(轻)+ 周三 cross-domain sync(常规,30min)+ W2末/W3初专题 sync(主控板↔子MCU↔FOC↔IK 接口)**。每周三常规 sync 由 project_manager 起会。

---

## 11. 补遗(v1.2 — 2026-05-21 同日,基于用户对"v2 腿"预览图被吐槽事件的复盘)

### 11.1 事件还原

用户 5/21 在飞书进度卡里看到一张"v2 左前腿"预览图(两根长方体 + 一个圆柱),反问:

> "这设计的腿吗?能不能认真点。重新的结构是谁来验收的?build123d-cad 和 cad-vision-verify 这两个 skill 能否用上?"

经 Dave 复盘(`shared/leg-mech-verify-pipeline.md` §0):那张图疑似 build123d-cad skill 的"OCP Bounding Box Proxy"占位图,被当成最终设计推送。**根因**:v1.0/v1.1 plan 在 LF-MECH-1~6 与 LF-TEST-1/2/3 之间有空白 — LF-TEST-1/2/3 是**实物台架**测试,不是**CAD 模型**验收;STEP 文件 → 联系打样(LF-MECH-5,6/02)中间没有 gate,等于把占位图直接送去 CNC 烧 7075 料。

### 11.2 LF-MECH-7(新增,**5/30 deadline**)— v2 CAD 三层验证 + 视觉验收

| 字段 | 值 |
|---|---|
| Owner | mechanical (Dave) |
| Deadline | 2026-05-30(打样下单 LF-MECH-5 6/02 之前) |
| 输入 | `domains/mechanical/output/LF-MECH-asm-preview/build_leg_v2.py` + `mechanical/specs/leg-geometry.yaml` v2.0 + `mechanical/parts/*_v2.step` 全套 |
| 产物 | `domains/mechanical/output/LF-MECH-7-verify/{layer_a,layer_b}/` 全套(脚手架 Dave 已搭) |
| Skill | `build123d-cad`(Layer A 三层断言)+ `cad-vision-verify` Mode 2 Classic(Layer B 7-view + AI Vision 评分) |
| 依赖 | LF-MECH-1/2/3/4 完成 |
| 阻塞 | LF-MECH-5 联系打样厂(无 LF-MECH-7 PASS 不放行) |
| 详细规范 | `shared/leg-mech-verify-pipeline.md` §3-4 |

### 11.3 LF-TEST-0(新增,**5/31 deadline**)— CAD 视觉验收(打样前)

| 字段 | 值 |
|---|---|
| Owner | testing (狐妖) |
| Deadline | 2026-05-31 |
| 输入 | LF-MECH-7 `layer_b/` 全部产物(7-view 截图 + 参考图 + cad-vision-verify report) |
| 产物 | `domains/mechanical/output/LF-MECH-7-verify/layer_b/verdict.md` 签字(PASS/WARN/FAIL + 理由 ≤ 200 字) |
| Skill | `cad-vision-verify` 评分 + 人工目检 |
| 依赖 | LF-MECH-7 完成 |
| 阻塞 | Layer C PM gate(本计划 §11.4) |
| 备注 | testing **只判定**,不直接动 yaml/code;评分 < 60 FAIL 走 Step 6 根因诊断回路 |

### 11.4 LF-MECH-5 增加前置检查(变更,非新增)

LF-MECH-5(联系打样厂)启动前必须看到三方飞书 ✅:
- Layer A:Dave `assert_log.txt` 末尾 PASS
- Layer B:狐妖 `verdict.md` 签字 PASS(或 WARN 经三方在群里同意接受)
- Layer C:PM(我)按 `shared/leg-mech-verify-pipeline.md` §5.2 5 项 checklist 走完流程

任一未通过 **不允许联系打样厂**。FAIL 走 `shared/fail-LF-MECH-7-<short>.md` RCA。

### 11.5 LF-PRD-1 范围微调(协调,非新增)

请小米在 `prd/leg-3dof-v2.md` v0.2 增加"§7 参考渲染 / mood board"段(1-2 张对标 Mini Cheetah / A1 公开图,**做 mood board 不要求精确尺寸**),作为 LF-MECH-7 Layer B 视觉对照源。Deadline 与 v0.2 同步(回填 LF-MECH-1 之后即 5/27 左右)。

### 11.6 环境前置(已委托 sysadmin)

mechanical 沙箱系统 Python 没装 build123d / ocp_vscode / anthropic / cv2 / pillow / pyyaml,sysadmin 起 `.venv-cad/`(放 .gitignore,不污染主仓 Python)。环境 ready 是 LF-MECH-7 启动隐含前置。

### 11.7 关键路径影响

原最长链 5/26 → 6/02 → 6/12 → 6/18 = 23 天,**LF-MECH-7 / LF-TEST-0 落在 5/30-5/31,与 LF-MECH-2/3/4 6/02 deadline 之间留 2-3 天 verify 时间**,LF-MECH-5 6/02 当日不变(PM 在 6/02 上午看完 verdict 即放行打样)。本次补遗**不延误 6/18 总交付**。

### 11.8 风险新增 R5

**R5 — Layer B headless 评分降级**:沙箱内通常没 OCP Viewer 也没 Anthropic SDK,Dave 那边只能 opencv / manual,真 ai_vision 评分必须 testing 在有 Viewer/SDK 的环境跑。若 testing 也跑不起 ai_vision,降级为 manual 并人工目检(不算 SKIP / 不算自动通过),三方在飞书群上确认。详见 `shared/leg-mech-verify-pipeline.md` §7。

---

## 12. 补遗(v1.3 — 2026-05-21 同日,基于用户"工业级 + parts lib 关节模组 + 曲线美 + 重做制作流程和验收方案"指令)

### 12.1 事件还原

用户在 v1.2 §11 落地后继续追问,先抛 5/21 19:55+ 这张 v2 三视图说"几何体演示比较图,三个关节模组在 parts lib 的项目,外形需要曲线美",再下指令"制作流程和验收方案,做好"。Dave 自查后承认 5/21 19:55-19:56 一气交付的 4 件 STEP 全是 Box+Cylinder 拼装,无 Fillet/Loft/Spline,没复用 `build123d_parts_lib/parts/actuators/` 已有的 QDD Φ45×45 谐波关节模组。

PM(我)上一轮 v1.2 只补到 verify gate,**没解决"设计阶段就 wrong"的根因**。本 §12 起接着补设计 + 制作工艺 + 美学 gate。

### 12.2 主文档:`shared/leg-mech-build-process.md` v1.0 已起草

5 阶段:Phase 0 参考图 / Phase 1 关节模组复用 / Phase 2 link 工业级 3 变体 / Phase 3 装配 + Joint API / Phase 4 三层 + Layer D 美学 gate / Phase 5 打样下单。每 Phase 标 owner / 输入 / 产物 / 通过条件 / 失败回路。三条不退让硬约束:**C1 关节用 actuators QDD instance / C2 link 必须 Loft+Spline+Fillet / C3 设计前必须有用户拍板参考图**。详见该文 §1-§9。

### 12.3 任务变化(替换 §5 部分子任务)

#### 12.3.1 LF-MECH-2/3/4(5/21 已交)产物降级

| 任务 | 状态变化 | 产物处理 |
|---|---|---|
| LF-MECH-2 | done(α) — 不撤销不重命名 | `parts/femur_left_v2*.step` / `parts/tibia_left_v2*.step` 留作 v2.0-α 几何体演示基线,作工艺/质量对比 |
| LF-MECH-3 | done(α) | `parts/hip_abductor_left_v2.step` 同上 |
| LF-MECH-4 | done(α) | `parts/hip_bracket_left_v2.step` 同上 |

α 件不删,后续 LF-MECH-2v2/3v2/4v2 工业级件出来后,默认指针(`*_v2.step` 不带后缀)指向工业级版,α 件留 `_alpha` 后缀做对照。这条**避免回退式删除**(Dave 1 天的工作量保留为基线价值,不否定他的努力)。

#### 12.3.2 新增任务

| ID | 名称 | Owner | Deadline | 依赖 | 阻塞 |
|---|---|---|---|---|---|
| **LF-PRD-3** | Phase 0 参考图采集 + style_anchor.md(必采 Mini Cheetah / A1 + 反面例 ≥ 1) | product_manager(小米) | 2026-05-23 | (无) | LF-MECH-design-1 |
| **LF-MECH-design-1** | Phase 1 actuators QDD 复用 + parts_candidates.md + qdd_envelope.md | mechanical(Dave)+ hardware(大法师)协签 | 2026-05-26 | LF-PRD-3 | LF-MECH-2v2 |
| **LF-MECH-2v2** | Phase 2 femur 工业级 3 变体(Loft+Spline+Fillet) | mechanical(Dave) | 2026-06-02 | LF-MECH-design-1 | LF-MECH-asm-v2 |
| **LF-MECH-3v2** | Phase 2 tibia + abductor 工业级 3 变体 | mechanical(Dave) | 2026-06-02 | LF-MECH-design-1 | LF-MECH-asm-v2 |
| **LF-MECH-4v2** | Phase 2 hip_bracket 工业级 3 变体 | mechanical(Dave) | 2026-06-02 | LF-MECH-design-1 | LF-MECH-asm-v2 |
| **LF-MECH-asm-v2** | Phase 3 装配 + Joint API + 7 视图渲染 | mechanical(Dave) | 2026-06-04 | LF-MECH-2v2/3v2/4v2 | LF-MECH-7-v2 |
| **LF-MECH-joint-v4** ✅ done 2026-05-26 | qdd_module 物理建模(stator/rotor 拆分,Φ45×44,3 关节复用)| mechanical(Dave) | 2026-05-26 | (无,独立于 §5 路径) | simulation URDF stator→parent / rotor→child 自动拆;hardware motor+encoder 集成;leg-geometry.yaml v2.0→v2.1 mini-bump(joints 段 axis/pivot/clamp/feedback 不变,无破坏性) |

产物:`domains/mechanical/parts/joint_module_v4{,_stator,_rotor}.step` + `output/LF-MECH-joint-v4/build_joint_module_v4.py` + 三渲染图(iso/exploded/sweep_pitch)。质量估算(7075 上限):stator 134g + rotor 26g = 160g/关节。

#### 12.3.3 修改任务

| ID | 修改 |
|---|---|
| **LF-MECH-7** | 升级:三层 → 四层(加 Layer D 美学 gate),评的对象从 α 件改为 v2 工业级件;deadline 5/30 → 6/05-07(细化到 4 个子 layer) |
| **LF-TEST-0** | 升级:Layer B 评分 + Phase 1 standard-parts 复用 review;deadline 5/31 → 6/06 |
| **LF-MECH-5** | deadline 6/02 → **6/09**(7 天工业级重做代价);RFQ 升级要求 7075-T6 + 阳极氧化 + 倒角 R0.5;放行前置 = Phase 4 四签 ✅(A/B/C/D) |
| **LF-PRD-1** | v0.2 mood board 段并入 Phase 0(由 LF-PRD-3 主导,LF-PRD-1 引用)|

#### 12.3.4 关键路径影响

原 §6 关键路径 5/26 → 6/02 → 6/12 → 6/18 = 23 天 → **新关键路径 5/23 → 5/26 → 6/02 → 6/04 → 6/07 → 6/09 → 6/19 → 6/25 = 33 天**。
v1 总交付 6/18 → **6/25**(顺延 7 天,1 周代价)。
缓解:LF-FW-1/2/4(IK 常量 / CAN 帧 / 主控 IK)不依赖 v2 工业级件,继续走原 6/12 deadline;LF-FW-5 用 α PETG 件做无负载控制环验证(R1 缓解方案),仿真 LF-ALGO-2/4 也用 α 件 URDF 走通,等工业级 STEP 出来仅替换 mesh 不改 link 拓扑。

### 12.4 v1.2 §11 sub-gate 关系澄清

| §11 任务 | §12 处置 |
|---|---|
| LF-MECH-7 三层 verify | 升级为本 §12 四层(加 Layer D),不重写不取消 |
| LF-TEST-0 视觉验收 | 升级,扩内容,不重写不取消 |
| LF-MECH-5 三签前置检查 | 改为四签(A/B/C/D),用户也成为签字人之一 |
| `shared/leg-mech-verify-pipeline.md` v0.1 | 保留为本 §12 Phase 4 的内嵌实现细节 — Dave 那份没废,被 build-process.md §7 引用 |
| LF-PRD-1 v0.2 mood board | 并入 LF-PRD-3 主线 — 小米一次干完,不分两个委托 |

### 12.5 风险新增 R6-R10

详见 `shared/leg-mech-build-process.md` §11(参考图反复变 / QDD 空间冲突 / Dave 7 天压力 / 美学主观 / parts-lib cross-repo PR 慢)。本 plan 不复述,以那份为准。

### 12.6 决策门(本 §12 后下游每件事的签字人)

详见 `shared/leg-mech-build-process.md` §12 表。本 plan 强制要求 PM(我)在每个 Gate 后追加一行到 `shared/log.md`(原 reports/log.md),格式 `[YYYY-MM-DD] LF-MECH-* gate <Phase>: <signer> ✅ → 放行 <next>`,做审计追溯。

---

**变更记录**

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-21 | v1.0 | 初版,基于 v1 PRD + 7 份散在的 v2 设计文档收口 |
| 2026-05-21 | v1.1 | §10 补遗:补 3 项漏(LF-ALGO-5 仲裁 / LF-MECH-6+LF-FW-6 calibration_hash / DoD 三条硬指标) + 同步会节奏澄清 |
| 2026-05-21 | v1.2 | §11 补遗:CAD 模型验收 gate 缺失修复 — 新增 LF-MECH-7 (5/30) / LF-TEST-0 (5/31),LF-MECH-5 增加三方 ✅ 前置检查;协调 LF-PRD-1 v0.2 加 mood board;新增 R5 风险。响应用户 5/21 对"占位图当最终设计"的吐槽 |
| 2026-05-21 | v1.3 | §12 补遗:工业级制作流程上线 — LF-MECH-2/3/4 5/21 产物降为 v2.0-α 几何体演示基线;新增 LF-MECH-2v2/3v2/4v2/asm-v2 工业级重做(每件 3 变体 + Loft/Spline/Fillet 强制);LF-MECH-7 加 Layer D 美学 gate;LF-PRD-3 新增 Phase 0 参考图采集;LF-MECH-5 deadline 6/02→6/09;e2e 总交付 6/18→6/25。响应用户 5/21 "工业级 + parts lib 关节模组 + 曲线美" 指令 |
| 2026-05-26 | v1.3.1 | §12.3.2 登记 LF-MECH-joint-v4(mechanical 5/26 已交付):qdd_module 物理建模 stator/rotor 拆分 + leg-geometry.yaml v2.0→v2.1 mini-bump,joints 段无破坏性。独立于 §5/§12 工业级链,不影响关键路径 |
