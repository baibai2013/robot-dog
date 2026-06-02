"""Simulate trot/bound gaits in PyBullet and dump joint torque time series.

Headless by default; pass --gui for visualization.
The body is held in place by a 6-DOF compliant constraint so the legs cycle
against the ground and we capture clean per-joint torque profiles. This is the
appropriate boundary condition for the mechanical-side topology optimization
input — we want the dynamic load envelope each leg sees during gait, not a
whole-body stability simulation.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import sys
import time
from pathlib import Path

import pybullet as p
import pybullet_data

from gait import GaitParams, joint_targets
from quadruped_urdf import LEGS, write_urdf

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
RESULTS.mkdir(exist_ok=True)


JOINT_NAMES = []
for name, _, _ in LEGS:
    JOINT_NAMES.append(f"hip_{name}")
    JOINT_NAMES.append(f"knee_{name}")


def setup_world(gui: bool, body_height: float, gait: GaitParams):
    cid = p.connect(p.GUI if gui else p.DIRECT)
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, -9.81)
    p.setTimeStep(1.0 / 240.0)
    p.loadURDF("plane.urdf")

    urdf_path = HERE / "quadruped_2dof.urdf"
    write_urdf(str(urdf_path))
    base_pos = [0, 0, body_height]
    # Free base: legs must bear body weight in stance — that's the load case
    # the topology optimization actually cares about.
    body = p.loadURDF(str(urdf_path), base_pos, useFixedBase=False)

    # joint name → index map
    joint_map: dict[str, int] = {}
    for i in range(p.getNumJoints(body)):
        info = p.getJointInfo(body, i)
        joint_map[info[1].decode()] = i

    # initialize each joint to its t=0 gait target so the leg starts in pose
    for leg, _, _ in LEGS:
        h, k = joint_targets(0.0, gait, leg)
        p.resetJointState(body, joint_map[f"hip_{leg}"], targetValue=h)
        p.resetJointState(body, joint_map[f"knee_{leg}"], targetValue=k)

    # enable torque sensors on every revolute joint
    for jn in JOINT_NAMES:
        p.enableJointForceTorqueSensor(body, joint_map[jn], enableSensor=True)

    # set ground + foot friction
    p.changeDynamics(0, -1, lateralFriction=1.0, restitution=0.0)
    for leg, _, _ in LEGS:
        shank_link = joint_map[f"knee_{leg}"]  # link index = joint index for child
        p.changeDynamics(body, shank_link, lateralFriction=1.0, restitution=0.0)
    return body, joint_map


def simulate(gait: GaitParams, gui: bool, cycles: float = 3.0,
             warmup_cycles: float = 3.0) -> Path:
    """Run sim and write a CSV containing the LAST full cycle (steady-state).

    We discard `warmup_cycles` worth of data so transient settle does not
    contaminate the torque profile. Returns the CSV path.
    """
    body_h = gait.stance_height + 0.030  # base hip ≈ stance_height above ground
    body, joint_map = setup_world(gui, body_h, gait)

    dt = 1.0 / 240.0
    period = 1.0 / gait.freq_hz
    total_steps = int(round((cycles + warmup_cycles) * period / dt))
    log_start_step = int(round(warmup_cycles * period / dt))
    log_steps = int(round(period / dt))  # one full cycle
    log_end_step = log_start_step + log_steps

    csv_path = RESULTS / f"{gait.name}_torques.csv"
    f_out = open(csv_path, "w", newline="")
    writer = csv.writer(f_out)
    writer.writerow([
        "t_s", "leg", "joint", "joint_id", "phase",
        "target_angle_rad", "actual_angle_rad",
        "actual_velocity_rad_s", "applied_torque_Nm",
    ])

    pos_kp, pos_kd = 1.0, 0.8
    max_force = 10.0  # high ceiling — we want to *measure* required torque, not clip it
    # Lateral stabilizer gains — keeps the 2-DOF (sagittal-only) robot from
    # tipping sideways. The 2-DOF leg has no abduction, so without this the
    # body would roll / yaw immediately and the torque numbers would be
    # contaminated by the resulting fall. Fixing y/roll/yaw to zero while
    # leaving x/z/pitch free is the standard sagittal-plane simplification
    # used for gait studies on legs that lack lateral DOF.
    lat_kp, lat_kd = 200.0, 30.0
    rot_kp, rot_kd = 5.0, 0.8

    real_start = time.time()
    for step in range(total_steps):
        t = step * dt

        # set position targets
        targets: dict[str, float] = {}
        for leg, _, _ in LEGS:
            h, k = joint_targets(t, gait, leg)
            targets[f"hip_{leg}"] = h
            targets[f"knee_{leg}"] = k
        for jn, q_des in targets.items():
            p.setJointMotorControl2(
                body, joint_map[jn],
                controlMode=p.POSITION_CONTROL,
                targetPosition=q_des,
                positionGain=pos_kp,
                velocityGain=pos_kd,
                force=max_force,
            )

        # sagittal-plane lateral stabilizer (corrects y, roll, yaw only)
        base_pos_now, base_orn = p.getBasePositionAndOrientation(body)
        lin_v, ang_v = p.getBaseVelocity(body)
        roll, pitch, yaw = p.getEulerFromQuaternion(base_orn)
        Fy = -lat_kp * base_pos_now[1] - lat_kd * lin_v[1]
        Tx = -rot_kp * roll - rot_kd * ang_v[0]
        Tz = -rot_kp * yaw - rot_kd * ang_v[2]
        p.applyExternalForce(body, -1, [0.0, Fy, 0.0], [0.0, 0.0, 0.0],
                             p.WORLD_FRAME)
        p.applyExternalTorque(body, -1, [Tx, 0.0, Tz], p.WORLD_FRAME)

        p.stepSimulation()
        if gui:
            # rough real-time pacing
            elapsed = time.time() - real_start
            if elapsed < t:
                time.sleep(t - elapsed)

        if log_start_step <= step < log_end_step:
            t_log = (step - log_start_step) * dt
            for leg, _, _ in LEGS:
                phase = (t * gait.freq_hz +
                         {"trot": {"FL": 0.0, "RR": 0.0, "FR": 0.5, "RL": 0.5},
                          "bound": {"FL": 0.0, "FR": 0.0, "RL": 0.5, "RR": 0.5}}[gait.name][leg]) % 1.0
                for joint_kind in ("hip", "knee"):
                    jn = f"{joint_kind}_{leg}"
                    jid = joint_map[jn]
                    q, qd, _, applied_tau = p.getJointState(body, jid)
                    q_des = targets[jn]
                    writer.writerow([
                        f"{t_log:.5f}", leg, joint_kind, jid,
                        f"{phase:.5f}",
                        f"{q_des:.6f}", f"{q:.6f}",
                        f"{qd:.6f}", f"{applied_tau:.6f}",
                    ])

    f_out.close()
    p.disconnect()
    return csv_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gait", choices=["trot", "bound", "all"], default="all")
    ap.add_argument("--gui", action="store_true")
    ap.add_argument("--freq", type=float, default=2.0)
    ap.add_argument("--stride", type=float, default=0.04)
    ap.add_argument("--clearance", type=float, default=0.020)
    # stance_height 默认 0.130 m,对齐 v0(L1+L2=0.150 时留 13% 屈膝余量)
    ap.add_argument("--height", type=float, default=0.130)
    args = ap.parse_args()

    gait_names = ["trot", "bound"] if args.gait == "all" else [args.gait]
    for gn in gait_names:
        gp = GaitParams(name=gn, freq_hz=args.freq, stride_len=args.stride,
                        foot_clearance=args.clearance, stance_height=args.height)
        path = simulate(gp, gui=args.gui)
        print(f"[{gn}] wrote {path}")


if __name__ == "__main__":
    main()
