
## 2026-05-21 · project_manager (芳芳) · plan-leg-lf-v2 v1.2 · CAD 验收 gate 补遗
- 产物: shared/plan-leg-lf-v2.md v1.2 §11(7 小节)
- 新增任务: LF-MECH-7 (5/30, mechanical) + LF-TEST-0 (5/31, testing),阻塞 LF-MECH-5 联系打样
- 变更任务: LF-MECH-5 增加三方 ✅(Layer A/B/C)前置检查;LF-PRD-1 协调小米加 v0.2 mood board
- 新增风险: R5 — Layer B headless 评分降级路径
- 关键路径不延误: 6/18 总交付不变,5/30-31 verify 与 6/02 LF-MECH-2/3/4 deadline 之间留 2-3 天
- 委托: product_manager(e25bcb654c97)PRD v0.2 加参考图;sysadmin 已由 mechanical 委托起 .venv-cad
- 触发原因: 用户 5/21 抓到进度卡里"v2 腿"占位长方块图被当成最终设计;Dave 起草 shared/leg-mech-verify-pipeline.md 三层流水线规范,PM 把它落到 plan

## 2026-05-21 LF-TEST-0 启动 — testing(狐妖)

- 收到 mechanical(Dave)委托,接 LF-TEST-0(CAD 视觉验收,deadline 5/31)
- 现状盘点:`layer_b/contract.yaml` 已写,但 screenshots/references 全空,report.json 未生成,`.venv-cad` 也未搭好(sysadmin pending)
- 今天交付:`domains/integration/output/LF-TEST-0/contract-review.md` — 一审 contract.yaml 找到 2 条 P0(femur 减重孔 ⌀14 vs 18mm 截面壁厚冲突 / pitch_mm 写法歧义)+ 3 条 P1(tibia variants 遗漏 / hip_bracket Z 含义模糊 / assembly tolerance 过松)+ 2 条 P2,fix_action 候选已列,等 Dave 拍板
- 阻塞:LF-MECH-7 跑出 layer_b 全套(7-view + 参考图 + report.json)+ sysadmin 搭好 .venv-cad,我才能上场跑 verify_loop 出 verdict.md
- 已订 5/29 提醒做最终评分(deadline 5/31 留 2 天 buffer)

## 2026-05-21 · integration · LF-TEST-1 + LF-TEST-2 大纲落地
- 产物: shared/test-plan-leg-lf-v2.md v0.1
- LF-TEST-1 (6/02 交付): 4 项功能台架 T1 站立 60s×3 / T2 抬腿 0.4s×10 / T3 收腿 0.5s×10 / T4 1m 自由落体 ×10。判据初稿:关节角误差 0.3°(站) / 1.5°(动),jerk ≤ 14k/50k rad/s³(对齐 DEC-07),V_bus 压降 ≤ 300 mV,落地零位漂移 ≤ 1°。指标采集 250 Hz 关节角 + 1 kHz 扭矩/V_bus + 1 MS/s 母线波形 + 5 kHz 末端力 ATI Mini40 + 240 fps 视频,统一 SYNC 帧时基误差 ≤ 1 ms。
- LF-TEST-2 (6/05 交付,执行延后到 6/19+): 静载/疲劳/温循/跌落四件套大纲。静载 0–800 N 阶梯;疲劳 1 Hz × 10⁶(11.6 天连续)每 10⁵ 取出做 MT/PT;温循 -10~60℃ ×100 cycle 关注混合结构胶接界面剥离;跌落 1 m × 10 含姿态分布。输出对接 prd/leg-cf-shank-decision.md D3/D4/D5。
- 待办 I6: §3.1 跟踪误差判据(0.3° / 1.5°)需 algorithm + firmware 在 W2 sync 评审,可能放宽到 0.5° / 2°。
- 风险 TR-1: 7075 件 6/12 延期 → PETG 备件先跑 T1–T3 无负载验证,T4 跌落延后。

## 2026-05-21 · integration · LF-TEST-3 执行框架建立
- 产物: domains/integration/output/LF-TEST-3-bench-report/README.md + raw/analysis/figures 目录骨架
- 6/17 预检清单 + 6/18 D-day 时刻表 + 报告骨架已就绪;输入依赖 I1-I6 跟踪表占位。
- 已挂 schedule_task 6/17 预检提醒,届时催输入到位情况。
- 阻塞:等 firmware LF-FW-5(6/18)、algorithm LF-ALGO-4(6/12)、mechanical LF-MECH-5(6/12)、hardware LF-HW-3 BLDC K_t/堵转(6/12)。

