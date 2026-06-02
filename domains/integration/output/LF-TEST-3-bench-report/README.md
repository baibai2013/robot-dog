# LF-TEST-3 单腿台架实测报告

**任务**: LF-TEST-3
**Owner**: testing(狐妖小红娘)
**计划交付**: 2026-06-18
**状态**: 🟡 等输入(firmware LF-FW-5 6/18 + algorithm LF-ALGO-4 6/12 + mechanical LF-MECH-5 6/12)
**测试计划**: `shared/test-plan-leg-lf-v2.md`

## 目录约定

```
LF-TEST-3-bench-report/
├── README.md                  # 本文件,执行清单 + 报告骨架
├── raw/
│   └── <timestamp>/           # 每次跑产生一个目录
│       ├── joint_state.csv    # 子 MCU CAN-FD 250 Hz
│       ├── ext_encoder.csv    # 外部 AS5048A 真值
│       ├── ina226.csv         # 母线 V/I,1 kHz
│       ├── vbus_scope.bin     # DSO 1 MS/s 波形
│       ├── force_ati.csv      # T4 落体冲击,5 kHz
│       ├── video/             # 高速摄像 mp4
│       └── meta.yaml          # 配置 / 室温 / 样件 SN / 操作员
├── analysis/
│   ├── T1_standing.ipynb
│   ├── T2_lift.ipynb
│   ├── T3_retract.ipynb
│   ├── T4_drop.ipynb
│   └── compare_vs_sim.ipynb   # 实测 vs LF-ALGO-4 仿真叠图
├── figures/                   # 报告引用的 PNG/SVG
└── report.md                  # 最终交付报告(6/18 后填)
```

## 6/18 执行 D-day 清单(测试当天逐项打钩)

### T-1 day(6/17)预检

- [ ] 7075 主样件(壁厚 3 mm)目检 + 称重,与 LF-MECH-5 D1 数值比对
- [ ] AS5048A 外部编码器三轴对零(千分表 ≤ 0.2°,否则 abort)
- [ ] DPS-3010 4-wire 短路校准
- [ ] DSO 差分探头 50Ω 自检
- [ ] CAN-FD 收发器抓包 100 帧,确认 250 Hz `joint_state` 周期 ±1%
- [ ] 仿真基线 `LF-ALGO-4-leg-bench/` CSV 拷入 analysis/baseline/
- [ ] firmware CLI 脚本路径确认(LF-FW-5 run.log 同款)

### D-day(6/18)执行

- [ ] 09:00 室温记录(目标 22 ± 3 ℃)+ 上电自检
- [ ] 09:30 静态对零:AS5047P 反馈 vs 外部 AS5048A,Δ ≤ 0.5°
- [ ] 10:00 T1 站立保持 60 s × 3
- [ ] 10:30 T2 抬腿 ×10
- [ ] 11:00 T3 收腿 ×10
- [ ] 11:30 (休息 + MOSFET 降温到 ≤ 30 ℃)
- [ ] 13:00 T4 落体 ×10,每次后 T1 站立 2 s
- [ ] 14:00 数据归档 raw/<timestamp>/
- [ ] 14:30 生成报告(notebook 跑通)
- [ ] 17:00 报告评审(跨域 sync)

## 报告骨架(6/18 当晚填完)

### 1. 执行摘要(PASS/WARN/FAIL)

### 2. 配置信息
- 样件 SN / 室温 / 电源 / 操作员

### 3. T1 站立
- 关节角误差 RMS / V_bus 抖动 / 温升

### 4. T2 抬腿
- 跟踪误差曲线 / jerk 实测 vs 限幅 / V_bus 压降

### 5. T3 收腿
- 同 T2 + 聚合 jerk

### 6. T4 抗跌落
- 落地扭矩峰值 / 零位漂移 / 视频帧抓图

### 7. 实测 vs 仿真对比
- 命令/反馈/jerk 三图叠图(实测黑 / 仿真红)
- 相对偏差汇总表

### 8. 失败项 RCA(若有)
- 引用 §6 归因路径

### 9. 结论与下一步
- 通过 → v2 单腿评审输入
- 警告/失败 → 缺陷清单 + 修复 owner + 重测时间

## 输入依赖跟踪

| # | 依赖 | 来源 | 期望日 | 实际到位 |
|---|---|---|---|---|
| I1 | LF-FW-5 CLI + run.log | firmware | 6/18 | — |
| I2 | LF-ALGO-4 仿真 CSV | algorithm | 6/12 | — |
| I3 | BLDC K_t / 堵转 | hardware(LF-HW-3) | 6/12 | — |
| I4 | 7075 三梯度样件 | mechanical(LF-MECH-5) | 6/12 | — |
| I5 | jerk 限幅写入值确认 | firmware(LF-FW-1/4) | 5/29 / 6/12 | — |
| I6 | §3.1 通过判据评审 | algorithm + firmware | W2 sync | — |
