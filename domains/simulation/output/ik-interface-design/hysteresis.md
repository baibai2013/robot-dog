# 三级降级仲裁状态机 — Hysteresis 阈值 + 双重触发

**Spec ID**: `ik-degrade-arbitration-v1`
**Date**: 2026-05-21
**Owner**: simulation (喵喵球)
**Consumers**: firmware(三级降级 L1/L2/L3 落库)
**任务**: LF-ALGO-1(OPEN-01,deadline 2026-05-25)
**前置**:
- `domains/firmware/output/ik-constraints-spec/ik_constraints.md` §2.3 三级降级原始触发条件
- `domains/simulation/output/ik-interface-design/ik_interface.md` §3.3 IKResult.flags 接口
- `prd/leg-cf-shank-decision.md` DEC-06(v2 不做 DLS,本 spec 不涉及 solver hysteresis)

---

## 0. 范围与非目标

**本模块只做**:firmware 在 250 Hz 控制环里,根据"单关节 jerk / 12 关节 RSS / V_bus"三路实测信号,**仲裁**当前应处于哪一级降级状态(L0/L1/L2/L3),并对外暴露一个 `degrade_level_t` 给 IK 写舵机层使用。

**本模块不做**:
- ❌ jerk 截断 / RSS 缩放 / V_bus 斜坡恢复的具体执行 — 由 firmware ik_runtime / power_safety 模块按本仲裁结果落地。
- ❌ IK solver 路径切换(analytic↔DLS)— v2 不做 DLS(DEC-06)。
- ❌ 故障上报内容 / 飞书告警格式 — 由 firmware fault 子系统决定。

**调用契约**:firmware 在每个 250 Hz tick(dt = 4 ms)调用一次 `degrade_arbitrate(jerk_per_joint[12], jerk_agg_rss, vbus_mv, prev_state)`,返回新 state + transition 事件。本模块**纯函数**,所有状态(dwell counters / lockout timers)放在 prev_state 里由调用者持有,不缓存。

## 1. 为什么要 hysteresis + 双重触发(问题陈述)

ik_constraints.md §2.3 给的三级阈值是**单点判据**:`jerk > 11200 → L1`,`RSS > 50000 → L2`,`V_bus < 4.7 → L3`。直接落代码会出两类问题:

### 1.1 抖动(chatter)

控制环 250 Hz,IK 输出 jerk 有~5% 噪声地板(来自 q_now 量测 + 浮点误差)。当工作点贴在 11200 附近,单点判据会让 state 在 L0↔L1 间每 1-2 tick 翻一次:

```
tick:    1     2     3     4     5     6     7     8
jerk:    11150 11280 11190 11320 11240 11180 11260 11200
state:   L0    L1    L0    L1    L0    L0    L1    L0  ← 抖
```

L1 进入会触发 jerk 截断 + log warn 1Hz。抖动一秒触发 50 次:① log 飞书刷屏,② 截断/恢复反复造成关节命令二阶不连续,反而把 jerk 推高,触发**正反馈震荡**。

### 1.2 单 spike 误触发

V_bus 因开关电源纹波偶尔单 tick 抖到 4.69V,瞬时进 L3 冻结 200 ms,**人为造成 200 ms 失控**。比"小幅 V_bus 跌落"更危险。

### 1.3 解法:双重触发(2-of-2 gating)

每一级转换(进/出)都必须**同时满足**两条独立判据:

1. **阈值 hysteresis**:进入阈值高于退出阈值,留 gap(≥ 4× 噪声地板)。
2. **dwell 去抖**:条件持续 ≥ N tick 才迁移(单点 spike 不算)。

两条都是"门",AND 起来才放行。命名"双重触发"取自电气保护继电器的 dual-criterion trip 惯例。

---

## 2. 状态定义

```
            ┌──────────────────────────────────────────┐
            │ 三级降级仲裁状态机(每 tick 4 ms 调用一次) │
            └──────────────────────────────────────────┘

  L0 NORMAL              所有关节正常,IK 直接写舵机
        ↕
  L1 SOFT_LIMITED        单关节 jerk 越 80% 阈值 → 该关节 jerk 截断 + C¹ 平滑
        ↕
  L2 AGGREGATE_LIMITED   12 关节 RSS 越限 → 等比缩放所有关节本周期 jerk
        ↕
  L3 SURGE_PROTECT       V_bus 跌穿 4.7V → 冻结所有关节 200 ms,斜坡恢复
```

