"""Drop test:静止释放整机,捕捉触地冲击瞬态。

每个高度 30/60/100 mm 跑 5 次,捕捉触地前 50ms ~ 触地后 200ms 的:
  - 4 腿 × (τ_hip, τ_knee)
  - 4 腿 × (F_z_contact, F_x_contact) (足端 ground reaction)

输出:
  results/drop_<H>mm_run<i>.csv     单次 ±200ms 时序
  results/drop_envelope.csv         3 高度 × 4 腿,mean/p95/max(|τ|, |F|)
  results/drop_summary.json         同 envelope 的 JSON 视图

每次 run 加小初始扰动(基姿态 ±2° pitch + ±0.005m horizontal),让统计反映
真实环境中的姿态不一致。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pybullet as p
import pybullet_data

from gait import ik_2dof
from quadruped_urdf import LEGS, write_urdf

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
RESULTS.mkdir(exist_ok=True)

JOINT_NAMES = []
for name, _, _ in LEGS:
    JOINT_NAMES.append(f"hip_{name}")
    JOINT_NAMES.append(f"knee_{name}")

# 站立姿态:足端在 hip 正下方 stance_h
STANCE_H = 0.130
STANCE_X = 0.0
STANCE_HIP, STANCE_KNEE = ik_2dof(STANCE_X, STANCE_H)

DT = 1.0 / 1000.0          # 1ms 采样
WINDOW_PRE_MS = 50          # 触地前 50ms
WINDOW_POST_MS = 200        # 触地后 200ms
SETTLE_TIMEOUT_S = 0.5      # 最长跑 500ms 等触地


def setup_world(drop_h_m: float, seed: int) -> tuple[int, int, dict[str, int]]:
    p.resetSimulation()
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, -9.81)
    p.setTimeStep(DT)
    plane = p.loadURDF("plane.urdf")
    urdf_path = HERE / "quadruped_2dof.urdf"
    write_urdf(str(urdf_path))

    rng = random.Random(seed)
    # 初始扰动:位置 ±5mm xy,姿态 ±2° pitch
    px = rng.uniform(-0.005, 0.005)
    py = rng.uniform(-0.005, 0.005)
    pitch = rng.uniform(-2.0, 2.0) * math.pi / 180.0
    # base_z 算法:foot 在地面之上 drop_h_m,foot = base_z - body_h/2 - stance_h
    # → base_z = drop_h_m + body_h/2 + stance_h
    from quadruped_urdf import BODY_HEIGHT  # 0.050
    base_z = drop_h_m + BODY_HEIGHT / 2 + STANCE_H
    quat = p.getQuaternionFromEuler([0.0, pitch, 0.0])
    body = p.loadURDF(str(urdf_path), [px, py, base_z], quat, useFixedBase=False)

    joint_map: dict[str, int] = {}
    for i in range(p.getNumJoints(body)):
        info = p.getJointInfo(body, i)
        joint_map[info[1].decode()] = i

    # 初始关节位置 = 站立姿态
    for leg, _, _ in LEGS:
        p.resetJointState(body, joint_map[f"hip_{leg}"], STANCE_HIP)
        p.resetJointState(body, joint_map[f"knee_{leg}"], STANCE_KNEE)

    # 扭矩传感
    for jn in JOINT_NAMES:
        p.enableJointForceTorqueSensor(body, joint_map[jn], enableSensor=True)

    # 接触参数:跟 run_sim.py(trot/bound)同口径,只设 friction/restitution,
    # contactStiffness/Damping 用 PyBullet 默认(避免数值瞬态尖刺干扰)
    p.changeDynamics(plane, -1, lateralFriction=0.8, restitution=0.0)
    for leg, _, _ in LEGS:
        shank_idx = joint_map[f"knee_{leg}"]
        p.changeDynamics(body, shank_idx, lateralFriction=0.8, restitution=0.0)
    return body, plane, joint_map


def hold_stance(body: int, joint_map: dict[str, int],
                kp: float = 1.5, kd: float = 0.6, max_force: float = 100.0) -> None:
    """PD 控制保持站立姿态。force 上限 100 N·m 远高于 MG996R 1.27 N·m,
    这样 getJointState 读到的是结构*需要*承受的载荷,而不是被电机饱和后
    削平的虚假平稳值(关键 — 这是 FEA 边界条件正确语义)。"""
    for leg, _, _ in LEGS:
        p.setJointMotorControl2(body, joint_map[f"hip_{leg}"],
                                p.POSITION_CONTROL,
                                targetPosition=STANCE_HIP,
                                positionGain=kp, velocityGain=kd, force=max_force)
        p.setJointMotorControl2(body, joint_map[f"knee_{leg}"],
                                p.POSITION_CONTROL,
                                targetPosition=STANCE_KNEE,
                                positionGain=kp, velocityGain=kd, force=max_force)


def sample_step(body: int, plane: int, joint_map: dict[str, int]) -> dict:
    """采当前步状态:每腿关节扭矩 + 接触力。"""
    out = {}
    for leg, _, _ in LEGS:
        h_id = joint_map[f"hip_{leg}"]
        k_id = joint_map[f"knee_{leg}"]
        _, _, _, tau_h = p.getJointState(body, h_id)
        _, _, _, tau_k = p.getJointState(body, k_id)
        # 接触力:shank link vs plane
        cps = p.getContactPoints(bodyA=body, bodyB=plane, linkIndexA=k_id)
        f_z = 0.0
        f_x = 0.0
        for cp in cps:
            n_force = cp[9]
            ldir1 = cp[11]; lf1 = cp[10]
            ldir2 = cp[13]; lf2 = cp[12]
            f_z += n_force        # plane normal 朝 +z
            f_x += ldir1[0] * lf1 + ldir2[0] * lf2
        out[leg] = {"tau_hip": tau_h, "tau_knee": tau_k,
                    "f_z": f_z, "f_x": f_x,
                    "in_contact": 1 if cps else 0}
    return out


def run_one(drop_h_m: float, seed: int) -> dict:
    """单次 drop,返回 ±200ms 时序数据。"""
    body, plane, joint_map = setup_world(drop_h_m, seed)
    pre_buf = []   # 滚动 buffer 装触地前 50ms
    post_buf = []
    n_pre = int(WINDOW_PRE_MS / 1000.0 / DT)
    n_post = int(WINDOW_POST_MS / 1000.0 / DT)
    touchdown_step = -1
    total_max = int(SETTLE_TIMEOUT_S / DT)

    for step in range(total_max):
        hold_stance(body, joint_map)
        p.stepSimulation()
        s = sample_step(body, plane, joint_map)
        s["t_s"] = step * DT

        if touchdown_step < 0:
            # 还没触地 — 写 ring buffer
            pre_buf.append(s)
            if len(pre_buf) > n_pre:
                pre_buf.pop(0)
            # 任一腿接触 = 触地
            if any(s[leg]["in_contact"] for leg, _, _ in LEGS):
                touchdown_step = step
                # 已记录 pre_buf 即触地前 50ms
        else:
            post_buf.append(s)
            if len(post_buf) >= n_post:
                break

    if touchdown_step < 0:
        raise RuntimeError(f"never touched down within {SETTLE_TIMEOUT_S}s")

    # 把 t_s 重新对齐到触地为 t=0
    series = pre_buf + post_buf
    t0 = touchdown_step * DT
    for s in series:
        s["t_s_rel"] = s["t_s"] - t0
    return {"drop_h_mm": drop_h_m * 1000, "seed": seed,
            "touchdown_step": touchdown_step, "series": series}


def write_run_csv(path: Path, run: dict) -> None:
    fields = ["t_s_rel"]
    for leg, _, _ in LEGS:
        for col in ("tau_hip", "tau_knee", "f_z", "f_x", "in_contact"):
            fields.append(f"{leg}_{col}")
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for s in run["series"]:
            row = [f"{s['t_s_rel']:.4f}"]
            for leg, _, _ in LEGS:
                d = s[leg]
                row.append(f"{d['tau_hip']:.5f}")
                row.append(f"{d['tau_knee']:.5f}")
                row.append(f"{d['f_z']:.4f}")
                row.append(f"{d['f_x']:.4f}")
                row.append(d["in_contact"])
            w.writerow(row)


def _windowed_max(arr: list[float], window: int = 5) -> float:
    """滑窗均值后取 max。window=5 即 5ms 平均(dt=1ms),过滤单步数值尖刺。"""
    if len(arr) < window:
        return max(abs(x) for x in arr)
    a = np.abs(np.array(arr))
    kernel = np.ones(window) / window
    smoothed = np.convolve(a, kernel, mode="valid")
    return float(smoothed.max())


def envelope_stats(runs: list[dict]) -> dict:
    """对每高度的 5 次 run,聚合两类峰值:
       - *_raw_peak: 1ms 瞬时峰值(含数值瞬态尖刺,FEA 极端上界)
       - *_sustained_peak: 5ms 滑窗均值峰值(过滤单步毛刺,工程载荷)
    然后统计 mean/p95/max across 5 runs。"""
    by_h: dict[float, dict] = {}
    for run in runs:
        h_mm = run["drop_h_mm"]
        bucket = by_h.setdefault(h_mm, {leg: {} for leg, _, _ in LEGS})
        for leg, _, _ in LEGS:
            tau_h = [s[leg]["tau_hip"] for s in run["series"]]
            tau_k = [s[leg]["tau_knee"] for s in run["series"]]
            f_z = [s[leg]["f_z"] for s in run["series"]]
            f_x = [s[leg]["f_x"] for s in run["series"]]
            metrics = [
                ("tau_hip_raw_peak", max(abs(x) for x in tau_h)),
                ("tau_hip_sustained_peak", _windowed_max(tau_h, 5)),
                ("tau_knee_raw_peak", max(abs(x) for x in tau_k)),
                ("tau_knee_sustained_peak", _windowed_max(tau_k, 5)),
                ("f_z_raw_peak", max(abs(x) for x in f_z)),
                ("f_z_sustained_peak", _windowed_max(f_z, 5)),
                ("f_x_raw_peak", max(abs(x) for x in f_x)),
                ("f_x_sustained_peak", _windowed_max(f_x, 5)),
            ]
            for k, v in metrics:
                bucket[leg].setdefault(k, []).append(v)

    summary = {}
    for h_mm, legs in by_h.items():
        summary[h_mm] = {}
        for leg, peaks in legs.items():
            summary[h_mm][leg] = {}
            for k, vals in peaks.items():
                arr = np.array(vals)
                summary[h_mm][leg][k] = {
                    "mean": float(arr.mean()),
                    "p95": float(np.percentile(arr, 95)),
                    "max": float(arr.max()),
                    "n_runs": len(vals),
                }
    return summary


def write_envelope_csv(path: Path, summary: dict) -> None:
    fields = ["drop_h_mm", "leg", "metric", "mean", "p95", "max", "n_runs"]
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for h_mm in sorted(summary):
            for leg in summary[h_mm]:
                for k, stats in summary[h_mm][leg].items():
                    w.writerow([h_mm, leg, k,
                                f"{stats['mean']:.5f}",
                                f"{stats['p95']:.5f}",
                                f"{stats['max']:.5f}",
                                stats["n_runs"]])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--heights", type=str, default="30,60,100",
                    help="drop heights in mm,逗号分")
    ap.add_argument("--reps", type=int, default=5)
    args = ap.parse_args()

    p.connect(p.DIRECT)

    runs = []
    for h_mm_str in args.heights.split(","):
        h_mm = float(h_mm_str)
        h_m = h_mm / 1000.0
        for i in range(args.reps):
            seed = int(h_mm) * 100 + i
            try:
                run = run_one(h_m, seed)
            except RuntimeError as e:
                print(f"[h={h_mm}mm run={i}] {e}")
                continue
            csv_path = RESULTS / f"drop_{int(h_mm)}mm_run{i}.csv"
            write_run_csv(csv_path, run)
            runs.append(run)
            # 摘要出来,方便观察
            peak_tau_h = max(abs(s[L][k]) for s in run["series"]
                             for L, _, _ in LEGS for k in ("tau_hip", "tau_knee"))
            peak_fz = max(s[L]["f_z"] for s in run["series"] for L, _, _ in LEGS)
            print(f"[h={h_mm}mm run={i}] td_step={run['touchdown_step']} "
                  f"peak_|τ|={peak_tau_h:.3f} N·m  peak_F_z={peak_fz:.2f} N")

    p.disconnect()

    summary = envelope_stats(runs)
    write_envelope_csv(RESULTS / "drop_envelope.csv", summary)
    with (RESULTS / "drop_summary.json").open("w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"\nwrote drop_envelope.csv + drop_summary.json")


if __name__ == "__main__":
    main()
