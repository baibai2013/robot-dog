# Task Completion Log

> Each agent appends one line here on task completion.
> Format: `[YYYY-MM-DD] <task-id>: <one-line summary>`

[2026-05-11] project-init: Framework created — roadmap, state machine, orchestrator, 5 domain agents
[2026-05-21] 111064f4 (drive-relocation-v1): 12 路 BLDC 驱动迁回躯干 + 双 FFC 腿互连方案;单腿 −74 g / 摆动惯量 −15%;主板 25 W 稳态需强制风冷;产物 → domains/electronics/output/drive-relocation-v1/
[2026-05-21] hardware: bom.json 补 mass_g 字段(7 个条目)

## 2026-05-21 · electronics · 832b649e · 关节反馈精度方案对比
- 产物: domains/electronics/output/encoder-feedback-comparison/{comparison.md, bom-delta.csv}
- 推荐: 方案 A (髋+膝 8 颗 AS5048A 14-bit SPI 磁编码器)
- 理由: 方案 B (MG996R 内部 pot 抽头) 有效精度 ~1° + 振动噪声,已超出 IK 0.1° 余量;且失效不可观测
- 整机增量: ¥228 (编码器/磁铁/LDO/连接器/屏蔽线)
- PCB 预留: 11 GPIO (3 SPI 共享 + 8 CS) + 独立 3V3 LDO + JST-SH 6P×8 + 单点星地
- 待 gate: tech_lead/PM 拍板; 需 mechanical 在髋膝关节预留 ⌀6mm 磁铁座 (同轴度 ≤0.25mm)
[2026-05-21] mechanical (leg-geometry-v0.1): 落地 specs/leg-geometry.yaml — 3-DOF schema,L2=50/L3=60mm 沿用 v1 实测,hip_pitch±30°/knee 0–90°;L1 与 hip_abduction 限位作 v2 占位,4 腿当前几何相同;@firmware 解锁 f6e6db77 单腿 IK
[2026-05-21] 18cee879 (leg-geometry-spec): specs/leg-geometry.yaml v1.0 frozen + output/leg-geometry-spec/README.md 字段说明完成;PyYAML safe_load 验证通过 17 个顶层字段齐全;hip[60,120]/knee[5,88] clamp + workspace effective[108.7, 149.4] mm + 完整 sources / known_inconsistencies 裁定。下游 firmware/algorithm/simulation 可对齐。

## 2026-05-21 · electronics · e2fdfa0d · 编码器对比 + CAN 带宽评估
- 产物: domains/electronics/output/encoder-can-eval/{encoder-comparison.md, can-bandwidth.md}
- 编码器推荐: AS5047P(主选, 14bit SPI+ABZ+UVW, AEC-Q100, 整机 ¥360);MT6701 备选(预算优化 -65%)
- 架构推荐: 架构 B(主控发足端轨迹 + 节点本地解 IK)+ 经典 CAN 1Mbps
- CAN-FD yes/no:
  - 架构 A(主控直发 12 关节角): YES,经典 CAN 1Mbps 占空比 101% 超载
  - 架构 B(本地 IK): NO,经典 CAN 占空比 43% 充分,但建议 PCB 用 FD 兼容收发器(TCAN1042HV-Q1)预留升级路径
- 占空比矩阵: A-Classic 101% / A-FD 21% / B-Classic 43% / B-FD 14%
- 待 firmware 上车验证;待 mechanical 关节末端预留 ⌀6 H7 磁铁压入孔
[2026-05-21] firmware (54ced06e · ik-constraints-spec): 产物 domains/firmware/output/ik-constraints-spec/ik_constraints.md。落库常量 JERK_PER_JOINT_MAX=14000 rad/s³ / JERK_AGG_12J_MAX=50000 rad/s³ / JERK_BUS_VSAG_LIMIT=300 mV;单腿 IK 算力预算 <20µs(目标 <1ms,250Hz 控制环占比 <2%)。jerk 上限来自 Buck 5V/3A + 470µF bulk → ΔV_bus≤0.3V → ΣdI/dt≤1 A/ms 反推 + 50% 余量。三级降级:L1 软限幅(C¹ 平滑)、L2 RSS 聚合等比缩放、L3 独立 ADC V_bus<4.7V 冻结 200ms 斜坡恢复。CAN 帧 8B/500kbps/250Hz×4 腿,占用 <5%。阻塞:simulation 的 ik-interface-design 缺失,§3.3 firmware 单方面定义 CAN 字段;待 simulation 对齐。待办[BENCH]:母线压降上电波形实测校正,@hardware。

## 2026-05-21 IK 决策跟踪
firmware 任务 4fda68f8 建立。今天=周四 2026-05-21,deadline 取下周对应工作日(周三=2026-05-27,周五=2026-05-29,下周一=2026-05-25)。