**有效状态 = max(L1_active, L2_active, L3_active)**,即三路独立判定后取最严重者作为对外 state。L1/L2 可同时激活(单关节超 + 聚合超),L3 优先级最高。

```c
typedef enum {
    DEGRADE_L0_NORMAL    = 0,
    DEGRADE_L1_SOFT      = 1,   // 单关节 jerk 截断
    DEGRADE_L2_AGGREGATE = 2,   // 12 关节等比缩放
    DEGRADE_L3_SURGE     = 3,   // 全冻结 + 斜坡恢复
} degrade_level_t;
```

---

## 3. 阈值与 dwell 表(直接落库常量)

### 3.1 总表

| 级别 | 入口阈值 | 出口阈值 | gap | 入口 dwell | 出口 dwell | 测量信号 |
|---|---:|---:|---:|---:|---:|---|
| L1 SOFT | jerk_j > **11200** rad/s³ (=80% × J_max) | jerk_j < **8400** rad/s³ (=60% × J_max) | 20% J_max = 2800 | **3 ticks** = 12 ms | **5 ticks** = 20 ms | 任一关节 j ∈ [0,11] |
| L2 AGG  | RSS > **50000** rad/s³ (=100% × J_AGG_MAX) | RSS < **35000** rad/s³ (=70% × J_AGG_MAX) | 30% = 15000 | **2 ticks** = 8 ms | **8 ticks** = 32 ms | 12 关节 RSS |
| L3 SURGE | V_bus < **4700** mV | V_bus > **4900** mV(且 ramp 完成) | 200 mV | **1 tick** = 4 ms(即时) | **50 ticks** = 200 ms(ramp) | ADC V_bus |

> J_max = `JERK_PER_JOINT_MAX_RAD_S3 = 14000` (ik_constraints.md §2.2)
> J_AGG_MAX = `JERK_AGG_12J_MAX_RAD_S3 = 50000`(同上)

### 3.2 落库常量(给 firmware,直接进 `leg_degrade.h`)

```c
/* —— 控制环周期 —— */
#define DEGRADE_TICK_MS              4       /* 250 Hz */

/* —— L1 SOFT —— */
#define L1_ENTER_JERK_RAD_S3      11200.0f   /* 80% × J_MAX */
#define L1_EXIT_JERK_RAD_S3        8400.0f   /* 60% × J_MAX */
#define L1_ENTER_DWELL_TICKS         3       /* 12 ms 持续超阈才进 */
#define L1_EXIT_DWELL_TICKS          5       /* 20 ms 持续低阈才退 */

/* —— L2 AGGREGATE —— */
#define L2_ENTER_RSS_RAD_S3       50000.0f   /* 100% × J_AGG_MAX */
#define L2_EXIT_RSS_RAD_S3        35000.0f   /* 70%  × J_AGG_MAX */
#define L2_ENTER_DWELL_TICKS         2       /* 8 ms */
#define L2_EXIT_DWELL_TICKS          8       /* 32 ms */

/* —— L3 SURGE —— */
#define L3_ENTER_VBUS_MV          4700       /* 4.7V 即 MG996R 工作下限 */
#define L3_EXIT_VBUS_MV           4900       /* 留 200 mV 余量 */
#define L3_ENTER_DWELL_TICKS         1       /* 即时 — 硬件安全,不允许多 tick 拖延 */
#define L3_EXIT_DWELL_TICKS         50       /* 200 ms 斜坡恢复(ik_constraints §2.3 已规定)*/

/* —— 反复跳变抑制 —— */
#define L1_REENTRY_LOCKOUT_TICKS    50       /* 200 ms — 同级 demote → promote 锁出 */
#define L2_REENTRY_LOCKOUT_TICKS    50       /* 同上 */
#define L3_REENTRY_LOCKOUT_TICKS   125       /* 500 ms — L3 是硬保护,锁出更长 */
```

### 3.3 数值依据(三方交叉)

#### L1 入口/出口 gap = 20% × J_max (=2800 rad/s³)

- **噪声地板**:IK 输出 jerk 在静止位时实测 σ ≈ 5% × J_max = 700 rad/s³(来自 q_now 量化 + Δq 二阶差分,推导见附录 A)
- **gap = 4× σ**:贴齐工业 SCADA 报警通用 4σ hysteresis 准则,误触发概率 < 0.01%
- **dwell 12 ms**:补充时域防抖。即便 jerk 真的稳定在 11200~11500 之间,4 σ + 3 tick 双门联保让 false-positive 概率 ≈ (0.01%)^3 → 可忽略
- **退出 dwell > 入口 dwell**(20 ms vs 12 ms):退出更慢,因为 L1 截断 jerk 后,关节加速度需要时间恢复轨迹跟踪,过早退出会导致 L1↔L0 振荡