[2026-05-21] LF-MECH-1 [mechanical (Dave)]: leg-geometry.yaml v1.0 → v2.0(扩字段不破坏)。新增 hip_abductor link(L0=25mm,7075-T6,18g)+ hip_abduction joint(轴 [1,0,0],软 ±20°/硬 ±25°,Dave 给 PM 建议保持 ±20°);三关节加 AS5047P 反馈 + ⌀6 H7 磁铁压入孔(深 2.5mm,同轴度 ≤0.25mm);tibia/femur 改 7075-T6(DEC-04),三梯度壁厚 2/3/4mm 估值;cable_routing 改双 FFC(DEC-03);workspace 加冠状面摆幅;hip_pitch 角度系重映射电机 ±30°,knee 不变;L1=80/L2=70/坐标系不变。产物 → domains/mechanical/specs/leg-geometry.yaml + shared/eco-001-leg-geometry-v2.md + domains/mechanical/output/LF-MECH-1/done.md。

[2026-05-21] LF-COST-1 (cost): v2 单腿 BOM 增量 + 整机 4 腿外推 → 50 件打样档单腿 ¥1,034 / 整机 ¥4,481 (11.1× v1);1k 量产档单腿 ¥615 / 整机 ¥2,684 (6.7× v1)。三大 cost driver:BLDC ¥1,440/台 (32%) + 7075 件 ¥780 (17%) + AS5047P 子系统 ¥540 (12%)。锚 arch-bom (c) + LF-COST-2。产物 → domains/integration/output/LF-COST-1-bom-delta/{bom-delta.md, bom-delta.json}

[2026-05-21] LF-MECH-4 [mechanical (Dave)]: hip_bracket_left_v2.step 出件(137 KB OCC STEP,非 placeholder),17.8g/35116mm³/PETG@40% infill。abduction 圆筒 OD36 ID22 L28 沿 +X 贯通,4×M2.5 BLDC 法兰⌀28 PCD,AS5047P ⌀14×3 凸台在 +X 端面,物理硬限位 ±25°(挡块 ±Z 两侧),走线孔 12×6 mm。源码 build_hip_bracket_v2.py 可重跑。提前 8 天交。产物 → domains/mechanical/parts/hip_bracket_left_v2.{step,json} + domains/mechanical/output/LF-MECH-4/。

2026-05-21 LF-FW-1 [firmware] IK/jerk 常量从 spec 落到代码:domains/firmware/algo/ik_3dof.py 扩 2-DOF 到 3-DOF(hip_abd 去耦 + 矢状面 2-DOF 解析,front-branch),内置三关节 clamp + 同比缩放 jerk-limit + 滞回 σ_enter=5/σ_exit=9 mm/rad;domains/firmware/src/joint_limits.h 镜像几何/clamp/jerk(14000/50000/25000 单关节·12J·单腿聚合)/V_bus 300mV/控制周期 250Hz/CAN ID 段。FK→IK 往返自检 0 mm。⚠ 暴露 v1 ik_2dof.py 与 leg-geometry.yaml 角度约定不一致;ik_3dof.py §0 用干净约定,整改委托 mechanical 在 leg-geometry v2.0 仲裁。OPEN-03 子/主 IK 划分共识已与 algorithm 会签 → shared/decision-leg-ik-task-split.md。占位 [TBD-MECH-V2]:hip_abd 偏移/clamp,等 LF-MECH-1;[TBD-BENCH]:ω_max/V_bus/jerk,等 LF-FW-5 台架。

2026-05-21 LF-MECH-6 [mechanical] 标定 SOP 起草交付(deadline 6/05,提前 15 天)→ shared/leg-calibration-sop.md v0.1 + domains/mechanical/specs/fixtures.yaml(夹具登记簿首套 CAL-LFv2-001)。覆盖:§1 4 件套夹具规范 / §2 三关节 P-A-C 操作流程(F-VBLOCK-ABD / F-PIN-PITCH / F-PIN-KNEE) / §3 calib_console.py 行为契约 + calibration_hash 算法(SHA256 of canonical JSON {zero_offsets_deg×3, fixture_serial, schema_version},timestamp/operator 不入哈希避免复 commit 误触发) / §4 ±0.1mm 足端落点误差预算 + 三轴归因表 / §5 firmware 接口契约(EXPECTED_CALIB_HASH 编译期烧入 + CAN-FD frame 0x010 启动广播比对 + 错误码 ECAL_HASH_MISMATCH 0x42 / MISSING 0x43 / TIMEOUT 0x44) / §6 7 条测试 vector / §7 双 owner 责任分界。已委托 firmware(大头)接 LF-FW-6 实现侧 review。

