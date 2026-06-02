"""LF-FW-5 DoD-2:工作空间内 1000 次随机采样 fuzz harness。

验收口径(shared/plan-leg-lf-v2.md §10.3 DoD-2):
    工作空间内 1000 次随机采样 → 0 NaN / 0 关节越限 / 0 jerk 越限

用法:
    cd domains/firmware
    python output/LF-FW-5/dod2_workspace_fuzz.py [--n 1000] [--seed 42]

退出码:
    0  全部 0 违例,通过
    1  存在违例,失败
    2  脚本出错(import 等)

输出:
    output/LF-FW-5/dod2_report.json — 机读
    stdout                            — 人读 summary

采样空间:
    target ∈ leg-geometry workspace.bbox(矢状面 + abduction 摆幅 ±20°),
    用稍宽 envelope 采样,故意覆盖部分 out_of_reach,验证 solver 不崩(返回
    OK_CLAMPED 或 OUT_OF_REACH 都算合法,只要不 NaN / 不越 clamp / 不越 jerk)。

注意 — DoD-2 的"0 关节越限"是指 solver 输出的 (hip_abd, hip_pitch, knee)
均落在 clamp 范围内,而非 target 是否在工作空间内。target 可以越界,
solver 必须自己拉回来。
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

# 让本脚本无论从哪里跑都能找到 algo
HERE = Path(__file__).resolve()
FIRMWARE_ROOT = HERE.parent.parent.parent  # domains/firmware
sys.path.insert(0, str(FIRMWARE_ROOT))

from algo.ik_3dof import (  # noqa: E402
    HIP_ABD_CLAMP_DEG,
    HIP_PITCH_CLAMP_DEG,
    KNEE_CLAMP_DEG,
    OMEGA_HIP_ABD_MAX_DPS,
    OMEGA_HIP_PITCH_MAX_DPS,
    OMEGA_KNEE_MAX_DPS,
    IKFlags,
    IKStatus,
    solve_ik_3dof,
)


# 采样 envelope — 比 yaml workspace.bbox 略宽,故意触发 out_of_reach 边界
SAMPLE_X_RANGE_MM = (-100.0, 160.0)
SAMPLE_Y_RANGE_MM = (40.0, 170.0)
SAMPLE_Z_RANGE_MM = (-60.0, 60.0)

# 250 Hz 控制环
CTRL_DT_S = 0.004

CLAMP_TOL_DEG = 1e-6  # 浮点容差
JERK_TOL_DPS = 1e-3   # 浮点容差(deg/s)


def _is_in_clamp(val: float, lo: float, hi: float, tol: float = CLAMP_TOL_DEG) -> bool:
    return (val >= lo - tol) and (val <= hi + tol)


def _has_nan(*xs: float) -> bool:
    return any(math.isnan(x) or math.isinf(x) for x in xs)


def run_fuzz(n: int, seed: int) -> dict:
    rng = random.Random(seed)

    # 起始关节状态:站立中位
    q_abd = 0.0
    q_pitch = 90.0
    q_knee = 30.0

    # last_solver_path follows the solver suggestion;here 简化每轮重置 analytic
    last_path = "analytic"

    violations = {
        "nan": [],
        "joint_out_of_clamp": [],
        "jerk_violation": [],
    }
    status_counts: dict[str, int] = {s.name: 0 for s in IKStatus}
    flag_counts: dict[str, int] = {f.name: 0 for f in IKFlags if f.name != "NONE"}

    n_in_workspace = 0
    n_clamped = 0

    for i in range(n):
        tx = rng.uniform(*SAMPLE_X_RANGE_MM)
        ty = rng.uniform(*SAMPLE_Y_RANGE_MM)
        tz = rng.uniform(*SAMPLE_Z_RANGE_MM)

        r = solve_ik_3dof(
            tx, ty, tz,
            q_abd, q_pitch, q_knee,
            last_solver_path=last_path,
            dt_s=CTRL_DT_S,
        )

        # NaN 检查
        if _has_nan(r.hip_abd_deg, r.hip_pitch_deg, r.knee_deg, r.residual_mm,
                    r.sigma_min):
            violations["nan"].append({
                "i": i, "target": [tx, ty, tz],
                "out": [r.hip_abd_deg, r.hip_pitch_deg, r.knee_deg],
                "residual_mm": r.residual_mm,
            })

        # 关节越 clamp 检查
        clamp_bad = []
        if not _is_in_clamp(r.hip_abd_deg, *HIP_ABD_CLAMP_DEG):
            clamp_bad.append(("hip_abd", r.hip_abd_deg, HIP_ABD_CLAMP_DEG))
        if not _is_in_clamp(r.hip_pitch_deg, *HIP_PITCH_CLAMP_DEG):
            clamp_bad.append(("hip_pitch", r.hip_pitch_deg, HIP_PITCH_CLAMP_DEG))
        if not _is_in_clamp(r.knee_deg, *KNEE_CLAMP_DEG):
            clamp_bad.append(("knee", r.knee_deg, KNEE_CLAMP_DEG))
        if clamp_bad:
            violations["joint_out_of_clamp"].append({
                "i": i, "target": [tx, ty, tz], "violations": clamp_bad,
            })

        # jerk 检查 — 单步 |Δθ| 必须 ≤ ω_max·dt
        d_abd = abs(r.hip_abd_deg - q_abd)
        d_pitch = abs(r.hip_pitch_deg - q_pitch)
        d_knee = abs(r.knee_deg - q_knee)
        max_abd = OMEGA_HIP_ABD_MAX_DPS * CTRL_DT_S + JERK_TOL_DPS
        max_pitch = OMEGA_HIP_PITCH_MAX_DPS * CTRL_DT_S + JERK_TOL_DPS
        max_knee = OMEGA_KNEE_MAX_DPS * CTRL_DT_S + JERK_TOL_DPS
        jerk_bad = []
        if d_abd > max_abd:
            jerk_bad.append(("hip_abd", d_abd, max_abd))
        if d_pitch > max_pitch:
            jerk_bad.append(("hip_pitch", d_pitch, max_pitch))
        if d_knee > max_knee:
            jerk_bad.append(("knee", d_knee, max_knee))
        if jerk_bad:
            violations["jerk_violation"].append({
                "i": i, "target": [tx, ty, tz], "violations": jerk_bad,
            })

        # 统计
        status_counts[r.status.name] = status_counts.get(r.status.name, 0) + 1
        for f in IKFlags:
            if f != IKFlags.NONE and (r.flags & f):
                flag_counts[f.name] = flag_counts.get(f.name, 0) + 1
        if r.status == IKStatus.OUT_OF_REACH or (r.flags & IKFlags.WORKSPACE_PROJECTED):
            n_clamped += 1
        else:
            n_in_workspace += 1

        # 推进起点(模拟连续控制环)
        q_abd, q_pitch, q_knee = r.hip_abd_deg, r.hip_pitch_deg, r.knee_deg
        last_path = r.solver_path if r.solver_path in ("analytic", "dls") else "analytic"

    return {
        "n_samples": n,
        "seed": seed,
        "ctrl_dt_s": CTRL_DT_S,
        "n_in_workspace": n_in_workspace,
        "n_projected_or_oor": n_clamped,
        "status_counts": status_counts,
        "flag_counts": flag_counts,
        "violations": {
            "nan_count": len(violations["nan"]),
            "joint_out_of_clamp_count": len(violations["joint_out_of_clamp"]),
            "jerk_violation_count": len(violations["jerk_violation"]),
            "nan_first5": violations["nan"][:5],
            "joint_out_of_clamp_first5": violations["joint_out_of_clamp"][:5],
            "jerk_violation_first5": violations["jerk_violation"][:5],
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path,
                    default=HERE.parent / "dod2_report.json")
    args = ap.parse_args()

    report = run_fuzz(args.n, args.seed)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                        encoding="utf-8")

    v = report["violations"]
    total_v = (v["nan_count"]
               + v["joint_out_of_clamp_count"]
               + v["jerk_violation_count"])

    print(f"=== LF-FW-5 DoD-2 fuzz @ N={report['n_samples']} seed={report['seed']} ===")
    print(f"  in_workspace            : {report['n_in_workspace']}")
    print(f"  projected/out_of_reach  : {report['n_projected_or_oor']}")
    print(f"  status counts           : {report['status_counts']}")
    print(f"  flag   counts           : {report['flag_counts']}")
    print(f"  --- violations ---")
    print(f"  NaN                     : {v['nan_count']}")
    print(f"  joint_out_of_clamp      : {v['joint_out_of_clamp_count']}")
    print(f"  jerk_violation          : {v['jerk_violation_count']}")
    print(f"  TOTAL                   : {total_v}")
    print(f"  report                  : {args.out}")

    if total_v == 0:
        print("\nDoD-2  PASS  (0 violations)")
        return 0
    else:
        print("\nDoD-2  FAIL  (有违例,详见 report)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