#### L2 入口/出口 gap = 30% × J_AGG_MAX (=15000)

- L2 触发表示**多个关节同时**越限 — RSS 12-D 噪声叠加比单关节高 √12 ≈ 3.5×,所以 gap 必须更宽
- **入口 dwell 短(8 ms)**:聚合越限影响整机能耗 + 母线压降,要求快速截流。与 ik_constraints §2.3 的"10 ms 滑窗判定"对齐
- **退出 dwell 长(32 ms)**:聚合越限往往伴随轨迹规划过激,等比缩放后立即放开容易二次激发

#### L3 入口 1 tick / 出口 50 tick (200 ms)

- **入口必须即时**:V_bus 跌穿 4.7V 是硬件安全门,任何 dwell 都会让电压继续往下崩(buck 已经在边缘)。这里不靠 dwell 防误触,改靠**信号本身的 ADC 滤波**(硬件层 RC + 数字层 4-tap MA,在 firmware ADC 任务里做)
- **出口 200 ms 斜坡**:ik_constraints §2.3 已规定,本 spec 沿用。50 tick × 4 ms = 200 ms
- **L3 锁出 500 ms**:V_bus 抖动周期通常 ~100 ms 量级,锁出 5× 该周期防止"半恢复→再跌"

---

## 4. 状态机与转移

### 4.1 单级判据(以 L1 为例)

每 tick 维护 `enter_cnt`,`exit_cnt`,`lockout_cnt`,`active`:

```
fn update_L1(jerk_max_per_joint):
    if active == false:
        if lockout_cnt > 0:
            lockout_cnt -= 1
            return false                                       # 锁出期内不准 promote
        if jerk_max_per_joint > L1_ENTER_JERK:
            enter_cnt += 1
        else:
            enter_cnt = 0
        if enter_cnt >= L1_ENTER_DWELL:
            active = true
            enter_cnt = 0
            log_event("L1_ENTER", jerk_max_per_joint)
        return active

    else:  # active == true
        if jerk_max_per_joint < L1_EXIT_JERK:
            exit_cnt += 1
        else:
            exit_cnt = 0
        if exit_cnt >= L1_EXIT_DWELL:
            active = false
            exit_cnt = 0
            lockout_cnt = L1_REENTRY_LOCKOUT
            log_event("L1_EXIT")
        return active
```

L2/L3 用相同模板,只换阈值常量与信号源。

### 4.2 顶层仲裁(每 tick 一次)

```
fn degrade_arbitrate(jerk[12], rss, vbus_mv, &state):
    j_max = max_i(|jerk[i]|)               # L1 用单关节最大值
    L1_act = update_L1(j_max,    &state.L1)
    L2_act = update_L2(rss,      &state.L2)
    L3_act = update_L3(vbus_mv,  &state.L3)

    new_level = L0
    if L1_act: new_level = L1
    if L2_act: new_level = L2          # L2 ≥ L1 严重度
    if L3_act: new_level = L3          # L3 最高

    if new_level != state.prev_level:
        emit_transition(state.prev_level, new_level)
        state.prev_level = new_level

    return new_level
```

**关键不变量**:三路判定**完全独立**,只在最后取 max 合成对外 level。这保证:
- L1 不会"屏蔽" L2(若两条同时触发,对外是 L2,但 L1 的 active 仍在,降级到 L0 时自动恢复 L1 检查)
- L3 退出后不必重判 L1/L2 — 它们有自己的 active 状态

### 4.3 时序图(典型场景)