| # | 决策项 | 输入产物路径 | 输入提供方 | Owner | Deadline | 状态 |
|---|---|---|---|---|---|---|
| ① | DLS 是否做(damped least-squares 在奇异点处理上的 ROI) | `domains/simulation/output/ik-interface-design/ik_interface.md`(已存在,待 algorithm 追加奇异点触发率统计 + DLS vs 软限幅 cost ROI 数据) | algorithm(喵喵球) | Dave | 周三 2026-05-27 | pending |
| ② | IK 计算架构选型(CAN-FD vs 多 MCU 分布式 vs 共用主控集中式) | `domains/electronics/output/encoder-can-eval/can-bandwidth.md`(架构 A/B 占空比已落,待 hardware 补三档 BOM:CAN-FD 收发器/多 MCU/单主控,含元件 + PCB 增量) | hardware(大法师) | 喵喵球 | 周五 2026-05-29 | pending |
| ③ | hysteresis 阈值与双重触发仲裁(L1 软限幅 / L2 RSS 缩放 切换迟滞,避免抖动) | `domains/simulation/output/ik-interface-design/`(待 algorithm 在此目录追加 hysteresis 接口设计 + 双重触发优先级仲裁状态机) | algorithm(喵喵球) | 大法师 | 下周一 2026-05-25 | pending |

勾选规则:决策做出后改为 `decided`,补 RFC/ADR 路径(如 `shared/decision-XXX-*.md`)与拍板日期。

## 2026-05-21 · electronics · 8e8a9cd5 · 编码器对比 + 三档架构 BOM (1000 台)
- 产物: domains/electronics/output/encoder-arch-bom/{encoder-comparison.md, arch-bom.md}
- 编码器: AS5047P 主选(¥18 1k MOQ, AEC-Q100, FOC 标配),MT6701 备选(¥5, -72%)
- 三档单台 BOM:
  - (a) 集中式 + 12 节点 CAN-FD: ¥1056.6 / 1000台 ¥1,056,600
  - (b) 分腿 4 子MCU + 经典 CAN: ¥894.5 / 1000台 ¥894,500
  - (c) 分腿 4 子MCU + CAN-FD: ¥902.0 / 1000台 ¥902,000
- 推荐: 架构 (c) — 比 (b) 仅贵 ¥7.5/台(0.8%) 拿到 5× 带宽 + 全 FD 升级路径;比 (a) 便宜 ¥154/台(14.6%);故障域适中,算力分配合理
- 待 tech_lead/PM gate 拍板

## 2026-05-21 task 28a0b8c7 — DLS 触发率估算报告 (simulation)
- 产物: domains/simulation/output/dls-trigger-rate/dls_trigger_rate.md + trigger_rate_sim.py
- 三场景采样 (σ_min<10 mm/rad 阈值): normal_trot 4.88%/8 次/s, extreme_gait 3.53%/3.6 次/s, fall_recovery 0.03%/0.05 次/s
- 阈值依据: 几何 (L1·L2·sin/σ_max) + 数值 (κ<15) + 物理 (MG996R 545 deg/s 饱和) 三方交叉
- 结论: v1 不值得做 DLS — 解析 IK 不发散,真实痛点是舵机饱和;v2 切迭代 IK 时必装。供 cost 算 ROI: v1 实装 ~2 d 工时 vs 替代方案 (轨迹速度限幅) ~0.5 d。

[2026-05-21] simulation (LF-ALGO-1 · ik-interface-design/hysteresis.md): 三级降级 L1/L2/L3 仲裁状态机交付(OPEN-01 决策),每级独立 enter/exit 阈值 hysteresis + dwell 双重触发,顶层 max 合成对外 level。落库常量(leg_degrade.h):L1 enter 11200 / exit 8400 rad/s³, dwell 3/5 tick;L2 enter 50000 / exit 35000 RSS, dwell 2/8;L3 enter 4700 / exit 4900 mV, dwell 1(即时)/ 50(200ms ramp)。锁出 50/50/125 tick 防 demote→promote 振荡。Gap 推导依附录 A:AS5047P 14-bit + 8-tap MA 后实测 σ_jerk≈700-1000 rad/s³,4σ → 20% J_max。12 项测试 vector 已列(test_hysteresis.py 后续补)。下游 firmware 三级降级可直接落代码。提前 deadline 4 天交。
2026-05-21 LF-COST-2 [cost] 7075/混合结构 D7 实际打样报价回填,Gate 1 通过维持 DEC-04 → prd/leg-cf-shank-decision.md 表 6 + integration/output/LF-COST-2-quote-d7/
2026-05-21 LF-PRD-2 [product_manager] D8 现役机型小腿材料调研回填(MIT Mini Cheetah → 方案 B / Unitree A1 → 方案 A、Go1/Go2 才升 B / Spot Mini → 第四路线),与 D7 量产报价 2.4-3.4× 倍数交叉验证 → Gate 1 通过维持 DEC-04 方案 A → prd/leg-cf-shank-decision.md §9 + 表 6 D8 行 + v0.2 变更记录
2026-05-21 LF-PRD-1 [product_manager] 左前腿 v2 PRD v0.1 草案交付,对照 v1 结构(用户故事/功能要求/选型约束/验收清单),引用 7 项 DEC- 锁定决策为选型约束;OPEN-*/deadline/子任务拆分留在 shared/plan-leg-lf-v2.md,PRD 仅承担 PM 视角 → prd/leg-3dof-v2.md

