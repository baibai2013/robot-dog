# LF-TEST-3 IK DoD 执行脚本

三个脚本对应 `shared/test-plan-leg-lf-v2.md` §3.5 三条 DoD 硬指标。

## 运行环境

```
pip install pandas numpy scipy matplotlib pyyaml pyserial
```

## 用法

```bash
# DoD-1 IK 解算时间统计(用 D-day 全段数据)
python dod1_solve_time.py \
  --raw  ../raw/2026-06-18T09-00/joint_state.csv \
  --out  ../analysis/dod1_solve_time/

# DoD-2 1000 随机目标采样(空载,先生成 targets,再发主控)
python dod2_random_targets.py \
  --geom /Users/liyijiang/work/robot-dog/domains/mechanical/specs/leg-geometry.yaml \
  --port /dev/tty.usbmodem0001 \
  --out  ../analysis/dod2_random_targets/

# DoD-3 sim ↔ real 比对(前置:calibration_hash 通过)
python dod3_sim_real_compare.py \
  --sim   /path/to/LF-ALGO-4/sim_traj.csv \
  --real  ../raw/2026-06-18T09-00/joint_state.csv \
  --meta  ../raw/2026-06-18T09-00/meta.yaml \
  --out   ../analysis/dod3_sim_real/
```

## 退出码约定

| code | 含义 |
|---|---|
| 0 | PASS |
| 1 | FAIL |
| 2 | 缺依赖包 |
| 3 | DoD-1 输入缺 solve_us 列(LF-FW-5 没补帧字段) |
| 4 | DoD-2 USB-CDC 协议未 ready |
| 5 | DoD-3 calibration_hash 未通过 → BLOCKED |

## 上游接口未 ready 时的回退

| 缺啥 | 回退 |
|---|---|
| LF-FW-5 没加 `solve_us` 字段 | abort,催 firmware |
| LF-FW-5 没实现 `set_foot_target / get_ik_response` USB-CDC | dry-run 只生成 targets.csv,交给 firmware 离线跑(单元测试形式) |
| LF-MECH-6 / LF-FW-6 calibration_hash 未通过 | DoD-3 直接 BLOCKED,verdict.txt 标注 |
| LF-ALGO-4 sim CSV 未交付 | DoD-3 不跑,等 6/12 |

## 上游依赖检查清单(D-1 day 6/17 必查)

- [ ] firmware 确认 `joint_state` CAN-FD 帧含 `solve_us` 字段(uint16, 0–65535 µs)
- [ ] firmware 确认 `set_foot_target` USB-CDC 协议格式 + 节拍
- [ ] firmware 确认 `get_ik_response` 返回 nan/clamp/jerk flag(用 plan §10.1 LF-ALGO-5 仲裁规则的 flag 输出)
- [ ] mechanical 确认 calibration_hash SOP 走通,leg-geometry.yaml 含 calibration_hash 字段
- [ ] firmware 确认启动时校验 calibration_hash,结果写到 meta.yaml 的 `calibration_hash_check`
- [ ] algorithm 交付 LF-ALGO-4 sim CSV(t_s + 三关节角,采样率 ≥ 250 Hz,时长 ≥ 60 s)