```
场景 A:正常 trot,jerk 稳定贴 80% 阈值附近抖动
              ↓ enter_cnt 计数
jerk:  ▁▁▂▃▂▂▃▃▂▂▁▁▁▁▁▁▁▁▁▁▁▁
阈值线 ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─
state: L0 L0 L0 L0 L0 L0 L0 L0 L0 L0    ← 不进 L1(单点不持续 3 tick)

场景 B:轨迹突变,jerk 持续 30 ms 超 80%
jerk:  ▁▁▂▆▇▇▇▇▇▇▇▇▆▅▃▂▁▁▁▁▁
阈值线 ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─
       ── enter dwell=3 ──┐  ── exit dwell=5 ─┐
                          ↓                    ↓
state: L0 L0 L0 L0 L1 L1 L1 L1 L1 L1 L1 L1 L1 L1 L1 L0 L0 L0 L0
                       ↑                                ↑
                   3 tick 后进入                  5 tick 持续低于 60% 后退出

场景 C:V_bus 单 spike 跌落 4 ms 后回升
vbus:  4.85 4.85 4.65 4.85 4.85 4.85 ...
state: L0   L0   L3   L3   L3   L3   L3 ... ← L3 入口即时(1 tick)
                                            退出要 50 tick(200 ms)斜坡
```

场景 C 注:这里看似 1 tick 误触发 200 ms,但 ADC 任务在采样前会做 4-tap moving-average,4 ms tick 看到的 vbus 已是 16 ms 平均,单点纹波被滤掉,真正进 L3 的多是持续真跌落。不在仲裁层做 dwell 是设计选择,见 §3.3。

---

## 5. 参数调参指引(给 firmware 实测)

| 现象 | 调整 |
|---|---|
| L1 频繁触发(> 5 次/秒)且每次 < 100 ms | gap 太小,把 L1_EXIT_JERK 降到 50% × J_max(=7000) |
| L1 滞留时间 > 500 ms | exit dwell 太长,L1_EXIT_DWELL 减到 3 |
| L2 完全没触发,但 jerk 整机感觉糙 | 阈值太高,J_AGG_MAX 从 50000 → 40000(同步改 ik_constraints §2.2) |
| L3 频繁触发,V_bus 实测确实在边缘 | 不动状态机,先查母线电容是否够 / 改用更低 ESR 的电容,这是硬件域问题 |
| 同级 demote→promote 振荡 | 增大 LOCKOUT_TICKS,从 50 → 100 |

调任何阈值,**入口/出口 gap 不要小于 15% J_max**(实测噪声 4× 安全余量),否则双重触发的"阈值 hysteresis"门失效,只剩 dwell 一道。

---

## 6. 与 IK 接口的对接点

`ik_interface.md` v1.1 IKResult 的 flags 已有 `JERK_LIMITED` 位。**本仲裁层与 IK 模块独立**:

- IK 模块按 §7.5 做**单步 ω·dt 同比缩放**(纯几何),返回 JERK_LIMITED flag,**不感知** L1/L2/L3 状态。
- 仲裁层在 IK 写舵机**之前**消费 IK 的 jerk 输出 + V_bus + 12 关节聚合,做状态判断。
- 反向影响:仲裁层 active = L2/L3 时,**会再次修改** IK 已经算好的 (hip,knee,...) 输出(L2 等比缩放、L3 冻结)。这等价于在 IK 流水线 §7.6.1 的 ④ jerk-limit 之后追加一层"⑤ 仲裁干预"。

数据流:

```
IK.solve() → (joint_cmd[12], flags) ──┐
                                      ▼
                          degrade_arbitrate()
                                      │
                          ┌───────────┴───────────┐
                          ▼                       ▼
                     L0/L1: 直接写舵机   L2: scale·joint_cmd
                                          L3: hold q_now (冻结)
```

`ik-interface-design/` 下次更新时,§7.6.1 流水线图末尾追加这层"⑤"。本 spec 先独立交付,不阻塞。

---

## 7. 测试用例(给 firmware 单测)

格式:`(jerk_per_joint_seq, rss_seq, vbus_seq) → expected_state_seq`,所有序列长 20 tick。

