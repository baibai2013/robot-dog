#!/usr/bin/env python3
"""
DoD-3: sim ↔ real 同一组足端轨迹,关节角 RMSE < 1°

前置门控:
    LF-MECH-6 + LF-FW-6 calibration_hash 比对必须通过(主控启动无 ECAL_HASH_MISMATCH)。
    本脚本读 raw/<ts>/meta.yaml 中 calibration_hash_check 字段,FAIL 则直接 BLOCK。

Input:
    sim_csv   columns: t_s, theta_abd, theta_pitch, theta_knee   (来自 LF-ALGO-4)
    real_csv  columns: t_s, theta_abd, theta_pitch, theta_knee   (来自 raw/<ts>/joint_state.csv 抽列)
    meta_yaml raw/<ts>/meta.yaml,需含 calibration_hash_check: PASS|FAIL

Output:
    analysis/dod3_sim_real/
        rmse.csv        三关节 RMSE
        overlay.png     三关节 sim/real 叠图
        residual.png    残差直方图
        verdict.txt     PASS / FAIL / BLOCKED

判定:
    max(rmse) < 1.0° → PASS

时间对齐:
    sim 与 real 都以 SYNC 帧 t=0 开始,sim 用 scipy.interpolate.interp1d 重采到 real 250 Hz 时戳。
"""
import argparse
import sys
from pathlib import Path

THRESHOLD_DEG = 1.0
JOINTS = ["theta_abd", "theta_pitch", "theta_knee"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    ap.add_argument("--real", required=True)
    ap.add_argument("--meta", required=True, help="raw/<ts>/meta.yaml")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    try:
        import pandas as pd
        import numpy as np
        import yaml
        from scipy.interpolate import interp1d
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as e:
        print(f"FATAL: missing dep {e}", file=sys.stderr)
        sys.exit(2)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    meta = yaml.safe_load(Path(args.meta).read_text())
    if meta.get("calibration_hash_check") != "PASS":
        msg = (f"DoD-3 BLOCKED: calibration_hash_check = "
               f"{meta.get('calibration_hash_check')!r}.\n"
               "需 LF-MECH-6 + LF-FW-6 SOP 通过后重跑。")
        (out / "verdict.txt").write_text(msg + "\n")
        print(msg)
        sys.exit(5)

    sim = pd.read_csv(args.sim)
    real = pd.read_csv(args.real)

    rmse = {}
    fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    for i, j in enumerate(JOINTS):
        f = interp1d(sim["t_s"], sim[j], bounds_error=False, fill_value="extrapolate")
        sim_resampled = f(real["t_s"])
        residual = real[j].values - sim_resampled
        rmse[j] = float(np.sqrt(np.mean(residual ** 2)))
        axes[i].plot(real["t_s"], real[j], label="real", lw=1)
        axes[i].plot(real["t_s"], sim_resampled, label="sim (resampled)", lw=1, alpha=0.7)
        axes[i].set_ylabel(f"{j} (deg)")
        axes[i].legend(loc="upper right")
        axes[i].set_title(f"{j}  RMSE = {rmse[j]:.3f}°")
    axes[-1].set_xlabel("t (s)")
    fig.tight_layout()
    fig.savefig(out / "overlay.png", dpi=120)

    fig2, ax = plt.subplots(figsize=(8, 4))
    for j in JOINTS:
        f = interp1d(sim["t_s"], sim[j], bounds_error=False, fill_value="extrapolate")
        residual = real[j].values - f(real["t_s"])
        ax.hist(residual, bins=60, alpha=0.5, label=j)
    ax.axvline(THRESHOLD_DEG, color="r", ls="--")
    ax.axvline(-THRESHOLD_DEG, color="r", ls="--", label=f"±{THRESHOLD_DEG}° threshold")
    ax.set_xlabel("real - sim (deg)")
    ax.legend()
    fig2.tight_layout()
    fig2.savefig(out / "residual.png", dpi=120)

    pd.DataFrame([rmse]).to_csv(out / "rmse.csv", index=False)
    worst = max(rmse.values())
    verdict = "PASS" if worst < THRESHOLD_DEG else "FAIL"
    diag = ""
    if verdict == "FAIL":
        signs = {j: (real[j].mean() -
                     interp1d(sim["t_s"], sim[j], bounds_error=False,
                              fill_value="extrapolate")(real["t_s"]).mean())
                 for j in JOINTS}
        if all(abs(v) > 0.5 for v in signs.values()) and len({1 if v > 0 else -1 for v in signs.values()}) == 1:
            diag = "  → 三关节同向偏置,怀疑零位 yaml 漏字段(找 mechanical 复查)"
        elif sum(rmse[j] > THRESHOLD_DEG for j in JOINTS) == 1:
            bad = max(rmse, key=rmse.get)
            diag = f"  → 仅 {bad} 异常,怀疑该关节 FOC 增益(找 firmware)"
        else:
            diag = "  → 模式不明,需人工查 overlay.png 起始时段"

    (out / "verdict.txt").write_text(
        f"DoD-3 verdict: {verdict}\n"
        f"max RMSE = {worst:.3f}° (threshold < {THRESHOLD_DEG})\n"
        f"per-joint: {rmse}\n"
        f"{diag}\n"
    )
    print(f"DoD-3 {verdict}: max RMSE = {worst:.3f}°{diag}")
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
