# LF-FW-5 — 单腿台架 e2e 验收(deadline 2026-06-18)

**Owner**: firmware (小布丁)
**联合**: testing(LF-TEST-3 出报告) + simulation(LF-ALGO-4 sim 同步) + mechanical(LF-MECH-5 实物到位)
**Status**: methodology v0.1(2026-05-21),实测数据进行中

---

## 1. 任务定义

LF-FW-5 = 单腿台架跑通 **站立 → 抬腿 → 收腿 5 周期** 的全链路 e2e。
本目录是 firmware 侧验收清单 + 测试 harness 落地。台架报告以 testing 域 LF-TEST-3 为准。

## 2. 验收口径(三条硬指标,缺一不可)

> **强化口径来自 `shared/plan-leg-lf-v2.md §10.3`**:不达标 = 本计划不算交付。

| ID | 指标 | 文档 | 实测产物 | 当前 |
|---|---|---|---|---|
| **DoD-1** | 250Hz 控制环 worst-case < 400 µs(含 fallback) | [dod1_solve_time.md](./dod1_solve_time.md) | `dod1_report.json`(待 LF-FW-4 落 C 后) | methodology ready |
| **DoD-2** | 工作空间内 1000 次随机采样 0 NaN / 0 关节越限 / 0 jerk 越限 | [dod2_workspace_fuzz.py](./dod2_workspace_fuzz.py) | [dod2_report.json](./dod2_report.json) | **PASS**(2026-05-21) |
| **DoD-3** | sim 同步 real 同一组足端轨迹,关节角 RMSE < 1° | [dod3_sim_real_rmse.md](./dod3_sim_real_rmse.md) | `dod3_report.json`(待 7075 件 + cal_hash) | methodology ready |

## 3. 当前进度(2026-05-21)

- ✅ DoD-2 现跑通(基于 Python `algo/ik_3dof.py`):0 / 0 / 0 violations
  - 命令:`python output/LF-FW-5/dod2_workspace_fuzz.py`
  - 注:1000 次随机采样中 100% 命中 jerk_limit 是预期(随机大跳幅 → solver 等比缩放生效),关键指标"命中后输出仍合法"全过
- ⏸ DoD-1 阻塞:等 LF-FW-4 主控 IK 落 C(deadline 6/12)
- ⏸ DoD-3 阻塞:等 LF-FW-6 cal_hash 联调 + LF-MECH-5 7075 件回(6/12)+ LF-ALGO-4 sim(6/12)
- 📌 已发现 [`ik_3dof.py:65 OFFSET_ABD_TO_PITCH_MM = 0.0`](../../algo/ik_3dof.py#L65) 占位,正确值 = 25mm,LF-FW-1 必须同步落地(否则 DoD-3 必挂)

## 4. 关键路径

```
5/29 LF-FW-1 (IK 常量 + 25mm offset 落地)
6/05 LF-FW-6 (cal_hash 联调) ─┐
6/12 LF-FW-4 (主控 IK runtime C 化) ─┐
6/12 LF-MECH-5 (7075 件回件) ─┐
6/12 LF-ALGO-4 (sim 跑通) ───┘
6/13~6/16 dod1 + dod3 实测
6/18 testing 出 LF-TEST-3 报告(包 dod*_report.json)
```

## 5. 文件清单

- `dod1_solve_time.md` — DoD-1 测量方法
- `dod2_workspace_fuzz.py` — DoD-2 fuzz harness(可直接跑)
- `dod2_report.json` — DoD-2 当前实测(0 violations)
- `dod3_sim_real_rmse.md` — DoD-3 测量方法 + 数据采集协议

## 6. 变更记录

- 2026-05-21 v0.1 firmware 起草验收清单 + DoD-2 跑出 baseline。DoD-1/3 等阻塞解除。