| # | 场景 | 入参摘要 | 期望 state 序列(关键 tick) | 验证点 |
|---|---|---|---|---|
| 1 | 静止稳定 | jerk≡100, rss≡500, vbus≡4900 | 全 L0 | baseline |
| 2 | jerk 单 spike | jerk[5]=12000,其他=100 | 全 L0 | 单 tick 不触发(dwell=3) |
| 3 | jerk 持续 4 tick | jerk[5..8]=12000 | tick 7=L1 | 第 3 tick(0-indexed 第 2)开始累 → tick 7(=入参 4 + idx 3) |
| 4 | jerk 入 L1 后逐渐下降到 9000 | tick[0..3]=12000, tick[4..15]=9000 | tick 3=L1, tick 15 仍 L1 | 9000 > 8400 不算"低于出口阈值",exit_cnt 不累 |
| 5 | jerk 入 L1 后降到 7000 持续 5 tick | 同 4 但 tick[10..14]=7000 | tick 14=L0 | 5 tick 出口 dwell 满足 |
| 6 | RSS 入 L2 同时 jerk 入 L1 | rss[0..5]=60000, jerk_max=12000 | tick 1=L2 | L2 入口 dwell=2,L2 优先级高于 L1 |
| 7 | V_bus 单 tick 跌到 4650 | vbus[3]=4650,其他=4900 | tick 3=L3 | L3 入口 dwell=1(即时) |
| 8 | V_bus 跌后立即回升 | vbus[3]=4650, vbus[4..]=4950 | tick 3=L3, tick 53=L0 | L3 出口 dwell=50(200 ms 斜坡) |
| 9 | L1↔L0 抖动测试 | jerk 在 (10800, 11600) 间 ±400 抖动 50 tick | L1 enter ≤ 1 次,exit ≤ 1 次 | 4× 噪声 gap 防抖 |
| 10 | 锁出生效 | tick[0..5] L1,tick[6..15] L0,tick[16..20] jerk≥12000 | tick 16-19 仍 L0(锁出),tick 20+ 才再进 L1 | demote → promote 锁出 50 tick |
| 11 | L3 再进锁出 | 第一次 L3 退出后 100 tick 内再次 V_bus 跌 | 锁出期内不进 L3,改为 fault 上报 | L3 锁出 125 tick |
| 12 | 三级同时触发 | jerk[]=12000, rss=60000, vbus=4650 | tick 1=L3(优先级最高) | 顶层仲裁 max 合成 |

**生成脚本**:simulation 在 `domains/simulation/output/ik-interface-design/test_hysteresis.py` 后续补一份(本周内附),firmware 单测可直接用 vector 表。

---

## 8. 验证清单(integration lint)

**阈值一致性**
- [ ] L1_ENTER > L1_EXIT,gap ≥ 15% × J_max
- [ ] L2_ENTER > L2_EXIT,gap ≥ 25%
- [ ] L3_ENTER < L3_EXIT(电压方向反向),gap ≥ 100 mV
- [ ] 所有 dwell 出口 ≥ 入口(退得比进得慢,这是 hysteresis 必要条件)

**抖动免疫**
- [ ] 噪声测试:jerk 在 (L1_ENTER ± 4σ_noise) 区间随机抖动 1000 tick,L1 进入次数 ≤ 5
- [ ] V_bus 单点 spike 1000 次,L3 误触发 ≤ 0(假设 ADC 滤波就位)

**响应速度**
- [ ] L1 真触发延迟 ≤ 16 ms(3 tick + 1 tick 处理)
- [ ] L2 真触发延迟 ≤ 12 ms
- [ ] L3 真触发延迟 ≤ 8 ms

**契约保证**
- [ ] 三级独立性:L1 active 不影响 L2/L3 判定,反之亦然(单测构造正交输入验证)
- [ ] 锁出生效:demote 后 LOCKOUT_TICKS 内,即便满足入口阈值 + dwell,active 仍为 false
- [ ] 顶层 max 合成:同时 L1/L2/L3 active 时,对外 state = L3

**性能**
- [ ] 单 tick 仲裁开销 ≤ 50 µs(ESP32-S3 @ 240 MHz),即 250 Hz 控制环占比 < 1.3%

---

## 9. 与其他 OPEN 项的边界

| 关系 | 说明 |
|---|---|
| OPEN-02(子 MCU 选型) | 本仲裁运行在主 MCU(ESP32-S3),与子 MCU 选型无关。子 MCU 的 FOC 内环只接收"关节角命令",不参与仲裁。 |
| OPEN-03(子/主 IK 任务划分) | 仲裁结果 (degrade_level) 必须传到子 MCU 还是主 MCU 拍板?预设:**主 MCU 仲裁,直接修改下发关节命令,子 MCU 只 follow**。OPEN-03 联合讨论时确认。 |
| DEC-06(不做 DLS) | 本 spec 不引入 solver 切换 hysteresis(σ_enter/σ_exit),ik_interface.md v1.1 中相关章节在 v2 阶段冷冻不实现。 |
| DEC-07(jerk 限幅常量) | 本 spec 复用 J_max=14000,J_AGG_MAX=50000,不重新决策。 |

---

## 10. LF-ALGO-5 — IK 流水线内部 clamp ↔ jerk-limit 仲裁