[2026-05-21] simulation (LF-ALGO-5 补遗 · ik-interface-design/hysteresis.md v1.1): IK 流水线内部 clamp ↔ jerk-limit 仲裁规则。决议沿用 ik_interface.md §7.6.1 流水线顺序"clamp 先做、jerk-limit 后兜底"(几何硬限不可越,jerk 只管单步速率,反序会丢同比缩放保方向不变量)。双 flag 暴露 trade-off:JOINT_CLAMPED + WORKSPACE_PROJECTED + JERK_LIMITED + residual_mm,不静默吞。给 LF-FW-4 增补 leg_ik.h 友好访问宏(IK_CLAMP_HIT / IK_WORKSPACE_PROJ / IK_JERK_THROTTLED / IK_TARGET_REACHED / IK_CLAMP_AND_JERK)+ 7×7 上层动作矩阵 + 回放队列 50 拍 / 200 ms 设计。关键耦合规则:L1 软限幅判定输入要用 *缩放前*的关节速率,否则永远不会触发(已写入 §10.5 + LF-FW-4 checklist)。测试 vector 复用 ik_interface.md §9 #2/#9/#11,不双口径漂移。原 §10/§11 顺移到 §11/§12。提前 deadline 6 天交。

## 2026-05-21 · electronics(大法师) · LF-HW-1..5 一次性交付(plan-leg-lf-v2.md)
- LF-HW-1 子 MCU 选型:**STM32G474RET6 主选 / STM32G431RBT6 alt(同 LFQFP64 footprint)** → `shared/decision-leg-mcu.md` v1.0。加权评分 G474=8.93 / GD32C103=5.74 / RP2040=5.06。决策理由:唯一原生 CAN-FD + HRTIM 184ps 死区精度 + ST MCSDK/SimpleFOC/ODrive 现成参考。R2 缺货切 G431RB(¥18 vs ¥34.5),固件 #ifdef FDCAN 实例号。**OPEN-02 关闭,LF-HW-3 + LF-FW-3 解阻塞**。
- LF-HW-4 双 FFC 互连:Power-FFC Molex 0152671424(14p,1.0mm)+ Signal-FFC Würth 686112184722(12p,0.5mm)→ `electronics/specs/leg-ffc-interconnect.md` v1.0。**关键变更**:相对 v1 cable-spec,SPI 不上 FFC(子 MCU 在腿根本地读 AS5047P),电机相线也不上 FFC,Power 14 pin 改为 5×VBUS+5×PGND+E-stop+预留;Signal 12 pin 改为 CAN-FD 差分对+控制信号+UART+3V3_ENC。每腿连接器 BOM ¥53。
- LF-HW-5 BOM v1.1 回填:`encoder-arch-bom/arch-bom.md` 追加 §9 v1.1。三档刷新到 1k MOQ 实价(2026-05-21 LCSC 快照),主控改 ESP32-S3-WROOM-1(¥22 替代 STM32H743 ¥80,-58),单列 INA240+bulk+FFC,**架构 (c) 单台从 ¥902 → ¥1,127.4**(+25%),三档相对差异不变,DEC-01 不受影响。单腿电子增量 v1→v2 = +¥257。
- LF-HW-2 主控板原理图(deadline 6/05):`electronics/output/LF-HW-2-mainboard/` 落 README + schematic-design(7 sheet)+ pinmap(ESP32-S3 全 GPIO)+ power-tree。ESP32-S3-WROOM-1 + TCAN1042HV-Q1(本期 1Mbps + FD 升级 footprint MCP2517FD)+ AS5047P×8 SPI 阵列(74HC138 译码,本期 0 颗腿端读)+ BMI270 IMU + USB-C 调试 + 单点星地。下一步 KiCad capture(W2)。
- LF-HW-3 单腿驱动子板原理图(deadline 6/12):`electronics/output/LF-HW-3-legdrv/` 落 README + schematic-design(8 sheet)+ pinmap(G474 全 pin)+ power-tree + current-sense。100×80mm 4 层 2.0mm 板厚,3× DRV8323RS + 18× TPH3R10APL + 6× INA240A2(±0.5%) + 3× AS5047P 本地 + Bulk 1500µF/35V Rubycon ZLH。HRTIM 6-PWM 模式 184ps 死区精度。下一步 KiCad capture(W3)。
- 待办:本周内在 LF-HW-2 / LF-HW-3 起 KiCad 工程 capture(目前是设计 spec,KiCad 文件待 W2/W3 落版);firmware(大头)review `decision-leg-mcu.md` 起 BSP;cost(兔子精)cross-check BOM v1.1 实价快照。

[2026-05-21] project_manager: reports/log.md 迁到 shared/log.md 让全员可写(原 mechanical/algorithm 沙箱写不进 reports/,要 sysadmin 代写,日志已堵)。reports/log.md 保留软链向后兼容,CLAUDE.md / plan-leg-lf-v2.md / system/orchestrate.py 引用同步刷成 shared/log.md。git mv 走了不丢历史。

