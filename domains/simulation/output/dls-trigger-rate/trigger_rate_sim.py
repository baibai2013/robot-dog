#!/usr/bin/env python3
"""DLS 触发率估算 — 2-DOF 腿矢状面奇异点采样。

把代表性步态轨迹喂给现役 IK,逐拍计算雅可比 σ_min,统计低于阈值
(即 DLS 阻尼会激活)的样本占比与每秒触发次数。

几何来源: domains/mechanical/specs/leg-geometry.yaml v1.0
IK 来源:  domains/firmware/algo/ik_2dof.py

输出: 控制台表格 + 末尾 JSON。报告文件 dls_trigger_rate.md 由人工据此填写。
"""
from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from typing import Callable

import numpy as np

# ── 腿几何 (leg-geometry.yaml v1.0) ───────────────────────────────────
L1 = 80.0
L2 = 70.0
HIP_CLAMP_DEG = (60.0, 120.0)
KNEE_CLAMP_DEG = (5.0, 88.0)

# σ_min 阈值。详见 dls_trigger_rate.md "阈值取值依据" 一节。
# 单位 mm/rad:foot 速度(mm/s) ≈ σ_min · 关节速度(rad/s)。
# 10 mm/rad 对应 manipulability ≈ knee_inner > 175°(knee_deg < ~6°),
# 此时雅可比条件数突破 ~15,数值反解开始放大噪声。
SIGMA_MIN_THRESHOLD_MM_PER_RAD = 10.0


def fk(hip_deg: float, knee_deg: float) -> tuple[float, float]:
    """与 ik_2dof.py 同分支的 FK(elbow-up,β > 0)。"""
    h = math.radians(hip_deg)
    k = math.radians(knee_deg)
    knee_inner = math.pi - k
    d2 = L1 ** 2 + L2 ** 2 - 2 * L1 * L2 * math.cos(knee_inner)
    d = math.sqrt(max(d2, 0.0))
    if d < 1e-9:
        return (0.0, 0.0)
    cos_beta = (L1 ** 2 + d ** 2 - L2 ** 2) / (2 * L1 * d)
    cos_beta = max(-1.0, min(1.0, cos_beta))
    beta = math.acos(cos_beta)
    alpha = beta + (math.pi / 2 - h)
    return d * math.cos(alpha), d * math.sin(alpha)


def ik(x: float, y: float) -> tuple[float, float]:
    """与 firmware/algo/ik_2dof.py 同算法。"""
    d2 = x * x + y * y
    d = math.sqrt(d2)
    if d > L1 + L2 - 1e-6:
        raise ValueError(f"out of reach: d={d:.2f}")
    if d < abs(L1 - L2) + 1e-6:
        raise ValueError(f"dead zone: d={d:.2f}")
    cos_knee = (L1 * L1 + L2 * L2 - d2) / (2 * L1 * L2)
    cos_knee = max(-1.0, min(1.0, cos_knee))
    knee_inner = math.degrees(math.acos(cos_knee))
    knee_deg = 180.0 - knee_inner
    alpha = math.atan2(y, x)
    cos_hip = (L1 * L1 + d2 - L2 * L2) / (2 * L1 * d)
    cos_hip = max(-1.0, min(1.0, cos_hip))
    beta = math.acos(cos_hip)
    hip_deg = 90.0 - math.degrees(alpha - beta)
    return hip_deg, knee_deg


def jacobian(hip_deg: float, knee_deg: float, eps_rad: float = 1e-4) -> np.ndarray:
    """∂(x,y)/∂(hip_rad, knee_rad),中心差分,单位 mm/rad。"""
    eps_deg = math.degrees(eps_rad)
    xhp, yhp = fk(hip_deg + eps_deg, knee_deg)
    xhm, yhm = fk(hip_deg - eps_deg, knee_deg)
    xkp, ykp = fk(hip_deg, knee_deg + eps_deg)
    xkm, ykm = fk(hip_deg, knee_deg - eps_deg)
    return np.array([
        [(xhp - xhm) / (2 * eps_rad), (xkp - xkm) / (2 * eps_rad)],
        [(yhp - yhm) / (2 * eps_rad), (ykp - ykm) / (2 * eps_rad)],
    ])