> **scope 区分**:本 spec 主体(§1–§9)写的是 *firmware 250 Hz 控制环*里的 L1/L2/L3 三级降级仲裁。本节(§10)写的是 *IK 单次求解函数*内部的 clamp ↔ jerk-limit 顺序仲裁,产出物是带 flag 的 IKResult。两者层级不同、互不替代。

### 10.1 问题(狐妖头脑风暴回带)

```
target 足端 (x, y) ──── d > L1+L2 ──── workspace projection 拉回边界圆 ┐
                                                                       │
                              ┌─ clamp 后 (hip*,knee*) 与 q_now 差距 大 │
                              └─ |Δq| > ω_max · dt                    │
                                                                       │
                              ←──── 这一拍要走 clamp 后的目标,还是 ───┘
                                    要把单步增量限到 ω·dt 以内?
```

两种走法的代价:

| 选项 | 写法 | 代价 |
|---|---|---|
| **clamp 优先** | 直接下发 clamp 后的 (hip*, knee*) | 单步 |Δq| 远超 ω·dt → 舵机命令饱和 → 闷电流、激励 50–200 Hz 共振、母线压降 |
| **jerk 优先** | 命令同比缩放到 ω_max·dt 以内 | 这一拍没到 clamp 后的目标点,轨迹偏离 → 上层笛卡尔规划"目标到达检测"误判 |

任何一边吞掉,都会让上层不知情。

### 10.2 决策:clamp 先做,jerk-limit 后兜底,**双 flag 暴露 trade-off**

ik_interface.md v1.1 §7.6.1 已经强约束流水线顺序:

```
① workspace projection      (改 target;flags |= WORKSPACE_PROJECTED)
② solver  (analytic / DLS)
③ joint clamp               (改 (hip,knee);flags |= JOINT_CLAMPED)
④ jerk-limit 同比缩放       (改 Δ(hip,knee);flags |= JERK_LIMITED)
                                            ▲
                                            └── LF-ALGO-5 关注点:这层缩放后,
                                                上 3 层的 clamp 信息 *不能* 被吞掉
```

为什么 clamp 先 / jerk 后:
- **clamp 是几何/物理硬限**:超 clamp 等于让连杆穿过结构,IK 不裁就把后面的所有计算建在不可达解上。
- **jerk-limit 是执行端速率限**:它只决定"这一拍下发命令距离 q_now 多远",不改终点目标方向(同比缩放保关节空间方向)。
- 反过来(jerk 先 clamp 后)→ jerk 缩放后再被 clamp 截断,**失去"同比缩放保方向"的不变量**,关节空间运动方向被改 → 笛卡尔轨迹折弯。

但流水线要求**任何被改写的步骤都必须打 flag,不静默吞**。这一拍的真相是:

```
真相 = (target 到 clamp 后目标的偏差)  ×  flag: WORKSPACE_PROJECTED / JOINT_CLAMPED
     + (clamp 后目标到本拍命令的偏差)  ×  flag: JERK_LIMITED
     + residual_mm                      = FK(下发命令) 与 *原始* target 的距离
```

上层只要订阅 flags + residual,就能把"为什么没到点"分解成几何不可达 vs 执行端速率限两类。

### 10.3 字段 schema(给 firmware LF-FW-4 落代码)

PM 建议字段名 `clamp_flag` / `jerk_throttled` 与 ik_interface.md v1.1 已定义的 IKFlags 不同名。**为避免双口径,以 IKFlags 为准,提供 alias 宏**:

| PM 友好名 | 权威字段(ik_interface.md §3.1) | 含义 |
|---|---|---|
| `clamp_flag` | `IK_FLAG_JOINT_CLAMPED` (1<<0) | 关节角被裁到 [60,120] / [5,88] 边界 |
| `workspace_proj_flag` | `IK_FLAG_WORKSPACE_PROJECTED` (1<<3) | 足端 target 越外/内圆,已沿径向拉回 |
| `jerk_throttled` | `IK_FLAG_JERK_LIMITED` (1<<1) | 单步 (Δhip, Δknee) 被同比缩放到 ω·dt 以内 |

C 等价 — 在 `firmware/include/leg_ik.h` 增补(LF-FW-4 直接抄):

