#!/usr/bin/env python3
"""
DoD-2: 工作空间内 1000 次随机足端目标采样,0 NaN / 0 关节越限 / 0 jerk 越限

策略:在 joint_clamps 内拉丁超立方采样关节角 → FK 算足端坐标 →
      把 1000 个**足端坐标**作为 IK 目标喂主控 → 检查反向解出的关节角 + flag。

为什么不直接采足端 bbox: bbox 含不可达点,引入伪 NaN。本 DoD 测的是合法目标内的正确性。

边界用例补强:
  - 50 个 clamp 边界点(距 clamp 边沿 ≤ 0.5°)
  - 20 个 effective_inner / effective_outer 环边点
  - 共 1070 个目标(实际给主控发 1000,边界用例混入)

Input:
    geometry yaml: domains/mechanical/specs/leg-geometry.yaml
    main_uart:     /dev/tty.usb-...  (主控 USB-CDC,接收 set_foot_target 帧)

Output:
    analysis/dod2_random_targets/
        targets.csv            1000 个足端目标 + FK 关节角(seed 固定可重放)
        responses.csv          主控返回的 IK 关节角 + nan/clamp/jerk flag
        verdict.txt            PASS / FAIL + 失败用例摘要

执行:
    python dod2_random_targets.py --geom domains/mechanical/specs/leg-geometry.yaml \\
        --port /dev/tty.usbmodem0001 --out analysis/dod2_random_targets/

注:
    - SEED 固定 = 20260618,保证可重放
    - 主控接口待 firmware LF-FW-5 落 set_foot_target / get_ik_response USB-CDC 协议;
      该协议未 ready 前本脚本走 --dry-run 模式只生成 targets.csv 给 firmware 离线跑。
"""
import argparse
import math
import sys
from pathlib import Path

SEED = 20260618
N_RANDOM = 932
N_CLAMP_BOUNDARY_PER_AXIS_HALF = 8
N_RING_BOUNDARY = 20

JERK_PER_JOINT_MAX = 14000.0   # rad/s³,DEC-07
JERK_AGG_MAX = 50000.0


def fk_2d(hip_pitch_deg, knee_deg, L1, L2):
    """矢状面 2-DOF FK: 返回 (x, y) mm。hip_pitch=0 时 femur 沿 +Y 向下。"""
    a = math.radians(hip_pitch_deg)
    b = math.radians(knee_deg)
    knee_x = L1 * math.sin(a)
    knee_y = L1 * math.cos(a)
    foot_x = knee_x + L2 * math.sin(a + b)
    foot_y = knee_y + L2 * math.cos(a + b)
    return foot_x, foot_y


def fk_3d(hip_abd_deg, hip_pitch_deg, knee_deg, L1, L2):
    """3-DOF FK: 冠状面 abduction 绕 +X 旋转后,把矢状面 (x,y) 映到 (x, y', z)。"""
    fx, fy = fk_2d(hip_pitch_deg, knee_deg, L1, L2)
    c = math.radians(hip_abd_deg)
    return fx, fy * math.cos(c), fy * math.sin(c)


def latin_hypercube(rng, n, lows, highs):
    import numpy as np
    d = len(lows)
    cut = np.linspace(0, 1, n + 1)
    u = rng.uniform(size=(n, d))
    a = cut[:n][:, None] + u * (1.0 / n)
    out = np.empty_like(a)
    for j in range(d):
        out[:, j] = rng.permutation(a[:, j])
    return lows + out * (np.asarray(highs) - np.asarray(lows))


def gen_targets(geom):
    import numpy as np
    rng = np.random.default_rng(SEED)
    L1 = geom["links"]["femur"]["length_mm"]
    L2 = geom["links"]["tibia"]["length_mm"]
    abd_lo, abd_hi = geom["joint_clamps"]["hip_abduction"]["clamp_deg"]
    pit_lo, pit_hi = geom["joint_clamps"]["hip_pitch"]["clamp_deg_motor"]
    knee_lo, knee_hi = geom["joint_clamps"]["knee"]["clamp_deg"]

    angles_random = latin_hypercube(rng, N_RANDOM,
                                    [abd_lo, pit_lo, knee_lo],
                                    [abd_hi, pit_hi, knee_hi])

    boundaries = []
    for clamp_lo, clamp_hi, idx in [
        (abd_lo, abd_hi, 0), (pit_lo, pit_hi, 1), (knee_lo, knee_hi, 2)
    ]:
        for _ in range(N_CLAMP_BOUNDARY_PER_AXIS_HALF):
            base = rng.uniform([abd_lo, pit_lo, knee_lo],
                               [abd_hi, pit_hi, knee_hi])
            for edge in (clamp_lo + 0.3, clamp_hi - 0.3):
                v = base.copy()
                v[idx] = edge
                boundaries.append(v)

    ring_outer = geom["workspace"]["effective_outer_radius_mm"]
    ring_inner = geom["workspace"]["effective_inner_radius_mm"]
    rings = []
    for r in (ring_outer - 1.0, ring_inner + 1.0):
        for _ in range(N_RING_BOUNDARY // 2):
            theta = rng.uniform(-math.pi / 6, math.pi / 6)
            x = r * math.sin(theta)
            y = r * math.cos(theta)
            abd = rng.uniform(abd_lo + 1, abd_hi - 1)
            rings.append((x, y, abd))

    rows = []
    for abd, pit, knee in angles_random:
        x, y, z = fk_3d(abd, pit, knee, L1, L2)
        rows.append({"abd": abd, "pitch": pit, "knee": knee,
                     "fx": x, "fy": y, "fz": z, "kind": "random"})
    for abd, pit, knee in boundaries:
        x, y, z = fk_3d(abd, pit, knee, L1, L2)
        rows.append({"abd": abd, "pitch": pit, "knee": knee,
                     "fx": x, "fy": y, "fz": z, "kind": "clamp_edge"})
    for x, y, abd in rings:
        rows.append({"abd": abd, "pitch": float("nan"), "knee": float("nan"),
                     "fx": x, "fy": y * math.cos(math.radians(abd)),
                     "fz": y * math.sin(math.radians(abd)),
                     "kind": "ring_edge"})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--geom", required=True)
    ap.add_argument("--port", default=None,
                    help="主控 USB-CDC 端口;不传则 dry-run 只生成 targets.csv")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    try:
        import yaml
        import pandas as pd
    except ImportError as e:
        print(f"FATAL: missing dep {e}", file=sys.stderr)
        sys.exit(2)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    geom = yaml.safe_load(Path(args.geom).read_text())
    targets = gen_targets(geom)
    pd.DataFrame(targets).to_csv(out / "targets.csv", index=False)
    print(f"Generated {len(targets)} targets → {out/'targets.csv'}")

    if args.port is None:
        print("dry-run mode (no --port). targets.csv 已落,主控接口 ready 后再跑实测。")
        sys.exit(0)

    # TODO LF-FW-5 提供 set_foot_target / get_ik_response 协议后实现:
    #   1. 打开 args.port,握手
    #   2. 逐条下发 (fx,fy,fz),250 Hz 节拍读 ik_response
    #   3. 收 (theta_abd, theta_pitch, theta_knee, flag_nan, flag_clamp, flag_jerk)
    #   4. 写 responses.csv,统计 verdict
    print("FATAL: USB-CDC protocol not yet implemented in LF-FW-5. "
          "Re-run after firmware confirms set_foot_target/get_ik_response.",
          file=sys.stderr)
    sys.exit(4)


if __name__ == "__main__":
    main()