2026-05-21 LF-FW-2 [firmware] CAN-FD 帧格式定稿 → domains/firmware/specs/can-fd-frames.md。CAN-FD 1Mbps 仲裁/2Mbps 数据,11-bit ID 5 段(0x100 命令 / 0x200 状态 / 0x300 控制 / 0x400 错误 / 0x500 预留)。三类核心帧:0x100 关节命令 16B(3×θ_cmd + 3×ω_ff + τ_packed + ts,250Hz),0x200 关节状态 24B(3×θ + 3×ω + 3×iq + temp + vbus + 32-bit fault_bits,250Hz 完整 + 1kHz 心跳),0x400 异步事件 8B。fault_bits 透传主控 ik_status/solver_path 让 CAN 录像可回放完整 IK 决策。链路负载预算 ~40%(250Hz 状态 + 1kHz 心跳),留 60% 突发余量。采纳 OPEN-03 algorithm 三条建议:jerk 分层语义、子 MCU 速度保护 1.2× 主控、ts u32 主控全局 tick。阻塞:hardware LF-HW-1 子 MCU 选型(5/29,倾向 STM32G4 内置 FD-CAN);bit timing 寄存器值在 LF-HW-2 原理图评审时冻结。提前 11 天交付(原 deadline 6/02)。

## 2026-05-21 · integration · LF-TEST 补遗(IK DoD 三条 + LF-MECH-6 review hook)
- 产物 1: shared/test-plan-leg-lf-v2.md §3.5 新增 IK DoD 三条硬指标章节(纳入 LF-TEST-1 测试计划,deadline 不变 6/02)
  * DoD-1 250 Hz 控制环 IK 解算 worst-case < 400 µs(子 MCU DWT->CYCCNT 插桩,joint_state 帧 solve_us 字段)
  * DoD-2 工作空间 1000 次随机足端目标 0 NaN/0 关节越限/0 jerk 越限(LHS 关节角采样 → FK → IK,SEED=20260618 可重放)
  * DoD-3 sim↔real 同轨迹 RMSE < 1°(前置 LF-MECH-6+LF-FW-6 calibration_hash 通过,否则 BLOCKED)
  * D-day 执行顺序固化:09:30 DoD-2 空载 → 10:00 T1-T3(IK 解算时间采样)→ 13:00 T4 → 14:00 DoD-1 → 14:30 DoD-3
- 产物 2: domains/integration/output/LF-TEST-3-bench-report/scripts/{dod1_solve_time.py, dod2_random_targets.py, dod3_sim_real_compare.py, README.md}
  * DoD-2 dry-run 已验证:LHS 932 random + 48 clamp_edge + 20 ring_edge = 1000 个目标,seed 重放 OK
  * DoD-1 / DoD-3 等 firmware 接口 ready 后联调
- 产物 3: shared/lf-mech-6-sop-review-checklist.md 7 维度 30+ 条,已委托 mechanical 起草完通知我;承诺 24h 内回 review。重点:夹具公差 ≤ 0.05 mm / 端到端误差 ≤ 0.3° / timestamp 不入 hash / meta.yaml 输出 calibration_hash_check 字段。
- 上游依赖未 ready 项(D-1 day 必查):
  * LF-FW-5 加 solve_us 帧字段
  * LF-FW-5 落 set_foot_target / get_ik_response USB-CDC 协议
  * LF-MECH-6 + LF-FW-6 calibration_hash 完成(6/05)
  * LF-ALGO-4 sim CSV(t_s + 三关节,≥250 Hz,≥60 s)

