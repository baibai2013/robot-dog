"""Hip joint torque profile for trot / walk gaits — v0 first-cut.

模型假设(v0,留待 v1 用 PyBullet 校准):
  * 单腿 2-DOF 平面模型,L1=80mm(femur), L2=70mm(tibia)
  * 整机质量 m_body=1.5 kg(估:4 腿 × 88g + 8 舵机 × 55g + 电池 + 主控/壳体)
  * 步态:trot 2.5 Hz / duty 0.5 ; walk 1.0 Hz / duty 0.75
  * 足端轨迹:stance 直线后扫(机身前进,足相对髋后退);swing 半正弦抬腿
  * 站立期接触力:垂直分量 = m_body·g / n_stance(trot=2, walk=3),
                  水平分量 = 0.3·F_z·sin(stance_progress·π)(粗略推-拉)
  * 髋扭矩 = 接触力反作用力矩 + 摆腿期连杆惯性力矩 + 重力力矩
  * 其它简化:足-地无滑、机身水平、忽略主体俯仰

输入数据来自 PRD/leg-2dof-v1.md 与 firmware/algo/{ik_2dof,fk_2dof}.py。
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.signal import savgol_filter

# 让本脚本能 import firmware/algo 里的 IK
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "domains" / "firmware"))
from algo.ik_2dof import ik_2dof, L1 as L1_MM, L2 as L2_MM  # noqa: E402

# ---------------------------------------------------------------------------
# 常量(SI)
# ---------------------------------------------------------------------------
L1 = L1_MM / 1000.0          # femur 长度 m
L2 = L2_MM / 1000.0          # tibia 长度 m
M_FEMUR = 0.042              # kg
M_TIBIA = 0.028              # kg
M_BODY = 1.5                 # kg(整机估算)
G = 9.81                     # m/s^2

NOMINAL_HEIGHT = 0.130       # 髋到足的垂直距离(站立中位)
STRIDE = 0.060               # 步长(stance 期足端水平位移,m)
SWING_LIFT = 0.030           # 摆动期最高抬腿(m)

GAITS = {
    "trot": {"freq_hz": 2.5, "duty": 0.50, "n_stance": 2, "fx_ratio": 0.30},
    "walk": {"freq_hz": 1.0, "duty": 0.75, "n_stance": 3, "fx_ratio": 0.20},
}

DT = 0.001
N_CYCLES = 4                 # 仿真 4 个完整步态周期


# ---------------------------------------------------------------------------
# 足端轨迹:相位 φ ∈ [0, 1)
# ---------------------------------------------------------------------------
def foot_trajectory(phi: float, duty: float) -> tuple[float, float, bool]:
    """返回 (x_foot, y_foot_ik, in_stance);单位 m。

    IK 坐标系:x 向前,y 向下为正。
    """
    if phi < duty:
        # stance: cycloid-平滑后扫,触地/离地速度=0,中段速度近匀速
        s = phi / duty
        x = STRIDE * (0.5 - (s - math.sin(2 * math.pi * s) / (2 * math.pi)))
        y = NOMINAL_HEIGHT
        return x, y, True
    # swing: x 用 cycloid 前移(touchdown/liftoff 速度=0),y 半正弦抬腿
    s = (phi - duty) / (1.0 - duty)
    x = STRIDE * ((s - math.sin(2 * math.pi * s) / (2 * math.pi)) - 0.5)
    y = NOMINAL_HEIGHT - SWING_LIFT * math.sin(math.pi * s)
    return x, y, False


# ---------------------------------------------------------------------------
# 单步态扭矩仿真
# ---------------------------------------------------------------------------
def simulate(gait: str) -> dict:
    cfg = GAITS[gait]
    period = 1.0 / cfg["freq_hz"]
    t_end = N_CYCLES * period
    t = np.arange(0.0, t_end, DT)
    n = len(t)

    foot_x = np.zeros(n)
    foot_y_ik = np.zeros(n)
    in_stance = np.zeros(n, dtype=bool)
    hip_deg = np.zeros(n)
    knee_deg = np.zeros(n)

    # 1) 轨迹 + IK
    for i, ti in enumerate(t):
        phi = (ti / period) % 1.0
        fx, fy_ik, st = foot_trajectory(phi, cfg["duty"])
        foot_x[i] = fx
        foot_y_ik[i] = fy_ik
        in_stance[i] = st
        # IK 输入用 mm
        h_deg, k_deg = ik_2dof(fx * 1000.0, fy_ik * 1000.0)
        hip_deg[i] = h_deg
        knee_deg[i] = k_deg

    hip_rad = np.radians(hip_deg)
    # 2) Savitzky-Golay 平滑微分(50ms 窗,3 阶)— 避免 IK 数值噪声放大成 α 伪影
    win = 51 if n >= 51 else (n // 2) * 2 + 1
    omega = savgol_filter(hip_rad, win, polyorder=3, deriv=1, delta=DT)
    alpha = savgol_filter(hip_rad, win, polyorder=3, deriv=2, delta=DT)

    # 3) 接触力(站立期)
    f_z = np.zeros(n)
    f_x = np.zeros(n)
    # stance 期内的相位 0..1,用于水平力调制
    stance_progress = np.zeros(n)
    cur_start = None
    for i in range(n):
        if in_stance[i]:
            if cur_start is None:
                cur_start = i
            f_z[i] = M_BODY * G / cfg["n_stance"]
        else:
            if cur_start is not None:
                # 填补已结束的 stance 段
                seg_len = i - cur_start
                for j in range(cur_start, i):
                    stance_progress[j] = (j - cur_start) / max(seg_len - 1, 1)
                cur_start = None
    # 末尾未关闭的 stance 段
    if cur_start is not None:
        seg_len = n - cur_start
        for j in range(cur_start, n):
            stance_progress[j] = (j - cur_start) / max(seg_len - 1, 1)
    # 水平力:0 → 峰 → 0(半正弦),sign 设为推进方向
    f_x = np.where(in_stance,
                   cfg["fx_ratio"] * f_z * np.sin(np.pi * stance_progress),
                   0.0)

    # 4) 髋扭矩 = 接触反作用 + 自身惯性 + 重力
    # 4a) 接触力对髋的力矩(IK 坐标:y 向下)
    #     τ = x_foot · F_y_ik - y_foot_ik · F_x_ik
    #     F_y_ik = -F_z_world(地面给足端向上力 → IK 系里 y 分量为负)
    #     F_x_ik = +F_x_world
    tau_contact = foot_x * (-f_z) - foot_y_ik * f_x

    # 4b) 重力力矩(连杆自身重量对髋的静力矩,世界系 → IK 系符号换:重力 g 在 y_ik 方向为 +)
    #     femur COM 在 (x1, y1_ik) = (L1/2 · sin(θ_world), L1/2 · cos(θ_world))
    #     这里直接用 FK-like 方式估 COM 位置
    theta1 = np.radians(90.0 - hip_deg)              # femur 相对世界 +x 的角
    x_femur_com = (L1 / 2) * np.cos(theta1)
    y_femur_com_ik = (L1 / 2) * np.sin(theta1)       # y_ik 向下为正,sin>0 即在下方
    # tibia 相对世界:θ2_global = θ1 + (180° - knee) - 180° = θ1 - knee_rad(同 fk_2dof.py 约定)
    knee_rad = np.radians(knee_deg)
    theta2_global = theta1 - knee_rad
    x_tibia_com = L1 * np.cos(theta1) + (L2 / 2) * np.cos(theta2_global)
    y_tibia_com_ik = L1 * np.sin(theta1) + (L2 / 2) * np.sin(theta2_global)
    # 重力在 IK 坐标:F_grav = (0, +m·g)
    # τ = x_com · F_y - y_com · F_x = x_com · m·g
    tau_gravity = M_FEMUR * G * x_femur_com + M_TIBIA * G * x_tibia_com

    # 4c) 连杆惯性力矩(粗:绕髋的等效转动惯量)
    #     I_eff ≈ m_femur·(L1/2)^2 + m_tibia·(x_tibia_com² + y_tibia_com_ik²)
    r_tibia_sq = x_tibia_com ** 2 + y_tibia_com_ik ** 2
    i_eff = M_FEMUR * (L1 / 2) ** 2 + M_TIBIA * r_tibia_sq
    tau_inertia = i_eff * alpha

    tau_hip = tau_contact + tau_gravity + tau_inertia

    return {
        "t": t,
        "phi": (t / period) % 1.0,
        "foot_x": foot_x,
        "foot_y_ik": foot_y_ik,
        "in_stance": in_stance,
        "hip_deg": hip_deg,
        "knee_deg": knee_deg,
        "omega": omega,
        "alpha": alpha,
        "f_z": f_z,
        "f_x": f_x,
        "tau_contact": tau_contact,
        "tau_gravity": tau_gravity,
        "tau_inertia": tau_inertia,
        "tau_hip": tau_hip,
        "period": period,
        "freq_hz": cfg["freq_hz"],
    }


# ---------------------------------------------------------------------------
# 输出
# ---------------------------------------------------------------------------
def write_csv(path: Path, sim: dict) -> None:
    fields = ["t_s", "phi", "in_stance", "foot_x_m", "foot_y_ik_m",
              "hip_deg", "knee_deg", "hip_omega_rad_s", "hip_alpha_rad_s2",
              "f_z_N", "f_x_N",
              "tau_contact_Nm", "tau_gravity_Nm", "tau_inertia_Nm", "tau_hip_Nm"]
    n = len(sim["t"])
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for i in range(n):
            w.writerow([
                f"{sim['t'][i]:.4f}",
                f"{sim['phi'][i]:.4f}",
                int(sim["in_stance"][i]),
                f"{sim['foot_x'][i]:.5f}",
                f"{sim['foot_y_ik'][i]:.5f}",
                f"{sim['hip_deg'][i]:.3f}",
                f"{sim['knee_deg'][i]:.3f}",
                f"{sim['omega'][i]:.4f}",
                f"{sim['alpha'][i]:.3f}",
                f"{sim['f_z'][i]:.4f}",
                f"{sim['f_x'][i]:.4f}",
                f"{sim['tau_contact'][i]:.5f}",
                f"{sim['tau_gravity'][i]:.5f}",
                f"{sim['tau_inertia'][i]:.5f}",
                f"{sim['tau_hip'][i]:.5f}",
            ])


def spectrum(sim: dict, top_k: int = 8) -> list[dict]:
    """单边幅度谱(FFT),返回前 top_k 个分量。"""
    tau = sim["tau_hip"]
    n = len(tau)
    # 去直流
    sig = tau - tau.mean()
    fft = np.fft.rfft(sig)
    freqs = np.fft.rfftfreq(n, DT)
    amps = (2.0 / n) * np.abs(fft)
    # 取幅度最大的 top_k(忽略 0 频)
    order = np.argsort(amps)[::-1]
    out = []
    for idx in order:
        if freqs[idx] <= 0:
            continue
        out.append({"freq_hz": float(freqs[idx]), "amp_Nm": float(amps[idx])})
        if len(out) >= top_k:
            break
    return out


def write_spectrum_csv(path: Path, sim: dict) -> None:
    tau = sim["tau_hip"]
    n = len(tau)
    sig = tau - tau.mean()
    fft = np.fft.rfft(sig)
    freqs = np.fft.rfftfreq(n, DT)
    amps = (2.0 / n) * np.abs(fft)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["freq_hz", "amp_Nm"])
        # 只保留 0..30 Hz(对小型四足够用)
        mask = freqs <= 30.0
        for fr, a in zip(freqs[mask], amps[mask]):
            w.writerow([f"{fr:.3f}", f"{a:.6f}"])


def summarize(sim: dict) -> dict:
    tau = sim["tau_hip"]
    return {
        "freq_hz": sim["freq_hz"],
        "samples": int(len(tau)),
        "tau_peak_Nm": float(np.max(np.abs(tau))),
        "tau_rms_Nm": float(np.sqrt(np.mean(tau ** 2))),
        "tau_mean_Nm": float(np.mean(tau)),
        "tau_p95_Nm": float(np.percentile(np.abs(tau), 95)),
        "stance_peak_Nm": float(np.max(np.abs(sim["tau_contact"]))),
        "swing_peak_Nm": float(np.max(np.abs(
            sim["tau_gravity"] + sim["tau_inertia"]))),
        "spectrum_top": spectrum(sim, top_k=8),
    }


def main() -> None:
    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)

    summary = {
        "model_assumptions": {
            "L1_m": L1, "L2_m": L2,
            "m_femur_kg": M_FEMUR, "m_tibia_kg": M_TIBIA,
            "m_body_kg": M_BODY,
            "nominal_height_m": NOMINAL_HEIGHT,
            "stride_m": STRIDE, "swing_lift_m": SWING_LIFT,
            "n_cycles": N_CYCLES, "dt_s": DT,
        },
        "gaits": {},
    }

    for gait in GAITS:
        sim = simulate(gait)
        write_csv(out_dir / f"hip_torque_{gait}.csv", sim)
        write_spectrum_csv(out_dir / f"hip_spectrum_{gait}.csv", sim)
        summary["gaits"][gait] = summarize(sim)
        print(f"[{gait}] peak={summary['gaits'][gait]['tau_peak_Nm']:.3f} N·m"
              f"  rms={summary['gaits'][gait]['tau_rms_Nm']:.3f} N·m"
              f"  p95={summary['gaits'][gait]['tau_p95_Nm']:.3f} N·m")

    with (out_dir / "summary.json").open("w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"\nwrote {out_dir}")


if __name__ == "__main__":
    main()
