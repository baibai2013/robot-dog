"""左前腿受力分析 — 静力学 + 落地冲击工况估算
基于 specs/leg-geometry.yaml v2.1 几何与材料参数
输出:
  - leg_load_analysis.json     机器可读结果
  - 控制台 markdown 表格用于报告引用
"""
from __future__ import annotations
import json
import math
from pathlib import Path

# ── 1. 工况输入 ────────────────────────────────────────────────────────
ROBOT_MASS_KG = 12.0          # 整机质量目标(对标 Unitree A1 12 kg, Mini Cheetah 9 kg)
G = 9.81
DYNAMIC_FACTOR = 3.0          # 落地冲击系数(单足落地瞬间峰值/静态比),典型四足 2.5~3.5
N_SUPPORT_LEGS = 1            # 最坏工况:单腿支撑(三足腾空瞬间)
LATERAL_FORCE_RATIO = 0.30    # 横向反力 / 法向反力(快速侧向迈步上限)

# 典型站姿(矢状面)— 用于扭矩估算
# hip_pitch = 0°(femur 沿 +Y 竖直),knee = 45°(tibia 相对 femur 后折 45°)
HIP_PITCH_DEG = 0.0
KNEE_DEG = 45.0
HIP_ABDUCTION_DEG = 20.0      # 取 clamp 极限(最坏侧倾)

# ── 2. 几何参数(来自 specs/leg-geometry.yaml v2.1)── ─────────────────
L_FEMUR_MM = 80.0             # links.femur.length_mm
L_TIBIA_MM = 70.0             # links.tibia.length_mm
HIP_TO_PIVOT_MM = 0.0         # hip_pitch / hip_abduction 共原点

# femur 截面(矩形空心),wall_3mm baseline
FEMUR_SECT_OUTER_B = 25.0     # 矩形宽 mm
FEMUR_SECT_OUTER_H = 18.0     # 矩形高 mm(弯曲方向)
FEMUR_WALL_MM = 3.0
# tibia 截面
TIBIA_SECT_OUTER_B = 20.0
TIBIA_SECT_OUTER_H = 15.0
TIBIA_WALL_MM = 3.0

# 关节螺栓接口(joint_module_v4)
ROTOR_M3_BCD_MM = 28.0        # rotor 法兰 4× M3 通孔 BCD
ROTOR_M3_COUNT = 4
STATOR_M3_BCD_MM = 45.0       # stator 4× M3 径向攻丝 BCD
STATOR_M3_COUNT = 4
M3_12_9_PROOF_LOAD_N = 4400.0 # M3 12.9 级最小破坏拉力(粗略 σ_proof × As ≈ 970 × 5.03)
M3_12_9_SHEAR_STRENGTH_N = 3500.0  # M3 12.9 级单剪强度估值

# 轴承位(rotor 轴尾 ⌀6 H7 × 2.5 mm 磁铁座 → 实际承载孔 Φ6 × 深 6 mm)
PIVOT_BORE_D_MM = 6.0
PIVOT_BORE_DEPTH_MM = 6.0

# ── 3. 材料(7075-T6 CNC,DEC-04)── ──────────────────────────────────
# 注:tibia/femur/abductor/bracket 全部 7075-T6
SY_7075 = 503.0   # 屈服强度 MPa
SU_7075 = 572.0   # 抗拉强度 MPa
E_7075 = 71700.0  # 弹性模量 MPa
SY_BEARING_7075 = 350.0  # 7075 销孔挤压许用(经验 ≈ 0.7 σ_y)


# ── 4. 计算函数 ────────────────────────────────────────────────────────
def rect_hollow_inertia(b: float, h: float, wall: float) -> dict:
    """矩形空心截面绕 y(中性轴沿宽 b 方向)弯曲。h 是受弯方向高度。"""
    bi = b - 2 * wall
    hi = h - 2 * wall
    I = (b * h**3 - bi * hi**3) / 12.0  # mm^4
    A = b * h - bi * hi                  # mm^2
    c = h / 2.0
    Z = I / c                            # 截面模量 mm^3
    return {"I_mm4": I, "A_mm2": A, "c_mm": c, "Z_mm3": Z, "bi_mm": bi, "hi_mm": hi}