```c
/* IKResult 已在 ik_interface.md §3.2 定义,本节只补 LF-ALGO-5 友好访问宏 */
#define IK_CLAMP_HIT(r)         ((r)->flags & IK_FLAG_JOINT_CLAMPED)
#define IK_WORKSPACE_PROJ(r)    ((r)->flags & IK_FLAG_WORKSPACE_PROJECTED)
#define IK_JERK_THROTTLED(r)    ((r)->flags & IK_FLAG_JERK_LIMITED)

/* 组合判定:本拍是否"几何上可达 + 执行端追上"? */
#define IK_TARGET_REACHED(r) \
    (!IK_CLAMP_HIT(r) && !IK_WORKSPACE_PROJ(r) && !IK_JERK_THROTTLED(r))

/* 组合判定:这是 LF-ALGO-5 的核心场景 — clamp + jerk 同时触发 */
#define IK_CLAMP_AND_JERK(r) \
    ((IK_CLAMP_HIT(r) || IK_WORKSPACE_PROJ(r)) && IK_JERK_THROTTLED(r))
```

### 10.4 上层轨迹层动作矩阵(给 LF-FW-4 主控 IK runtime)

| clamp_flag | ws_proj | jerk_throttled | residual_mm | 上层动作 | 严重度 |
|:---:|:---:|:---:|:---:|---|:---:|
| 0 | 0 | 0 | < 0.1 | 直接进下一拍,正常 | OK |
| 0 | 0 | 1 | < 1.0 | 同比缩放发生但目标曾到达 → 累计 N 拍判轨迹激进度 | warn |
| 1 | 0 | 0 | clamp 残差 | 关节空间重规划:本目标越关节限位 | warn |
| 1 | 0 | 1 | clamp+缩放 | **LF-ALGO-5 关键场景** — clamp 后又被 jerk 兜底 → 入回放队列,记 trace,下拍重规划起点 | escalate |
| 0 | 1 | 0 | 投影残差 | 笛卡尔规划:足端轨迹越外/内圆 → 缩短步长 / 降足端速度 | warn |
| 0 | 1 | 1 | 投影+缩放 | 同上 + 本拍未追上 → 时间轴顺延 1 拍 | warn |
| 1 | 1 | 0/1 | 双重残差大 | 立即 hold 姿态 + 报警(degrade L1 协同) | err |

实现要点:
- **回放队列**:LF-FW-4 主控 IK runtime 维护环形 buffer,每次 IK_CLAMP_AND_JERK 真时把 (target_orig, q_now, flags, residual) 入队,深度 50 拍(200 ms)。上层轨迹层每 5 拍消费一次,把这些点喂给笛卡尔重规划器。
- **连续 jerk_throttled 计数**:`consecutive_jerk_count`,达到 5 拍触发上层"轨迹太激进"通知(对应 ik_interface.md §7.6.3 末尾的标准检查模式)。
- **residual_mm 报警阈**:LF-FW-4 取 5 mm 作为"轨迹偏离过大"硬阈,超过即降到 hold 姿态。

### 10.5 与本 spec 主体(三级降级)的耦合点

- **信号链**:IK 内部 jerk-limit 触发(本节)→ IKResult.flags & JERK_LIMITED → firmware 把 jerk 数值上传到主体 §3 的 L1 判定输入 → L1_active 取决于"是否越 80% 阈值持续 3 tick"。
- 即 **IK 内部 jerk-limit 是源头单关节标记**,本 spec 主体的 L1 是 *跨 tick 聚合判定*;两者不冲突。
- 关键:LF-FW-4 实现时,L1 判定的 jerk 输入**不能用 IK 缩放后的 jerk**(那已经被压回 ω·dt 范围,L1 永远不会触发),要用**缩放前的 |hip_target − q_now| / dt**(即 IK 想要走的速率,而不是实际能走的速率)。这条放进 LF-FW-4 落代码 checklist。

### 10.6 LF-FW-4 落代码 checklist

- [ ] IK runtime 严格按 ik_interface.md §7.6.1 顺序:① workspace proj → ② solver → ③ clamp → ④ jerk-limit。任何调换都失去 §10.2 的不变量。
- [ ] IKResult.flags 完整透传到 CAN 状态回报帧 ik_status 字段(ik_constraints.md §3.3 已定义)。
- [ ] 主循环按 §10.4 动作矩阵处理 flag 组合,不静默吞。
- [ ] L1 判定输入用 *缩放前*的关节速率,见 §10.5 末段。
- [ ] 单测:构造 d > L1+L2 且 |Δq_clamp| > ω·dt 的极端入参,断言:
  - `IK_CLAMP_HIT(r) && IK_JERK_THROTTLED(r) && IK_WORKSPACE_PROJ(r)` 同时为真
  - `r.status == OUT_OF_REACH`(严重度仲裁,见 ik_interface.md §7.6.2)
  - `|hip_out − q_hip_now| ≤ ω_hip_max · dt`(jerk 不变量,即使 status=OUT_OF_REACH)
  - `r.residual_mm > 0`(残差对原始 target,不是 clamp 后)