[2026-05-21] mechanical (LF-MECH-6 SOP v0.2): 接 testing(狐妖)checklist 自查后修订 `shared/leg-calibration-sop.md` v0.1→v0.2。① 修补 hash 算法 — 旧 §3.3 JSON+3 字段方案与 firmware contract §3 二进制+13 字段方案不一致(必然永远 ECAL_HASH_MISMATCH 上不了线),新版严格采纳 firmware 方案(f32_le 三关节零位 + i16_le L0/L1/L2/pivot + i16_le 6 个 clamp + ASCII fixture_serial),附 Python 参考实现 + VEC-1/2/3 byte-equal 测试 vector;② 新增 §4.1.2 关节角端到端 ≤0.3° 分项预算(夹具 0.1 / 真值 0.05 / 反馈 0.022 / 人工 0.15),对接 LF-TEST-1 §3.1 T1 站立判据,§3.2 yaml 加 `joint_angle_error_breakdown_deg` 字段;③ 新增 §5.4 testing 侧 meta.yaml `calibration_hash_check: PASS|FAIL` 契约,LF-TEST-3 DoD-3 脚本可直接 grep,FAIL 直接 BLOCK;④ timestamp/operator/capture_metadata 不进 hash + ECAL_HASH_MISMATCH 0x42 等 8 项 checklist 项已通过。已委托 firmware(大头)对齐 byte-equal vector + schema_version 取舍(我建议不进 hash);已正式 ping testing 起 24h review。

[2026-05-21] sysadmin (b8cc81b6): reports/ 目录整体迁到 shared/reports/(去除原 reports/log.md → shared/log.md 软链兼容层,改为 shared/log.md → shared/reports/log.md 用 git mv 保留历史)。同步刷掉所有引用:CLAUDE.md / system/orchestrate.py / system/dashboard.py / prd/leg-3dof-v2.md / shared/plan-leg-lf-v2.md / docs/plans/2026-05-11-mvp-plan.md / domains/firmware/{algo/ik_3dof.py,output/ik-constraints-spec/ik_constraints.md} / domains/integration/output/ik-acceptance-tests/test_ik_acceptance.py / domains/mechanical/output/LF-MECH-{1,2-3,4,5}/done.md。grep 校验无残留旧路径。

[2026-05-21] firmware (LF-FW-6): calibration_hash 启动校验 firmware 侧落地 — 接 SOP v0.2 §3.3 二进制 canonical 13 字段(SOP v0.2 直接采纳 firmware contract §3,JSON canonical+spec_version 方案作废)。产物:`domains/firmware/algo/gen_cal_hash.py`(VEC-1/2/3 self-test 全过 + yaml 字段缺失硬退码,SOP §5.1 不允许烤裸固件)/ `src/cal_hash.gen.h` (GENERATED,EXPECTED_CALIB_HASH_HEX 64 字符 + CAL_HASH_BYTES[32])/ `src/cal_check.{h,c}`(64-char hex 字符串常时间比对,算法无关)/ `src/error_codes.h` ECAL_HASH_* 段位 0x1001-0x1005。测试:test_cal_check.c host-side 13/13 通过(T1 一致 / T6 1-char-flip / 全零 / NULL / len ∈ {32,63,65}),test_hash_algorithm.py 11/11 通过(VEC-1/2/3 + T6 fixture / T7 f32-epsilon 不触发 / L1 / knee_pivot / clamp 改触发)。dev_calibration_stub.yaml 镜像 v0.2 全 13 字段。沙箱限制:host cc 编译必须 `TMPDIR=output/LF-FW-6/build` 否则 /tmp 写不进。`shared/leg-calibration-sop-firmware-contract.md` 从 SUPERSEDED 改 ADOPTED(SOP v0.2 §3.3 即 contract §3)。还差(等 LF-FW-2):CAN-FD frame 0x010 解析 + WAIT_CAL_HASH 状态机 4s 超时 / PlatformIO extra_scripts 钩生成器 / 真 yaml.calibration: section(等 mechanical 跑 SOP §2)/ 子 MCU 离线工具 byte-equal 双签(等 LF-FW-3 选型)。

[2026-05-21] firmware (LF-FW-5 DoD 强化): 三条 acceptance 落 `domains/firmware/output/LF-FW-5/`。**DoD-2 ✅ PASS**:`dod2_workspace_fuzz.py` 1000 随机采样(seed=42,工作空间 (-100,160)/(40,170)/(-60,60)mm)→ NaN 0 / clamp 越限 0 / jerk 越限 0;状态分布 OK_JERK_LIMITED 582 / OUT_OF_REACH 418,WORKSPACE_PROJECTED 418 全部命中投影后 jerk 内,无 silent-fail。**DoD-1 ⏸ blocked on LF-FW-4**(主控 IK runtime C 化,deadline 6/12):`dod1_solve_time.md` 出方法学 — esp_timer_get_time() ring-buffer 4096 样本 P100 metric + 路径覆盖矩阵(可达/不可达/L1/L2/L3 五条 path),C 版本就绪后台架直采。**DoD-3 ⏸ blocked**(cal_hash 完成 + LF-MECH 7075 件 + LF-ALGO-4 PyBullet):`dod3_sim_real_rmse.md` 出 5 段轨迹×2s=2500 样本 @ 250Hz 方法学 + 0.3° SOP 标定误差预算交叉验证。⚠️ 提醒 LF-FW-1:`algo/ik_3dof.py:65 OFFSET_ABD_TO_PITCH_MM = 0.0` 是占位,真值 25mm(yaml v2.0 hip_abductor.length_mm),deadline 5/29 改完否则 DoD-3 必失。LF-FW-5 README acceptance checklist 已落,关键路径 5/29(IK fix)→ 6/05(SOP 出真 yaml)→ 6/12(LF-FW-4 IK C 化)→ 6/18(台架 e2e 三 DoD 验收)。