def pose_foot_xy_mm(hip_pitch_deg: float, knee_deg: float) -> tuple[float, float]:
    """站姿矢状面足端坐标(腿坐标系,+X 前 +Y 下)。
    hip_pitch=0° → femur 沿 +Y;knee=0° → tibia 与 femur 共线。
    angle_sign_convention(spec): hip_pitch+ → femur 末端向 -X;knee+ → tibia 向 -X 折叠。
    """
    hp = math.radians(hip_pitch_deg)
    kn = math.radians(knee_deg)
    # femur 末端
    fx = -L_FEMUR_MM * math.sin(hp)
    fy = L_FEMUR_MM * math.cos(hp)
    # tibia 末端(相对 femur,knee+ 时 tibia 在矢状面再多转 -kn)
    theta_tib = hp + kn
    tx = fx - L_TIBIA_MM * math.sin(theta_tib)
    ty = fy + L_TIBIA_MM * math.cos(theta_tib)
    return tx, ty


def main() -> dict:
    # ---- 4.1 足端反作用力 ----
    F_static_total_N = ROBOT_MASS_KG * G                      # 整机重力
    F_foot_static_N = F_static_total_N / N_SUPPORT_LEGS       # 单腿承担
    F_foot_dynamic_N = F_foot_static_N * DYNAMIC_FACTOR       # 落地冲击峰值法向力
    F_foot_lateral_N = F_foot_dynamic_N * LATERAL_FORCE_RATIO

    # ---- 4.2 站姿足端坐标 ----
    fx, fy = pose_foot_xy_mm(HIP_PITCH_DEG, KNEE_DEG)         # 矢状面足端
    # 在矢状面:法向反力沿 -Y(向上推),x 杠杆 = |fx|
    knee_x_arm_mm = L_TIBIA_MM * math.sin(math.radians(HIP_PITCH_DEG + KNEE_DEG))

    # ---- 4.3 关节扭矩(雅可比转置 / 杠杆法) ----
    # hip_pitch τ:足端到 hip 杠杆,绕 +Z 力矩 = Fy*fx - Fx*fy
    tau_hip_pitch_Nm = (F_foot_dynamic_N * abs(fx) / 1000.0)          # 法向力贡献
    tau_knee_Nm = (F_foot_dynamic_N * abs(knee_x_arm_mm) / 1000.0)    # tibia 末端到 knee 杠杆
    # hip_abduction(冠状面):横向力 + 站姿 abd 偏角下足端横向偏移
    foot_y_at_stand = fy
    foot_z_offset_mm = foot_y_at_stand * math.sin(math.radians(HIP_ABDUCTION_DEG))
    tau_hip_abd_Nm = F_foot_lateral_N * (foot_y_at_stand / 1000.0)

    # ---- 4.4 femur 弯曲应力 ----
    # 最大弯矩出现在 hip 端:M_max ≈ F_foot × |fx|
    femur_sect = rect_hollow_inertia(FEMUR_SECT_OUTER_B, FEMUR_SECT_OUTER_H, FEMUR_WALL_MM)
    M_femur_root_Nmm = F_foot_dynamic_N * abs(fx)            # 最坏根部
    sigma_femur_MPa = M_femur_root_Nmm * femur_sect["c_mm"] / femur_sect["I_mm4"]
    SF_femur = SY_7075 / sigma_femur_MPa

    # ---- 4.5 tibia 弯曲应力 ----
    tibia_sect = rect_hollow_inertia(TIBIA_SECT_OUTER_B, TIBIA_SECT_OUTER_H, TIBIA_WALL_MM)
    M_tibia_root_Nmm = F_foot_dynamic_N * abs(knee_x_arm_mm)
    sigma_tibia_MPa = M_tibia_root_Nmm * tibia_sect["c_mm"] / tibia_sect["I_mm4"]
    SF_tibia = SY_7075 / sigma_tibia_MPa

    # ---- 4.6 rotor 法兰 4× M3 螺栓承载(传递 knee 反扭矩到 tibia)----
    # 扭矩在 BCD 上分摊为切向力,每颗 M3 单剪
    F_per_screw_N = (tau_knee_Nm * 1000.0) / ((ROTOR_M3_BCD_MM / 2.0) * ROTOR_M3_COUNT)
    SF_screw_knee = M3_12_9_SHEAR_STRENGTH_N / F_per_screw_N

    # ---- 4.7 hip_pitch 反扭矩在 stator BCD45 螺栓 ----
    F_per_screw_hip_N = (tau_hip_pitch_Nm * 1000.0) / ((STATOR_M3_BCD_MM / 2.0) * STATOR_M3_COUNT)
    SF_screw_hip = M3_12_9_SHEAR_STRENGTH_N / F_per_screw_hip_N

    # ---- 4.8 关节轴承孔挤压(足端力 → tibia 上端 ⌀6 销孔)----
    A_bearing = PIVOT_BORE_D_MM * PIVOT_BORE_DEPTH_MM        # 投影承压面
    sigma_bearing_MPa = F_foot_dynamic_N / A_bearing
    SF_bearing = SY_BEARING_7075 / sigma_bearing_MPa

    # ---- 4.9 femur 长柱稳定性(欧拉临界载荷,粗估)----
    # 两端铰支 K=1,只看法向轴向分量 = F_foot*cos(hp+0) ≈ F_foot
    # P_cr = π² E I_min / (KL)²
    I_min = min(femur_sect["I_mm4"],
                rect_hollow_inertia(FEMUR_SECT_OUTER_H, FEMUR_SECT_OUTER_B, FEMUR_WALL_MM)["I_mm4"])
    P_cr_femur_N = (math.pi**2) * E_7075 * I_min / (1.0 * L_FEMUR_MM)**2
    SF_buckling_femur = P_cr_femur_N / F_foot_dynamic_N

    # ---- 4.10 关节模块 v4 容量需求(给 hardware/cost) ----
    peak_joint_torque_demand_Nm = max(tau_hip_pitch_Nm, tau_knee_Nm)
    continuous_joint_torque_demand_Nm = peak_joint_torque_demand_Nm / DYNAMIC_FACTOR  # 静态等效

    out = {
        "load_case": {
            "robot_mass_kg": ROBOT_MASS_KG,
            "g": G,
            "dynamic_factor": DYNAMIC_FACTOR,
            "n_support_legs": N_SUPPORT_LEGS,
            "lateral_force_ratio": LATERAL_FORCE_RATIO,
            "pose_hip_pitch_deg": HIP_PITCH_DEG,
            "pose_knee_deg": KNEE_DEG,
            "pose_hip_abduction_deg": HIP_ABDUCTION_DEG,
        },
        "foot_force_N": {
            "static_normal": round(F_foot_static_N, 1),
            "dynamic_peak_normal": round(F_foot_dynamic_N, 1),
            "dynamic_lateral": round(F_foot_lateral_N, 1),
        },
        "foot_position_mm": {"x": round(fx, 1), "y": round(fy, 1),
                             "z_offset_at_abd": round(foot_z_offset_mm, 1)},
        "joint_torque_Nm": {
            "hip_abduction_peak": round(tau_hip_abd_Nm, 2),
            "hip_pitch_peak": round(tau_hip_pitch_Nm, 2),
            "knee_peak": round(tau_knee_Nm, 2),
            "peak_demand_per_module": round(peak_joint_torque_demand_Nm, 2),
            "continuous_demand_per_module": round(continuous_joint_torque_demand_Nm, 2),
        },
        "femur_wall_3mm": {
            "section_I_mm4": round(femur_sect["I_mm4"], 1),
            "section_Z_mm3": round(femur_sect["Z_mm3"], 1),
            "M_root_Nmm": round(M_femur_root_Nmm, 1),
            "sigma_max_MPa": round(sigma_femur_MPa, 2),
            "SF_yield": round(SF_femur, 1),
            "P_cr_buckling_N": round(P_cr_femur_N, 0),
            "SF_buckling": round(SF_buckling_femur, 1),
        },
        "tibia_wall_3mm": {
            "section_I_mm4": round(tibia_sect["I_mm4"], 1),
            "section_Z_mm3": round(tibia_sect["Z_mm3"], 1),
            "M_root_Nmm": round(M_tibia_root_Nmm, 1),
            "sigma_max_MPa": round(sigma_tibia_MPa, 2),
            "SF_yield": round(SF_tibia, 1),
        },
        "joint_screws_M3_12.9": {
            "rotor_BCD28_count4_F_per_screw_N": round(F_per_screw_N, 1),
            "rotor_BCD28_SF_shear": round(SF_screw_knee, 1),
            "stator_BCD45_count4_F_per_screw_N": round(F_per_screw_hip_N, 1),
            "stator_BCD45_SF_shear": round(SF_screw_hip, 1),
        },
        "pivot_bore_phi6_x6mm": {
            "bearing_pressure_MPa": round(sigma_bearing_MPa, 1),
            "SF_bearing": round(SF_bearing, 1),
        },
    }
    return out


if __name__ == "__main__":
    out = main()
    here = Path(__file__).parent
    with open(here / "leg_load_analysis.json", "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(json.dumps(out, indent=2, ensure_ascii=False))