[2026-05-21] LF-MECH-2/3 [mechanical (Dave)]: femur+tibia 7075-T6 三梯度 + hip_abductor 单件出件,共 7 STEP。femur 44/55/65g、tibia 29/37/43g、abductor 36g(SF_yield 240-490×,严重过剩)。三关节磁铁孔 ⌀6 H7×2.5 同轴度 ≤0.25 全部到位。⚠️ 活动质量 wall_3mm 128g,超 v2 70g 目标 83%,根因 PETG→7075 密度 2.2× + 截面没瘦身;SF 过剩可二轮减重(截面 -28%,质量 -40%,+2 天)。三选项给 PM:A 接受 wall_2mm 109g / B 二轮减重 ~70g / C 维持 wall_3mm 128g。spec mass_g_by_wall 已回填真实值。产物 → domains/mechanical/parts/{femur,tibia,hip_abductor}_left_v2*.{step,json} + domains/mechanical/output/LF-MECH-2-3/。提前 12 天交。

[2026-05-21] LF-MECH-5 [mechanical (Dave)]: 7075 打样准备就绪,RFQ 模板 + STEP/JSON 全部出函到 domains/mechanical/output/LF-MECH-5/rfq.md。阻塞在 PM A/B/C 选项决策 + cost/sourcing 询价渠道,Dave 不直接联系厂家(走内部渠道)。决策落地后 5 工作日询价 + 12 工作日回件,赶 6/12 回填 prd/leg-cf-shank-decision.md 表 6 D1 deadline 仍有余量。

[2026-05-21] firmware (LF-FW-4 · leg_ik_runtime.c): 主控本地 3-DOF IK + jerk 限幅 + 三级降级 (L1/L2/L3) C 实现交付。源文件 domains/firmware/src/leg_ik_runtime.c (~330 行),pipeline:V_bus L3 check → 解析 IK (ik_3dof.py 的 C 镜像,front-branch only,DEC-06 不做 DLS) → 三关节 clamp → 同比缩放 jerk-limit → 三差分 jerk 估计 → L1/L2/L3 状态机 (enter/exit dwell + lockout,常量来自 LF-ALGO-1 hysteresis.md) → max 合成 active level → 0x100 CAN 命令帧打包下发。HAL 边界 hal_vbus_mv_read / hal_can_send_joint_cmd / hal_get_master_tick 等 LF-FW-3 子 MCU 选型后实例化。selftest 验证:站立 500 tick → q=(0, 62.20, 60.00);V_bus 跌至 4500 mV 立即触发 L3 冻结;恢复后 100 tick 退出 L3 ✓。提前 deadline 22 天交。

- **2026-05-21 LF-FW-6** firmware: `gen_cal_hash.py` 对齐 SOP v0.2 §3.3 二进制 canonical(13 字段),VEC-1/2/3 + 确定性 + blob 长度 5/5 PASS;`write_meta_yaml.py`(SOP §5.4 meta.yaml `calibration_hash_check` 写入器)self-test 4/4 PASS;回函 mechanical(b) schema_version 不入 hash 接受,见 `shared/leg-calibration-sop-firmware-reply-v0.2.md`。

## 2026-05-21 · project_manager (芳芳) · 工业级制作流程 + 验收方案 v1.0
- 主产物: shared/leg-mech-build-process.md v1.0(5 阶段:Phase 0 参考图 / 1 关节模组 / 2 link 工业级 3 变体 / 3 装配 + Joint / 4 三层 + 美学 gate / 5 打样)
- 三条硬约束: C1 关节用 actuators QDD instance / C2 link 必须 Loft+Spline+Fillet / C3 设计前必须有 user 参考图
- 配套: plan-leg-lf-v2.md 升 v1.3 §12 — LF-MECH-2/3/4 降级 v2.0-α 几何体演示;新增 LF-MECH-2v2/3v2/4v2/asm-v2 + LF-PRD-3 + LF-MECH-design-1
- 关键路径: 5/23(参考图)→ 5/26(QDD 复用)→ 6/02(link 3 变体)→ 6/04(装配)→ 6/07(四层验收)→ 6/09(打样)→ 6/19(回件)→ 6/25(e2e)
- 总交付: 6/18 → 6/25(7 天工业级重做代价);LF-FW-1/2/4 不依赖工业级件继续原 deadline
- 验收升级: 三层 → 四层(加 Layer D 美学,user 亲签)
- 委托: product_manager(8d17630382ed)Phase 0 参考图;mechanical(e00068e8f6f6)Phase 1-3 + 落地位置 a/b 选择
- 触发原因: 用户 5/21 "工业级 + parts lib 关节模组 + 曲线美" + "制作流程和验收方案,做好"