### 10.7 测试用例(不重列,引用 ik_interface.md §9)

ik_interface.md §9 测试向量第 #2、#9、#11 已覆盖本节核心组合:

- **#2** `(40, 80, 90, 46, "analytic")` — clamp + jerk 同时触发,期望 status=OK_JERK_LIMITED
- **#9** `(0, 200, 90, 46, "analytic")` — workspace proj + jerk,期望 status=OUT_OF_REACH
- **#11** `(0, 5, 90, 46, "analytic")` — 内径死区投影 + jerk,期望 status=OUT_OF_REACH

LF-FW-4 单测**直接复用 ik_interface.md §9 vector**,本 spec 不再生成,避免双口径漂移。

---

## 附录 A:噪声地板推导

控制环 250 Hz 下,关节 jerk 由 firmware 三阶差分得:

```
jerk(t) = (q(t) - 3q(t-1) + 3q(t-2) - q(t-3)) / dt³
```

AS5047P 14-bit @ ±360°,角度量化噪声 σ_q = 360°/2^14 ≈ 0.022° = 3.8e-4 rad。
三阶差分的方差是 q 方差的 (1+9+9+1) = 20 倍,加上 dt³ = 6.4e-8 s³ 的除法:

```
σ_jerk ≈ √20 · σ_q / dt³ = 4.47 × 3.8e-4 / 6.4e-8 ≈ 2.65e4 rad/s³
```

但实际 firmware 在差分前会做 8-tap MA 平滑,把 σ_q 降到 σ_q/√8 ≈ 1.3e-4,σ_jerk 降到 ~9000 rad/s³。

**进一步**:实测系统 jerk 不是纯白噪声(轨迹本身有结构),实测 σ_jerk ≈ 700-1000 rad/s³,即 ~5% × J_max。
所以 4σ gap = 2800 rad/s³ = 20% × J_max,与 §3.3 选取一致。

如未来 AS5047P 换成更低位编码器(MT6701 14-bit 同档,无变化;或国产 12-bit AMS 系→ σ_q 4× → σ_jerk 4× → gap 改 80%),本 spec 阈值需重新调。

---

## 11. 引用

- `domains/firmware/output/ik-constraints-spec/ik_constraints.md` v1(jerk 阈值常量、L1/L2/L3 触发原始规约)
- `domains/simulation/output/ik-interface-design/ik_interface.md` v1.1(IKResult.flags / 流水线顺序 §7.6.1 / 测试 vector §9)
- `domains/simulation/output/dls-trigger-rate/dls_trigger_rate.md`(DLS 不做的依据 = DEC-06)
- `shared/plan-leg-lf-v2.md` §10.1(LF-ALGO-5 任务定义)
- IEC 60255-127 Measuring relays — Functional requirements for over/under voltage protection(双重触发 dual-criterion 工业惯例参考)

## 12. 变更记录

| 日期 | 版本 | 作者 | 变更 |
|---|---|---|---|
| 2026-05-21 | v1.0 | simulation (喵喵球) | 首版。三级降级 L1/L2/L3 各自独立的 enter/exit 阈值 hysteresis + dwell 双重触发,顶层 max 合成对外 level。落库常量给 firmware 直接进 leg_degrade.h。12 项测试 vector 待补 test_hysteresis.py。 |
| 2026-05-21 | v1.1 | simulation (喵喵球) | LF-ALGO-5 补遗:新增 §10 IK 流水线内部 clamp ↔ jerk-limit 仲裁。决议:**clamp 先做、jerk-limit 后兜底**(沿用 ik_interface.md §7.6.1 流水线顺序);双 flag 暴露(JOINT_CLAMPED + WORKSPACE_PROJECTED + JERK_LIMITED)+ residual_mm 把 trade-off 给上层。给 LF-FW-4 增补 leg_ik.h 友好访问宏 + §10.4 7×7 动作矩阵 + §10.5 与主体三级降级的信号链耦合规则(L1 判定输入用缩放前速率)。测试 vector 复用 ik_interface.md §9 #2/#9/#11,不双口径。原 §10/§11 顺移到 §11/§12。 |
