"""Foot-trajectory gait generator + 2-DOF IK for the sagittal-plane leg.

Convention (leg-local frame, hip joint at origin):
- x: forward, +ve in walking direction
- z: down, +ve toward ground
- Joint angles match the URDF: hip rotates about +y; knee rotates about +y.
- Hip = 0 → thigh straight down. Hip > 0 → thigh swings forward (+x).
- Knee = 0 → shank colinear with thigh. Knee > 0 → shank folds forward.
- Foot position: x = L1 sin(h) + L2 sin(h + k); z = L1 cos(h) + L2 cos(h + k).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

L1 = 0.080
L2 = 0.070   # 对齐 firmware/algo/ik_2dof.py + leg-topo-opt-v1(SPEC-mini 是 0.090)

# Phase offsets per gait, indexed by leg name (FL, FR, RL, RR).
# Trot: diagonal pairs (FL+RR, FR+RL) in phase, opposite pair offset by 0.5.
# Bound: front pair (FL+FR) in phase, rear pair (RL+RR) offset by 0.5.
PHASE_OFFSETS = {
    "trot": {"FL": 0.0, "RR": 0.0, "FR": 0.5, "RL": 0.5},
    "bound": {"FL": 0.0, "FR": 0.0, "RL": 0.5, "RR": 0.5},
}


@dataclass(frozen=True)
class GaitParams:
    name: str
    freq_hz: float          # step frequency (1 / cycle period)
    stride_len: float       # peak-to-peak forward foot travel during stance, m
    foot_clearance: float   # max foot lift above ground during swing, m
    stance_height: float    # nominal hip-to-foot distance when in stance, m
    duty: float = 0.5       # fraction of cycle in stance


def ik_2dof(x: float, z: float, knee_forward: bool = True) -> tuple[float, float]:
    """Analytic IK for the 2-DOF leg. Returns (hip_angle, knee_angle) in rad."""
    r2 = x * x + z * z
    cos_k = (r2 - L1 * L1 - L2 * L2) / (2.0 * L1 * L2)
    cos_k = max(-1.0, min(1.0, cos_k))
    knee = math.acos(cos_k)
    if not knee_forward:
        knee = -knee
    # angle of foot from vertical (down) axis, +ve forward
    alpha = math.atan2(x, z)
    beta = math.atan2(L2 * math.sin(knee), L1 + L2 * math.cos(knee))
    hip = alpha - beta
    return hip, knee


def foot_trajectory(phi: float, gp: GaitParams) -> tuple[float, float]:
    """Foot position (x, z) in leg frame for normalized phase phi in [0, 1).

    Stance: linear sweep from +stride/2 to -stride/2 with foot on ground.
    Swing: cycloidal profile — zero foot velocity at lift-off and touchdown,
    which avoids the impulsive impact spike a sinusoidal/half-sin lift would
    produce. This matches the smooth pickup-and-place trajectory used in
    classical biped/quadruped gait literature.
    """
    phi = phi % 1.0
    s = gp.stride_len
    h0 = gp.stance_height
    if phi < gp.duty:
        u = phi / gp.duty
        x = s / 2.0 - s * u
        z = h0
    else:
        u = (phi - gp.duty) / (1.0 - gp.duty)
        # cycloidal forward sweep: x'(0)=x'(1)=0
        x = -s / 2.0 + s * (u - math.sin(2.0 * math.pi * u) / (2.0 * math.pi))
        # raised-cosine lift: z(0)=z(1)=h0, z'(0)=z'(1)=0, peak lift mid-swing
        z = h0 - gp.foot_clearance * 0.5 * (1.0 - math.cos(2.0 * math.pi * u))
    return x, z


def joint_targets(t: float, gp: GaitParams, leg: str) -> tuple[float, float]:
    """Hip / knee target angles for leg at time t (seconds)."""
    phase = (t * gp.freq_hz + PHASE_OFFSETS[gp.name][leg]) % 1.0
    x, z = foot_trajectory(phase, gp)
    return ik_2dof(x, z)


if __name__ == "__main__":
    # Smoke test: print one cycle of FL torque-side joint targets for trot.
    gp = GaitParams(name="trot", freq_hz=2.0, stride_len=0.06,
                    foot_clearance=0.025, stance_height=0.12)
    for i in range(20):
        t = i / 20.0 * (1.0 / gp.freq_hz)
        h, k = joint_targets(t, gp, "FL")
        print(f"t={t:.3f}s  hip={math.degrees(h):+6.1f}°  knee={math.degrees(k):+6.1f}°")