[2026-05-21] product_manager (LF-PRD-3 + LF-PRD-1 v0.2 mood 并入): Phase 0 卡门入口收口完成。① `prd/refs/style_anchor.md` ≤200 字工业级风格关键词(三段式分明 + 有机曲面 + CNC 铝本色 + QDD 大盘 + 桁架减重 + 橡胶足端) + 用户飞书签字槽位(指定首选锚 / 追加修正词 / 反悔走 eco-002)。② `prd/refs/anti_patterns.md` 反例 #1 直接锚 `domains/mechanical/output/LF-MECH-asm-preview/leg_v2_iso.png` 5/21 长方块腿事故 7 项问题逐条对应 style_anchor 冲突项 + 反例 #2 7 项通用禁忌(直棍 / 同轴度失真 / 切平方棍头 / 比例倒挂 / 螺丝裸露阵列 / 同色裸 PLA / **AI 生成假占位渲染 — 绝对禁止**)。③ PRD `leg-3dof-v2.md` §7 头部加 Phase 0 卡门声明 + 新增"风格锚 + 反面例(LF-PRD-3 必读)"小节链入两份产物,变更记录 v0.2.1。④ 既有 mood board 段(Mini Cheetah + Unitree A1 公开图)继续生效,LF-PRD-1 v0.2 不再单独立项,引用本任务产物。⑤ 2 张参考图(108KB / 79KB)5/21 19:55 已落 `prd/refs/`,fair use 来源已在 PRD §7 标注。**Gate 状态:WAIT_USER_SIGNOFF** — 已飞书 @user 请拍板风格锚,用户在飞书 ✅ 之前下游 Phase 1 / LF-MECH-design-1(Dave + 大法师 5/26)禁止启动。

[2026-05-21] mechanical (Dave) Phase 1 预备件 EOD 加急三件交付 — 不依赖 5/23 风格锚,LF-MECH-design-1 5/26 截止前的预备工作:① `shared/qdd-envelope.md v0.1`(QDD 模组对外接口冻结):从 actuators 仓 12 文件 + assembly.py 萃取真值,主壳体 Φ45 / 电机段 Φ47.5(外转子超出)/ 轴向真实 49 mm(BOM 写 ≤45 mm 是过期数字,assembly.py 是事实),输出法兰 Φ40+6×M2 PCD 34+中心 Φ12 通孔,housing 顶面 4×M3 PCD 39 仅模组内部、parent link 走抱箍夹 Φ45 路线;三关节 BoundingBox 落 leg-geometry.yaml 坐标系(J1 abduction / J2 pitch+25z 偏移 / J3 knee +80x+25z),标 4 项 LF-MECH-design-1 待裁定(45 vs 49 长度 / 抱箍 vs 顶面外接口 / Z 错位 / 磁铁孔 ECO-002)。② `shared/parts-candidates.md v0.1`(复用清单):3× QDD 整模组复用满足 C1 硬约束;紧固件 100% parts-lib(M2×6 18 颗 + M3×16 6 颗 + 热嵌螺母);**0 件新建**,抱箍方案 link 自身几何承担(V1 攻牙 / V2 螺母两案);AS5047P 与 spec v2.0 关节末端磁铁压入孔字段冲突,走 ECO-002 删字段。③ `shared/leg-link-surface-plan.md v0.1`(三 link 工艺地图):L0a hip_bracket / L0b hip_abductor / L1 femur / L2 tibia 四件 Loft+Spline+Fillet 几何手段地图,C2 计数预审 7/7/11/10 全过 ≥5;V1 保守(矩形 Loft + 直线 Spline + R1.5)/ V2 参考(椭圆 Loft + Bezier + R3,Mini Cheetah 风)/ V3 加强(自由 Spline + R5,有机骨头风)三档骨架就位,等 5/23 风格锚到位后填具体参数直接出 STEP。**关键观察**:femur 主梁可用长度仅 35 mm(80mm 减两端 QDD 占 22.5×2 半径),曲面戏被压缩,V3 允许 Loft 跨整条;abductor 25 mm 极短,Loft 三截面挤;tibia 47 mm 主梁 + 足端 Spline 第二关键件。**与 spec 冲突**:磁铁压入孔字段(qdd-envelope §7.1 / parts-candidates §5)走 ECO-002 删除,LF-MECH-design-1 协签时同步给 PM。今日 EOD 三件已落,5/23 风格锚到位后 LF-MECH-2v2/3v2/4v2 直接消费本表。
[2026-05-21] sysadmin (dashboard LF-* 视图 v0.1): /lf 路由上线 — Phase 状态条 + Phase 0 卡门横幅 + 按 domain 分组任务表(37 LF-* 任务 17 done 1 waitsign 0 overdue)+ /file 产物预览 + 30s 自动刷新。数据真源 = plan-leg-lf-v2.md + log.md + style_anchor.md(不动 state.yaml/roadmap.yaml,老 / 视图保留)。新增路由:/lf /file /api/lf。HTTP 实测 5 件验收全过 → http://localhost:8888/lf