def svd_metrics(hip_deg: float, knee_deg: float) -> tuple[float, float]:
    s = np.linalg.svd(jacobian(hip_deg, knee_deg), compute_uv=False)
    return float(s[0]), float(s[-1])


# ── 站立姿态 ────────────────────────────────────────────────────────
STAND_HIP_DEG = 85.0
STAND_KNEE_DEG = 50.0
STAND_X, STAND_Y = fk(STAND_HIP_DEG, STAND_KNEE_DEG)


# ── 三档场景 ────────────────────────────────────────────────────────
@dataclass
class Scenario:
    name: str
    description: str
    duration_s: float
    rate_hz: int
    target: Callable[[float], tuple[float, float]]


def make_scenarios() -> list[Scenario]:
    xs, ys = STAND_X, STAND_Y

    # 场景 1 — 正常 trot:2 Hz 步频,矢状步长 ±20 mm,抬腿 12 mm。
    # 工作空间中段,不刻意逼近边界。
    def normal_trot(t: float) -> tuple[float, float]:
        omega = 2 * math.pi * 2.0
        dx = 20.0 * math.sin(omega * t)
        dy = -12.0 * max(0.0, math.sin(omega * t + math.pi / 2))
        return xs + dx, ys + dy

    # 场景 2 — 极限步态:3 Hz,步长 ±35 mm,抬腿 28 mm,
    # 周期性把足端推到外圆附近(d → 145+ mm,knee_deg → 5° 端)。
    def extreme_gait(t: float) -> tuple[float, float]:
        omega = 2 * math.pi * 3.0
        # 正弦 + 慢漂移让足端短时贴外圆
        dx = 35.0 * math.sin(omega * t) + 6.0 * math.sin(omega * t * 0.25)
        dy = -28.0 * max(0.0, math.sin(omega * t + math.pi / 2))
        return xs + dx, ys + dy

    # 场景 3 — 跌倒恢复:可达环域内随机航点遍历,
    # 模拟翻身/站起阶段对工作空间的探索性扫掠。
    # 跌倒恢复要把足端推到边界(扒地、找支点),所以 50% 航点偏置到外圆附近(d∈[140,148.5]),
    # 50% 在常规可达环域均匀采样。
    rng = np.random.default_rng(20260521)
    waypoints: list[tuple[float, float]] = []
    while len(waypoints) < 240:
        if rng.random() < 0.5:
            d = rng.uniform(140.0, 148.5)
        else:
            d = rng.uniform(50.0, 140.0)
        a = rng.uniform(math.radians(5), math.radians(85))
        x = d * math.cos(a)
        y = d * math.sin(a)
        try:
            h, k = ik(x, y)
        except ValueError:
            continue
        if (HIP_CLAMP_DEG[0] <= h <= HIP_CLAMP_DEG[1]
                and KNEE_CLAMP_DEG[0] <= k <= KNEE_CLAMP_DEG[1]):
            waypoints.append((x, y))
    seg_dt = 0.10  # 10 Hz 切换 → 求解器以 200 Hz 在 waypoints 间内插

    def fall_recovery(t: float) -> tuple[float, float]:
        idx = int(t / seg_dt) % len(waypoints)
        nxt = (idx + 1) % len(waypoints)
        frac = (t / seg_dt) - int(t / seg_dt)
        x = (1 - frac) * waypoints[idx][0] + frac * waypoints[nxt][0]
        y = (1 - frac) * waypoints[idx][1] + frac * waypoints[nxt][1]
        return x, y

    return [
        Scenario(
            "normal_trot",
            "正常 trot:2 Hz 步频,矢状步长 ±20 mm,抬腿 12 mm。脚端稳定在工作空间中段。",
            10.0, 200, normal_trot,
        ),
        Scenario(
            "extreme_gait",
            "极限步态:3 Hz 步频,步长 ±35 mm,抬腿 28 mm,刻意把足端周期性推到外圆 d≈148 mm 附近。",
            10.0, 200, extreme_gait,
        ),
        Scenario(
            "fall_recovery",
            "跌倒恢复:工作环域内 240 个随机航点连续插值遍历,模拟翻身/站起的工作空间扫掠。",
            20.0, 200, fall_recovery,
        ),
    ]


