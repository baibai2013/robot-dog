#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LF-ALGO-2 — 左前腿 v2 URDF 运动学自检 + 工作空间扫描(纯 stdlib,无 numpy 依赖)

目的:
  1. 验证 zero 位 FK 与 spec zero_position 描述一致(femur/tibia 沿 +Y,
     足端 ≈ [0, 150, 0] mm)。
  2. 验证三关节符号约定与 spec angle_sign_convention 一致。
  3. 扫描 clamp 内工作空间,给出真实可达 bbox,并与 spec.workspace.bbox_mm
     (仅"IK 预筛"估值)对比,标出不一致点(交给 mechanical 复核)。

坐标系:+X 前 / +Y 下 / +Z 右。所有角度=电机角(spec v2 电机角系)。
连杆:L1(femur)=80, L2(tibia)=70 mm。
"""

import json
import math
import os

L1 = 80.0   # femur
L2 = 70.0   # tibia
HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")

CLAMP = {  # 电机角 deg(spec joint_clamps.clamp_deg)
    "hip_abduction": (-20, 20),
    "hip_pitch": (-30, 30),
    "knee": (5, 88),
}


def fk(abd_deg, pitch_deg, knee_deg):
    """正运动学 → 足端 (x,y,z) mm,腿坐标系。

    先做矢状面(XY)pitch+knee 平面链,再用 abduction 绕 +X 把整条腿旋到 YZ。
    pitch/knee 轴 = +Z;abduction 轴 = +X。zero:femur、tibia 均沿 +Y 向下。
    """
    p = math.radians(pitch_deg)
    k = math.radians(knee_deg)
    # 矢状面:绕 +Z 转 θ,downward 向量 (0, d, 0) → (-d sinθ, d cosθ)
    fx = -L1 * math.sin(p)
    fy = L1 * math.cos(p)
    pk = p + k                       # tibia 绝对角(knee 相对 femur 串联)
    x = fx - L2 * math.sin(pk)
    y = fy + L2 * math.cos(pk)
    z = 0.0
    # abduction:绕 +X 转 a, (y,z) → (y cosα - z sinα, y sinα + z cosα)
    a = math.radians(abd_deg)
    ya = y * math.cos(a) - z * math.sin(a)
    za = y * math.sin(a) + z * math.cos(a)
    return x, ya, za


def approx(v, target, tol):
    return abs(v - target) <= tol


def main():
    os.makedirs(RESULTS, exist_ok=True)
    report = {"checks": [], "workspace": {}, "spec_bbox_mismatches": []}

    def check(name, ok, detail):
        report["checks"].append({"name": name, "pass": bool(ok), "detail": detail})

    # ── 1. zero 位 ──
    x0, y0, z0 = fk(0, 0, 0)
    check("zero_pose_foot", approx(x0, 0, 1e-6) and approx(y0, 150, 1e-6) and approx(z0, 0, 1e-6),
          f"foot@zero=({x0:.3f},{y0:.3f},{z0:.3f}) 期望 (0,150,0)")

    # ── 2. 符号约定 ──
    # hip_pitch + → 足端 x 减小(向后)
    xp, _, _ = fk(0, 10, 0)
    check("hip_pitch_sign", xp < x0, f"pitch+10° x={xp:.2f} < {x0:.2f}(应向后)")
    # knee + → tibia 相对 femur 向后折叠(足端 x 减小)
    xk, yk, _ = fk(0, 0, 30)
    check("knee_sign", xk < x0, f"knee+30° x={xk:.2f} < {x0:.2f}(应向后折叠)")
    # hip_abduction + → 足端 z 增大(向外侧 +Z)
    _, _, za = fk(15, 0, 0)
    check("hip_abduction_sign", za > z0, f"abd+15° z={za:.2f} > {z0:.2f}(应向外 +Z)")

    # ── 3. 工作空间扫描(矢状面 + 冠状面)──
    xs, ys, zs = [], [], []
    step = 1
    pr = range(CLAMP["hip_pitch"][0], CLAMP["hip_pitch"][1] + 1, step)
    kr = range(CLAMP["knee"][0], CLAMP["knee"][1] + 1, step)
    ar = range(CLAMP["hip_abduction"][0], CLAMP["hip_abduction"][1] + 1, step)
    for pp in pr:
        for kk in kr:
            x, y, z = fk(0, pp, kk)  # 矢状面(abd=0)
            xs.append(x); ys.append(y); zs.append(z)
    # 冠状面 z 摆幅:在站立姿态(pitch=0,knee=5)上扫 abduction
    z_abd = [fk(aa, 0, 5)[2] for aa in ar]
    y_abd = [fk(aa, 0, 5)[1] for aa in ar]

    bbox = dict(x_min=min(xs), x_max=max(xs), y_min=min(ys), y_max=max(ys),
                z_min=min(z_abd), z_max=max(z_abd), y_lift_min=min(y_abd))
    bbox = {k: round(v, 2) for k, v in bbox.items()}
    report["workspace"]["bbox_mm_real"] = bbox
    report["workspace"]["typical_stand_xy_mm"] = [round(v, 2) for v in fk(0, 0, 5)[:2]]

    # ── 4. 与 spec.workspace.bbox_mm 预筛值对比 ──
    spec_bbox = dict(x_min=-75, x_max=130, y_min=55, y_max=149)
    for key, sv in spec_bbox.items():
        rv = bbox[key]
        if abs(rv - sv) > 12:  # >12mm 视为显著偏差
            report["spec_bbox_mismatches"].append(
                dict(field=key, spec_prefilter=sv, urdf_scan=rv, delta=round(rv - sv, 1)))

    all_pass = all(c["pass"] for c in report["checks"])
    report["all_checks_pass"] = all_pass

    out = os.path.join(RESULTS, "workspace_scan.json")
    with open(out, "w") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # 控制台摘要
    print("=== FK 自检 ===")
    for c in report["checks"]:
        print(f"  [{'PASS' if c['pass'] else 'FAIL'}] {c['name']}: {c['detail']}")
    print("=== 真实可达 bbox (mm) ===")
    print(f"  x∈[{bbox['x_min']}, {bbox['x_max']}]  y∈[{bbox['y_min']}, {bbox['y_max']}]"
          f"  z∈[{bbox['z_min']}, {bbox['z_max']}]")
    if report["spec_bbox_mismatches"]:
        print("=== ⚠️ 与 spec 预筛 bbox 不一致(需 mechanical 复核)===")
        for m in report["spec_bbox_mismatches"]:
            print(f"  {m['field']}: spec={m['spec_prefilter']} vs 扫描={m['urdf_scan']} (Δ{m['delta']})")
    print(f"\n写入 {out}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