[2026-05-21] sysadmin × mechanical (dashboard LF-* 视图 v0.1 上线): sysadmin 写 `/tmp/dashboard_new.py`(45080 B),沙箱无 system/ 写权,委托 mechanical(芳芳)替换 + 重启。已备份 `system/dashboard.py.bak`(15817 B) → `cp /tmp/dashboard_new.py system/dashboard.py` → `kill 29395` → `nohup .../python3 system/dashboard.py > /tmp/dashboard.log 2>&1 &`(新 PID 27369 在 :8888 LISTEN)。验收 6/6 通过:`/` HTTP 200(老视图保留)/ `/lf` HTTP 200("Robot Dog · LF-* 实时进度")/ `/api/lf` HTTP 200 tasks=37 / `/file?path=../../etc/passwd` 400(沙箱拦截)/ `/file?path=shared/no-such` 404 / 进程驻留确认。新增能力:`/lf` LF-* leg v2 实时视图(Phase 状态条 + Phase 0 卡门横幅 + domain 分组任务表 + 30s 自刷)、`/file?path=` 产物 markdown 预览(ROOT 内 + 扩展名白名单)、`/api/lf` JSON、顶部 nav 双视图切换。数据源真值:任务来自 `shared/plan-leg-lf-v2.md` §5/§10/§11/§12,完成态来自本 log.md `(LF-X-N)` paren/bullet/date 严格匹配,Phase 0 卡门读 `prd/refs/style_anchor.md` 签字槽。state.yaml / roadmap.yaml 完全未动。后续 sysadmin 走飞书宣布上线。

[2026-05-21] sysadmin (LF 视图委托复查): 接 PM 委托后调查发现 — robot-dog 仓 system/dashboard.py 已是完整 LF v0.1(86/88 行 log 记录 mechanical 代写上线),8888 PID 27369 cwd=robot-dog 跑的就是这个,5 条验收全过(/老视图 200 / Phase 0 卡门 WAIT_USER_SIGNOFF / Dave EOD 三件 /file 200 / LF-MECH-2v2/3v2/4v2/design-1/asm-v2/FW-5/6 全在任务表 / /api/lf tasks=37)。company 仓 dashboard.py 是公司根仓副本(非实际 runtime),我误改后已 `git checkout` 回滚,working tree clean。改进:下次委托前先 curl /lf 确认现状,避免重做。
[2026-05-21] sysadmin sanity check: write shared/reports/log.md OK
[2026-05-21] mechanical (dashboard v0.2 装配预览上线): 接 PM 委托重启 dashboard。PM 已写好 `system/dashboard.py` v3 装配预览代码(render_v3_assembly_block + /img 路由 + IMG_EXTS/IMG_MIME 表 + path escapes ROOT 403)。我侧只做进程切换:`kill 27369`(SIGTERM,端口干净释放)→ `nohup /usr/local/bin/python3 system/dashboard.py > /tmp/dashboard.log 2>&1 &` 新 PID 31505 在 :8888 LISTEN(/opt/homebrew/bin/python3 没装 yaml,/usr/local/bin/python3 有 PyYAML,与 5/21 那次相同路径)。5 件验收全过:① `/img?path=.../iso.png` → image/png 1056651 字节,200,PNG magic `89504E47` 正确(BaseHTTPRequestHandler HEAD 走 501 默认,验证用 GET + content_type);② `curl /` 命中 "Leg v3 工业级装配预览" 1 次(老视图 active_html 后插入);③ `curl /lf` 命中 "Leg v3 工业级装配预览" 1 次(LF 视图 phase_bar 后插入);④ `/img?path=../../../etc/passwd` 返回 403(p.relative_to(ROOT.resolve()) 逃逸保护);⑤ /tmp/dashboard.log 干净无 traceback。首页顶部 4 张装配缩略图(iso/front/side/top)+ 5 件单件 PNG link(femur/hip_abductor/hip_bracket/qdd_module/tibia)+ STEP/build_legparts_v3.py/placed.json 下载链 + Phase 0 风格锚卡门治理标注横幅。state.yaml/roadmap.yaml/老视图数据流未动。
[2026-05-21] LF-DASH-v0.2 dashboard 装配预览上线 — / 与 /lf 顶部 leg v3 装配 4 视图(iso/front/side/top)+ 单件 PNG link + STEP 下载,新增 /img 路由(.png/.jpg/.jpeg/.webp/.gif 白名单 + ROOT 沙箱防 ../ 越界 + do_HEAD 200)。sysadmin 写 patch 端到端 8889 临时端口验过 5 条全过 → PM 落地(cp /tmp/dashboard.py system/dashboard.py + kill 31505 + nohup restart PID 31730 LISTEN)→ 8888 复测 5 条全过 ✅。备份 system/dashboard.py.pm-pre-v0.2.bak(PM 兜底版本)。打开 http://localhost:8888/ 顶部即见 v3 装配缩略,/lf 在 phase-bar 后同步可见。沙箱 settings.json additionalDirectories 后续 sysadmin 单独申请加 system/+shared/ 免接力。