def evaluate(sc: Scenario, sigma_threshold: float) -> dict:
    n_total = int(sc.duration_s * sc.rate_hz)
    triggers = 0
    valid = 0
    unreachable = 0
    clamp_violations = 0
    sigma_samples: list[float] = []
    knee_at_trigger: list[float] = []
    cond_at_trigger: list[float] = []

    for i in range(n_total):
        t = i / sc.rate_hz
        x, y = sc.target(t)
        try:
            hip_deg, knee_deg = ik(x, y)
        except ValueError:
            unreachable += 1
            continue
        if not (HIP_CLAMP_DEG[0] <= hip_deg <= HIP_CLAMP_DEG[1]
                and KNEE_CLAMP_DEG[0] <= knee_deg <= KNEE_CLAMP_DEG[1]):
            clamp_violations += 1
            continue
        valid += 1
        s_max, s_min = svd_metrics(hip_deg, knee_deg)
        sigma_samples.append(s_min)
        if s_min < sigma_threshold:
            triggers += 1
            knee_at_trigger.append(knee_deg)
            cond_at_trigger.append(s_max / max(s_min, 1e-9))

    return {
        "scenario": sc.name,
        "description": sc.description,
        "duration_s": sc.duration_s,
        "rate_hz": sc.rate_hz,
        "samples_total": n_total,
        "samples_unreachable": unreachable,
        "samples_clamp_blocked": clamp_violations,
        "samples_valid_solves": valid,
        "triggers_below_threshold": triggers,
        "trigger_rate_per_s": round(triggers / sc.duration_s, 2),
        "trigger_pct_of_valid": round((triggers / valid * 100.0) if valid else 0.0, 2),
        "trigger_pct_of_total": round(triggers / n_total * 100.0, 2),
        "sigma_min_min": round(min(sigma_samples), 2) if sigma_samples else float("nan"),
        "sigma_min_p05": round(float(np.percentile(sigma_samples, 5)), 2) if sigma_samples else float("nan"),
        "sigma_min_median": round(float(np.median(sigma_samples)), 2) if sigma_samples else float("nan"),
        "sigma_min_p95": round(float(np.percentile(sigma_samples, 95)), 2) if sigma_samples else float("nan"),
        "knee_deg_at_trigger_p95": (round(float(np.percentile(knee_at_trigger, 95)), 2)
                                    if knee_at_trigger else float("nan")),
        "cond_number_at_trigger_p95": (round(float(np.percentile(cond_at_trigger, 95)), 2)
                                       if cond_at_trigger else float("nan")),
    }


def main() -> int:
    print(f"# DLS trigger rate scan")
    print(f"#   geometry  L1={L1} mm, L2={L2} mm")
    print(f"#   clamps    hip{HIP_CLAMP_DEG} knee{KNEE_CLAMP_DEG}")
    print(f"#   stand     hip={STAND_HIP_DEG}°, knee={STAND_KNEE_DEG}° → "
          f"foot=({STAND_X:.1f}, {STAND_Y:.1f}) mm")
    print(f"#   threshold σ_min < {SIGMA_MIN_THRESHOLD_MM_PER_RAD} mm/rad")
    print()

    results = []
    for sc in make_scenarios():
        r = evaluate(sc, SIGMA_MIN_THRESHOLD_MM_PER_RAD)
        results.append(r)
        print(f"## {r['scenario']}")
        for k, v in r.items():
            if k in ("scenario", "description"):
                continue
            print(f"   {k:32s} = {v}")
        print()

    out = {
        "geometry": {
            "L1_mm": L1, "L2_mm": L2,
            "hip_clamp_deg": list(HIP_CLAMP_DEG),
            "knee_clamp_deg": list(KNEE_CLAMP_DEG),
        },
        "sigma_min_threshold_mm_per_rad": SIGMA_MIN_THRESHOLD_MM_PER_RAD,
        "stand_pose": {
            "hip_deg": STAND_HIP_DEG, "knee_deg": STAND_KNEE_DEG,
            "foot_xy_mm": [round(STAND_X, 2), round(STAND_Y, 2)],
        },
        "results": results,
    }
    print("---JSON---")
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
