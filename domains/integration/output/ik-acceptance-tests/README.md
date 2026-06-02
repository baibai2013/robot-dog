# IK 模块验收测试

任务 `68fc8828`(integration / 狐妖小红娘)。

把 PM/芳芳 在 `shared/crdt-list-22527616-1779328151.md` 定的三条 DoD 验收口径,
加上 integration 域要求的三个边界 case,编排成一个直接可跑的 pytest 套件。

## 验收口径(对应测试函数)

| 编号 | 口径 | 测试函数 | 阈值出处 |
|---|---|---|---|
| D1 | 单次解算时间 p99 < 100 µs(1000 次 timeit 采样) | `test_single_solve_p99_under_100us` | PM/芳芳 DoD ① |
| D2 | 1000 次随机足端目标 0 NaN(工作空间内 + 边界) | `test_no_nan_random_workspace_sweep` | PM/芳芳 DoD ② |
| D3 | sim/real 关节角误差 < 1°(占位:sim 双跑对拍) | `test_sim_real_roundtrip_lt_1deg` | PM/芳芳 DoD ③ |
| E1 | 解析↔DLS 切换抖动检测(hysteresis) | `test_hysteresis_no_chatter_at_singular_boundary` | ik_interface §5–§6 |
| E2 | jerk-limit + workspace-clamp 同时触发的仲裁 | `test_jerklimit_workspace_clamp_arbitration` | ik_constraints §2.2 + ik_interface §7 |
| E3 | 零位偏角 yaml 的 hash 校验 | `test_zero_position_yaml_hash_unchanged` | testing/狐妖留言(crdt 1779328151) |

## 跑法

需要 `pytest` 和 `pyyaml`。本机 venv 已存在:

```bash
cd domains/integration/output/ik-acceptance-tests
/Users/liyijiang/work/company/.venv/bin/pytest test_ik_acceptance.py -v
```

或者用任意带 pytest 的环境:

```bash
pip install pytest pyyaml
pytest test_ik_acceptance.py -v
```

预期输出(默认参考实现,实装前):

```
test_single_solve_p99_under_100us              PASSED
test_no_nan_random_workspace_sweep             PASSED
test_sim_real_roundtrip_lt_1deg                PASSED
test_hysteresis_no_chatter_at_singular_boundary PASSED
test_jerklimit_workspace_clamp_arbitration     PASSED
test_zero_position_yaml_hash_unchanged         PASSED
6 passed
```

## 切到正式 IK 实现

测试默认跑文件内嵌的 `_ref_solve_ik_2dof`(实现 `ik_interface-v1` §0–§7),
firmware/simulation 任一方完成 `solve_ik_2dof` 实装后,通过环境变量切换:

```bash
IK_MODULE=domains.firmware.algo.ik_solver pytest test_ik_acceptance.py -v
```

被切走的模块需要导出函数:

```python
def solve_ik_2dof(target_x, target_y, q_hip_now_deg, q_knee_now_deg, **kwargs) -> IKResult: ...
```

`IKResult` 字段同 `ik_interface.md` §3 — `hip_deg / knee_deg / status / residual_mm / solver_path`。

## D3 占位说明

任务原文要求"sim/real 关节角误差 < 1°"。real 数据(joint encoder 回灌)
还没接通,当前 D3 实际验证的是 **sim 一致性**:

```
取 (hip_truth, knee_truth) ∈ clamp 内 7 组 pose
  → FK 得 (x, y) 目标
  → IK 重解 → 比较 (hip_solved, knee_solved) 与 truth 的差
```

real 数据接入后,把 `_fk(...)` 替换成 encoder 实测,断言不动。

## E1 关于 hysteresis

参考实现里 `_DLS_SIGMA_IN = 5.0`、`_DLS_SIGMA_OUT = 7.0`(进入和退出 DLS
用不同阈值)。E1 在 `(0, 148.5)..(0, 149.3)` 间锯齿振荡 40 帧,
统计 `solver_path` 翻转率 — 不带滞回的实现会在每帧来回切,翻转率 > 50% 就 fail。

## E2 jerk-limit 仲裁

阶跃从站立中位 `(0, 130)` 跳到 `(0, 300)`(远超外径)。期望:

1. IK 必须返回 `OUT_OF_REACH` + 关节角落在 clamp 内
2. 把 IK 输出喂给 jerk 限幅器(`JERK_PER_JOINT_MAX = 14000 rad/s³`,500 Hz 控制环),
   5 个周期内不可一步到位 — 否则限幅没起作用
3. 限幅后指令仍在 clamp 内

`JERK_PER_JOINT_MAX_RAD_S3` 来自 `domains/firmware/output/ik-constraints-spec/ik_constraints.md` §2.2,
未来该常量重算需同步更新本文件 + firmware/leg_ik.h。

## E3 零位 hash

读 `domains/mechanical/specs/leg-geometry.yaml` 的 `joints.{hip,knee}.zero_position`
+ `angle_sign_convention`,做 canonical 序列化后 SHA-256。当前预期:

```
bf3a3d188e3d9fa46766a771813427c6288d8c782644bb28949c77d6163bb4e8
```

任何零位变化(标定脚本回写、人工改 yaml)都会让本测试 fail。合法标定流程:

1. 标定脚本写新值 + git commit(操作人 / 时间 / 夹具序列号在 commit message)
2. 跑一遍本测试拿新 hash
3. 更新 `EXPECTED_ZERO_POSITION_HASH` 常量
4. 再次 commit

不走流程直接改 yaml → 测试拒绝起步,sim 和 real 不会偷偷漂。

## 已知不一致(写测试时发现)

`domains/firmware/algo/ik_2dof.py` 与 `fk_2dof.py` 选了相反的 IK 分支
(IK 用 `α − β`,FK 对应 `α + β` 的解)。本参考实现按 FK 对齐,
等 firmware 实装走 ik_interface §11 迁移指引时统一。已在测试文件内注释标出。

## 产物文件清单

```
domains/integration/output/ik-acceptance-tests/
├── README.md                  ← 本文件
└── test_ik_acceptance.py      ← 6 个验收测试 + 参考实现
```

## 引用

- `domains/simulation/output/ik-interface-design/ik_interface.md` v1.0
- `domains/firmware/output/ik-constraints-spec/ik_constraints.md`
- `domains/mechanical/specs/leg-geometry.yaml` v1.0
- `shared/crdt-list-22527616-1779328151.md`(PM 验收口径 + 标定流程留言)
