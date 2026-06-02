#!/usr/bin/env python3
"""
DoD-1: 250 Hz 控制环 IK 解算 worst-case 时间 < 400 µs

Input:
    raw/<ts>/joint_state.csv   columns: timestamp_us, leg_id, theta_abd, theta_pitch, theta_knee, solve_us

Output:
    analysis/dod1_solve_time/
        percentile.csv         p50/p95/p99/p99.9/max,按 leg_id 分组
        histogram.png          解算时间分布
        verdict.txt            PASS / FAIL + 原因

判定:max(solve_us) < 400 → PASS

依赖:
    LF-FW-5 在 joint_state CAN-FD 帧扩展字段加 solve_us(uint16,DWT->CYCCNT 计算)。
    若该字段缺失,本脚本 abort 并提示 firmware 补字段。
"""
import argparse
import sys
from pathlib import Path

THRESHOLD_US = 400
REQUIRED_COLS = ["timestamp_us", "leg_id", "solve_us"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True, help="raw/<ts>/joint_state.csv")
    ap.add_argument("--out", required=True, help="analysis 输出目录")
    args = ap.parse_args()

    try:
        import pandas as pd
        import numpy as np
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as e:
        print(f"FATAL: missing dep {e}", file=sys.stderr)
        sys.exit(2)

    df = pd.read_csv(args.raw)
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        print(f"FATAL: joint_state.csv missing cols {missing}. "
              f"Need LF-FW-5 to add solve_us field. Abort.", file=sys.stderr)
        sys.exit(3)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    rows = []
    for leg_id, sub in df.groupby("leg_id"):
        s = sub["solve_us"].dropna()
        rows.append({
            "leg_id": leg_id,
            "n_samples": len(s),
            "p50_us": s.quantile(0.50),
            "p95_us": s.quantile(0.95),
            "p99_us": s.quantile(0.99),
            "p99_9_us": s.quantile(0.999),
            "max_us": s.max(),
        })
    pct = pd.DataFrame(rows)
    pct.to_csv(out / "percentile.csv", index=False)

    fig, ax = plt.subplots(figsize=(8, 4))
    for leg_id, sub in df.groupby("leg_id"):
        ax.hist(sub["solve_us"], bins=80, alpha=0.5, label=f"leg{leg_id}")
    ax.axvline(THRESHOLD_US, color="r", ls="--", label=f"DoD-1 ≤ {THRESHOLD_US} µs")
    ax.set_xlabel("IK solve time (µs)")
    ax.set_ylabel("count")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "histogram.png", dpi=120)

    worst = pct["max_us"].max()
    verdict = "PASS" if worst < THRESHOLD_US else "FAIL"
    (out / "verdict.txt").write_text(
        f"DoD-1 verdict: {verdict}\n"
        f"max(solve_us) across all legs = {worst:.1f} µs (threshold < {THRESHOLD_US})\n"
    )
    print(f"DoD-1 {verdict}: max={worst:.1f}µs")
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
