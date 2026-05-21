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