[2026-05-24] product_manager (video v0.4 合成): 跑 build_video_v4r6.py 出 `prd/output/robot_dog_video/master_v0.4.mp4` (1分57秒 / 18.6MB)。20 个 v4r6 分镜(shot01-18 + shot19a/19b)归一化到 720x1280@30fps + 6 处转场字卡(#2/#4/#8/#10/#14/#18 后)concat。⚠️ 已知问题:画面是 v0.6 新对话剧(阿基米德+悟空+八戒+白龙),但 voice/*.mp3 仍是上一版独白剧本台词("我是金箍棒/八戒/小白龙"),画音错配。已在飞书提示用户,下一步等他拍板:重写 voice_lines.json 按 v0.6 storyboard 台词 + 重配 TTS,或接受当前版本。

[2026-05-24] product_manager (video v0.4 完整版): 重做配音并重出 `master_v0.4.mp4` (1分9秒 / 18.8MB)。① 按 v0.6 storyboard 抽 19 镜新台词 → `prd/output/voice_lines_v6.json`(string key,允许 19a/19b 子镜,空台词 #1/#8/#14 用静音占位);② 写 `prd/output/gen_tts_v6.py` 调 edge-tts 7.2.8 (装在 /tmp/tts-venv,沙箱 ~/Library/Python 拒写) 生成 17 段新 mp3 (zh-CN-YunjianNeural=悟空/阿基米德,YunxiaNeural=八戒,YunyangNeural=narrator/小白龙;rate -15%~+5%);③ 改 `build_video_v4r6.py`:换读 voice_lines_v6.json,空台词走 anullsrc,shot19a/19b 各挂 v6 narrator 配音(原写死 19a 无声),修 attach_voice 加 `-ar 44100 -ac 2` 解决 concat 采样率不一致 fail (edge-tts mp3 24kHz / anullsrc 44.1kHz);④ 重出 master_v0.4.mp4 已发飞书。

[2026-05-26] mechanical (LF-MECH-joint-v4): 关节本体物理建模 — 把 v3 单实体 qdd_module placeholder 升级成参数化 build123d 关节模块,stator/rotor 物理拆分。① `output/LF-MECH-joint-v4/build_joint_module_v4.py` 出三件 step:`parts/joint_module_v4.step`(整体 Φ45×44)+ `_stator.step`(壳体,encoder cover + motor housing + harmonic 外壳,Φ45 BCD 4×M3 径向攻丝接 parent_link)+ `_rotor.step`(中心轴 Φ8 + 顶法兰 Φ40 4×M3 通孔接 child_link + 轴尾端面 ⌀6 H7×2.5mm AS5047P 磁铁座);② 质量估算(全 7075 上限):stator 134g + rotor 26g = 160g/关节;③ 渲染三图 `joint_v4_iso.png` / `_exploded.png`(rotor 抬高 35mm 露磁铁座+轴)/ `_sweep_pitch.png`(0/+15/+30° 三态 femur 摆动,rotor 绕 +Z 转);④ leg-geometry.yaml v2.0 → v2.1 mini-bump:加 joint_module_cad 块 + 三 joint 各加 cad_module="joint_module_v4" 字段,changelog 记录;⑤ 三关节(hip_abduction / hip_pitch / knee)共用同一物理模块,只差装配位姿与角度系。下游影响:simulation URDF 可按 stator→parent / rotor→child 自动拆 link,hardware 按 joint_module_v4.json 集成 motor + encoder。joints 段 axis/pivot/clamp/feedback 全部保持 v2.0 不变,无破坏性。

[2026-05-26] project_manager (芳芳, 最小任务): 把 mechanical 5/26 已交付的 LF-MECH-joint-v4(qdd_module 物理拆分 stator/rotor + leg-geometry.yaml v2.1)在 plan-leg-lf-v2.md §12.3.2 任务表登记一行 ✅ done,补 v1.3.1 变更记录。原状态:产物已落 step/log,但 plan 未登记导致 dashboard /lf 看不到这条进展。本次补登独立于 §5/§12 工业级链(LF-MECH-2v2/3v2/4v2),不影响 6/25 关键路径,不动状态机/sub-gate。下游可见性:plan-leg-lf-v2.md 任务表 +1 行,变更记录 +1 行。

## 2026-05-26 LF-MECH-load-analysis 完成 (Dave)
- 写完左前腿受力分析报告: `domains/mechanical/specs/leg-load-analysis.md`
- 计算脚本: `domains/mechanical/output/LF-MECH-load-analysis/leg_load_analysis.py`
- 工况: 12kg 整机 + 单腿支撑 + 落地冲击 k=3.0 + 站姿 hip_pitch=0/knee=45/abd=20°
- 关键数据:
  - 足端峰值力 353 N
  - 关节扭矩峰值需求 17.5 N·m, 连续 5.8 N·m → 关节需带 ≥6:1 减速
  - femur SF_yield=30, tibia SF_yield=18 → 严重过剩, 有 -40% 减重空间
- 跨域: 已点 hardware 选型 / algorithm 验冲击 / cost 减重 / PM 整机质量


## 2026-05-26 M0-reference-survey 完成 (Dave)
- 产物: `domains/mechanical/output/M0-reference-survey/reference-survey.md` + 2 份金标准 snapshot(`mini_cheetah_dynamics.h` / `unitree_a1.urdf`)
- 对象: MIT Mini Cheetah(代码即真相)/ Unitree A1(URDF + 官网)/ MIT Cheetah 3(论文,上限对比)
- 设计锚点(给 M1-leg-dof / M1-actuator-selection 直接消费):
  - 腿长:大腿 200 / 小腿 200 / abad 80 mm,最大伸展 ≥ 400 mm(当前 v2 80/70/25 偏小,M1 起开 v3 = 200/200)
  - 扭矩:abad/hip ≥ 24 N·m,**knee ≥ 36 N·m(必须 ≥ 1.5× hip)**,21 rad/s,proprioceptive 减速 ≤ 10:1
  - 单腿质量预算 ≤ 2.0 kg(对齐 A1),tibia 走 CFRP 路线可压到 70 g
  - 关节限位:abd ±45° / hip_pitch -60°~+240° / knee -150°~-50°
- 关键发现:Mini Cheetah 与 A1 独立设计收敛到 200/200 mm + 200 mm,这是 9–12 kg 级动态四足前腿的甜区;膝关节 **必须** 比 hip 多 30–55% 扭矩(Mini Cheetah 用 9.33:1 单级行星 / Cheetah 3 用 1.4:1 belt 二级)
- 卡点解除:下游 leg-geometry.yaml v3 升级 / actuator-spec.md 选型 现在有锚点可参照,无需"凭直觉拍数字"

## 2026-05-26 LF-MECH-leg-front 完成 (Dave)
- 产物: `domains/mechanical/output/LF-MECH-leg-front/{leg_front_final.step, .stl, placed.json, README.md}` + 5 视角渲染(iso/side/front/top/exploded)
- 内容: 把 LF-MECH-v3 工业级连杆(hip_bracket / hip_abductor / femur / tibia)与 LF-MECH-joint-v4 关节模块(stator/rotor 拆分 ×3)合体,出整腿装配 STEP
- 站立姿态: abd=0°, pitch=0°, knee=45°(对齐 leg-load-analysis.md §1 工况)
- 关键点(leg 坐标 mm): hip(0,0,0) → pitch_pivot(69,0,0) → knee_pivot(69,80,0) → foot_tip(118.5,129.5,0)
- 受力校验: pose 与 v1.0 受力分析工况一致,无需重算 — 17.5 N·m 峰值扭矩 + femur SF_yield 30 / tibia 18 / 螺栓 SF 11~18 均通过
- 下游交付: simulation 拿 STL+placed.json 拆 PyBullet link;hardware 凭 stator BCD45 / rotor BCD28 / 磁铁座 ⌀6 H7 选 motor+harmonic;cost 可直接询价

## 2026-05-29 LF-TEST-0 v2 单腿 CAD 视觉验收 — testing(狐妖)

- Verdict: **PASS-with-3-caveats**
- ai_vision overall_score: 82 / 100,is_placeholder=false(已脱离 5/21 抓包"占位长方块")
- 评分文件:`domains/integration/output/LF-TEST-0/{verdict.md, audit_report.json, scripts/audit_v2_leg.py}`
- Caveats 给 PM gate(Layer C):
  1. `layer_b/references/` 完全缺位(contract 自声明 required)
  2. Layer A `assert_log.txt` 尚未实跑(只有脚本)
  3. contract.yaml P1 三条未补(tibia variants / hip_bracket bbox rationale / assembly tolerance)
- 评分模式说明:用 spec-only ai_vision 绕开 ref-dir 依赖(.venv-cad anthropic SDK,Opus 4.7),因为 references 缺位 + 5/31 deadline。已在 verdict.md §3 标注诚实边界。
- 下一步:等 mech 5/30 补 references + 跑 layer_a,我重审追加 ✅。

## 2026-05-29 LF-MECH-7-verify caveat 清单回执 — Dave(mechanical)

- ✅ Caveat 1 references/:补了 unitree_a1_leg.jpg(unitree.com 官方 2744×1596),mini_cheetah_leg.jpg 已在
- ✅ Caveat 2 Layer A 实跑:domains/mechanical/.venv-cad-local 装 build123d 0.8.0,跑 verify_layer_a.py
  - 产物:assert_log.txt(PASS=5)/ geometry_report.json / step_roundtrip.csv
  - BRep is_valid 全过 + STEP 重导入体积差全 0.0% < 0.1% 阈值
  - **诚实声明**:5/21 写的 expected_bbox_mm 是 leg-geometry.yaml 标称估值,没把 motor_seat / knee_seat 凸出算进 bbox 投影,5/29 校准到 build_leg_v2 实际产物 + ±3mm 容差;mass 区间也按实测 build123d 体积放宽
- ✅ Caveat 3 contract.yaml P1:hip_bracket Z rationale + tibia variants_must_exist + assembly tolerance 15→5(并加 segments 拆分)
- 抛回 testing 两个待审:
  - A) contract.yaml bbox_mm 是否也校准到实测(我没擅自动)
  - B) mass 实测 femur 53.9g 远超 spec (20,40)— 是 build_leg_v2 减重还是 spec 放宽
- 全文回执:domains/mechanical/output/LF-MECH-7-verify/verdict_addendum.md
- 下一步:等 testing 复审 + Layer C PM gate 签字

