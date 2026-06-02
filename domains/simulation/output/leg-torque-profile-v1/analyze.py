"""trot/bound 时序 → 每 leg/joint peak/RMS 包络 (torque_envelope.csv)。"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"


def envelope_for(gait: str) -> list[dict]:
    in_path = RESULTS / f"{gait}_torques.csv"
    by_leg_joint = defaultdict(list)
    with in_path.open() as f:
        r = csv.DictReader(f)
        for row in r:
            key = (row["leg"], row["joint"])
            by_leg_joint[key].append(float(row["applied_torque_Nm"]))
    rows = []
    for (leg, joint), arr in sorted(by_leg_joint.items()):
        a = np.array(arr)
        rows.append({
            "gait": gait, "leg": leg, "joint": joint,
            "peak_abs_Nm": float(np.max(np.abs(a))),
            "rms_Nm": float(np.sqrt(np.mean(a ** 2))),
            "p95_abs_Nm": float(np.percentile(np.abs(a), 95)),
        })
    return rows


def main() -> None:
    all_rows = []
    summary = {}
    for gait in ("trot", "bound"):
        if not (RESULTS / f"{gait}_torques.csv").exists():
            continue
        rows = envelope_for(gait)
        all_rows.extend(rows)
        summary[gait] = rows
        print(f"[{gait}] " + ", ".join(
            f"{r['leg']}_{r['joint']} peak={r['peak_abs_Nm']:.2f}"
            for r in rows
        ))

    with (RESULTS / "torque_envelope.csv").open("w", newline="") as f:
        fields = ["gait", "leg", "joint", "peak_abs_Nm", "rms_Nm", "p95_abs_Nm"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in all_rows:
            w.writerow(row)

    with (RESULTS / "torque_summary.json").open("w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"\nwrote {RESULTS}/torque_envelope.csv + torque_summary.json")


if __name__ == "__main__":
    main()
