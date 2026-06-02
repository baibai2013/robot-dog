# LF-FW-5 DoD-1:250 Hz 控制环 worst-case 解算时间 < 400 µs

**口径**:`shared/plan-leg-lf-v2.md §10.3 DoD-1`
**Owner**: firmware (小布丁)
**Status**: methodology v0.1 — 实测数据待 LF-FW-4(主控本地 IK runtime)落 C 后跑

---

## 1. 验收口径

> 250 Hz 控制环 worst-case 解算时间 < 400 µs(包含 fallback 路径)

含义解析:
- **"控制环"** = 主控 ESP32-S3 上的 IK 解算函数 + jerk-limit + clamp。CAN 收发、关节命令编帧不算在内(那是 LF-FW-2 的预算)。
- **"worst-case"** = 至少 N=10000 次连续采样的 P100,**不是** P95/P99。
- **"包含 fallback"** = 必须覆盖所有路径:`analytic` / `analytic_clamped` / `dls`(LF-FW-4 实装后)/ `projected` / 三级降级触发。
- **"< 400 µs"** = 留 1.6 ms 给 CAN 收发 + 4 腿 IK 串行(总 4 ms = 250 Hz 周期)。
  - 原 PM 口径 500 Hz < 100 µs(2 ms 周期 5% 占比)。本项目 250 Hz × 4 倍周期 → 等比放松到 400 µs(10% 占比),依旧留 90% 给其他任务。

参考:`firmware/output/ik-constraints-spec/ik_constraints.md §3.2` 估 ESP32-S3 单腿 IK ~16 µs(release+FK 验算),距 400 µs 有 25× 余量,worst-case 即便算上 cache miss/中断抢占也应远低于 400 µs。

---

## 2. 测量方法

### 2.1 测量点

C 侧 IK 入口 + 出口加 stopwatch:

```c
#include "esp_timer.h"  /* ESP-IDF;Arduino 环境用 micros() */

/* 在 leg_ik_runtime.c 主入口包一层 */
ik_result_t leg_ik_solve_timed(/*...*/) {
    int64_t t0 = esp_timer_get_time();          // µs
    ik_result_t r = leg_ik_solve(/*...*/);
    int64_t dt = esp_timer_get_time() - t0;
    ik_perf_record(dt);                          // 见 §2.2 ring buffer
    return r;
}
```

**不要**用 `millis()` — 分辨率 1 ms,IK 解算时间会被四舍五入到 0/1。

### 2.2 测量样本

ring buffer 记录 N 次解算时间(`uint32_t µs`):

```c
#define IK_PERF_BUF 4096
static uint32_t g_ik_perf[IK_PERF_BUF];
static size_t   g_ik_perf_idx;

void ik_perf_record(int64_t dt_us) {
    g_ik_perf[g_ik_perf_idx++ & (IK_PERF_BUF - 1)] = (uint32_t)dt_us;
}

void ik_perf_dump(void) {
    /* 从串口/CAN 帧吐出 4096 个采样,host 侧算 P50/P95/P99/P100 */
}
```

ring buffer 大小:**4096** 实际是 ~16 秒数据(250Hz),够覆盖一次完整步态周期 + 几次降级触发。

### 2.3 覆盖路径(必须每条都跑到)

| 路径 | 触发方式 |
|---|---|
| `analytic` | 站立 + 平稳步态(中位附近,工作空间深处) |
| `analytic_clamped` | 故意发 hip_pitch 超 ±30° 的目标 |
| `projected` | 故意发足端越外径 / 内径目标 |
| `jerk_limited` | 大跳幅目标(如从站立 → 抬腿满幅 1 个 tick) |
| `dls` | LF-FW-4 接 DLS 后,故意走奇异点(knee → 5° 附近) |
| 三级降级 L1/L2/L3 | 配合 `simulation/output/ik-interface-design/hysteresis.md` 阈值 |

每条路径至少跑 1000 次,合并后取 P100。

### 2.4 干扰因子(worst-case 必须覆盖)

- **CAN-FD 中断**:配合 LF-FW-2 实装,IK 在 CAN RX ISR 抢占下跑
- **AS5047P SPI DMA 中断**:LF-FW-3 实装后开启
- **Cache miss**:首次进入解析路径(冷启动 1000 次)
- **FPU pipeline stall**:连续解析 + DLS 切换的混合路径

### 2.5 报告格式

`output/LF-FW-5/dod1_report.json`:

```json
{
  "n_samples": 4096,
  "us_p50": 12,
  "us_p95": 25,
  "us_p99": 42,
  "us_p100": 87,
  "by_path": {
    "analytic":         {"n": 2010, "p100": 18},
    "analytic_clamped": {"n":  401, "p100": 22},
    "projected":        {"n":  300, "p100": 31},
    "jerk_limited":     {"n":  800, "p100": 28},
    "dls":              {"n":  500, "p100": 87}
  },
  "verdict": "PASS"
}
```

通过条件:`us_p100 < 400` 且 `by_path.*.p100 < 400`。

---

## 3. 当前阻塞

- **B1**:LF-FW-4 主控本地 IK runtime(`leg_ik_runtime.c`)还没落 C — Python 版本时间不可比。
- **B2**:LF-FW-2 CAN-FD 帧定义没冻结,中断负载(干扰因子)不能模拟。
- **B3**:LF-FW-3 子 MCU FOC 没上电,SPI DMA 抢占无法复现。

LF-FW-4 实装(deadline 6/12)后,本测试在 6/13~6/16 跑;6/18 出最终报告时 worst-case 数据进入 `dod1_report.json`。

---

## 4. 风险 & 备选

- **R1**:worst-case > 400 µs(超预算)
  - 应对 1:把 FK 验算移到 debug 模式,release 路径少 8 µs
  - 应对 2:DLS 迭代上限从 20 → 10(精度要求够,见 ik-constraints §3.2)
  - 应对 3:把单腿 IK 改成 4 腿并发(FreeRTOS 多核 pin),P100 直接除 4
- **R2**:Python 估算 16 µs 与板上不一致
  - 风险:cache 行为、FPU 微指令调度与桌面 x86 差大
  - 应对:LF-FW-4 落 C 后做单次 sanity benchmark,如果 release p50 已 > 100 µs,**立刻** escalate 而不是等 6/18

---

## 5. 变更记录
- 2026-05-21 v0.1 firmware 起草测量方法。实测数据待 LF-FW-4 落 C 后回填。
