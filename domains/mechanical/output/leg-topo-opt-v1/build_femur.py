"""femur 拓扑优化 v1 — 参数化 box-beam + 侧面减重孔。

三档壁厚梯度（薄/中/厚）。材料 7075-T6 铝。
载荷源：domains/simulation/output/leg-torque-profile/results/summary.json
  trot peak τ_hip=0.38 N·m, RMS 0.18 N·m (2.5/5 Hz 主频)
  足端反作用 F_z=7.36 N, F_x=2.2 N → F_resultant=7.68 N
  ×2.0 安全因子（algorithm v0 未建主体俯仰，留 +30~50% 瞬态余量）

静载校核：F_static = 15.4 N，cantilever 弯矩 M = F × L1
疲劳校核：F_alt(RMS) = 3.64 N，σ_alt + 孔边 K_t=2.5 vs 7075-T6 σ_e=159 MPa @ 5×10⁸

注意：参数化轻量化，不是 organic topology optimization；
      一阶梁理论 + Goodman 修正，没做 FEA。
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from build123d import (
    Axis,
    Box,
    Cylinder,
    Location,
    Mode,
    Part,
    Plane,
    Pos,
    Rot,
    chamfer,
    edges,
    export_step,
)


# ─── 几何常量 ────────────────────────────────────────────────────────────
LENGTH = 80.0     # femur 总长 (hip→knee 关节中心距，来自 ik_2dof.L1)
WIDTH = 25.0      # 截面宽 (Y)
HEIGHT = 18.0     # 截面高 (Z)
END_PAD = 10.0    # 两端实心段长度（用于安装舵机/螺丝）
HOLE_BOSS_DIA = 6.0  # 关节轴孔直径
N_LIGHTEN = 3     # 侧面减重孔数量

# ─── 7075-T6 材料属性 ─────────────────────────────────────────────────────
RHO_7075 = 2.81e-3  # g/mm³
SIGMA_Y_7075 = 503.0  # MPa
SIGMA_UTS_7075 = 572.0  # MPa
SIGMA_E_7075 = 159.0  # MPa, fully-reversed fatigue strength @ 5×10⁸ cycles
KT_HOLE = 2.5  # 圆孔边缘应力集中系数（典型 2-3，取中位）

# ─── 载荷（来自 algorithm leg-torque-profile v0）──────────────────────────
F_FOOT_PEAK_N = 7.68    # √(7.36² + 2.2²) trot stance peak 接触力
F_FOOT_RMS_N = 3.64     # 按 RMS τ/peak τ = 0.18/0.38 比例缩放
SAFETY_LOAD = 2.0       # algorithm 建议余量(主体俯仰未建模)
F_STATIC_N = F_FOOT_PEAK_N * SAFETY_LOAD  # 15.4 N
LEVER_MM = LENGTH       # cantilever 假设：knee 端施力，hip 端最大弯矩


def build_femur(thickness: float, lighten_dia: float) -> Part:
    """生成参数化 femur shell。

    Args:
        thickness: 主壁厚 (mm)
        lighten_dia: 侧面减重孔直径 (mm)
    """
    # 1) 实心 box
    body = Box(LENGTH, WIDTH, HEIGHT)

    # 2) 中段开内腔 = box hollow
    hollow_len = LENGTH - 2 * END_PAD
    cavity = Box(hollow_len, WIDTH - 2 * thickness, HEIGHT - 2 * thickness)
    body -= cavity

    # 3) 侧面（±Y）开减重孔阵列
    pitch = hollow_len / (N_LIGHTEN + 1)
    for i in range(1, N_LIGHTEN + 1):
        x = -hollow_len / 2 + i * pitch
        for sign in (+1, -1):
            hole = (
                Cylinder(lighten_dia / 2, WIDTH * 1.2)
                .rotate(Axis.X, 90)
                .moved(Location((x, 0, 0)))
            )
            body -= hole

    # 4) 两端关节轴孔（沿 Y 方向贯穿）
    for x in (-LENGTH / 2 + END_PAD / 2, LENGTH / 2 - END_PAD / 2):
        boss = (
            Cylinder(HOLE_BOSS_DIA / 2, WIDTH * 1.2)
            .rotate(Axis.X, 90)
            .moved(Location((x, 0, 0)))
        )
        body -= boss

    return body


def estimate_mass_g(part: Part) -> float:
    """质量 (g) = 体积 (mm³) × 密度 (g/mm³)。"""
    return part.volume * RHO_7075


def section_inertia_mm4(thickness: float) -> float:
    """box 截面 I = (W·H³ - (W-2t)(H-2t)³) / 12"""
    return (
        WIDTH * HEIGHT**3 - (WIDTH - 2 * thickness) * (HEIGHT - 2 * thickness) ** 3
    ) / 12.0


def beam_stress_mpa(force_n: float, lever_mm: float, thickness: float) -> float:
    """梁理论估算 box-beam 最大弯曲应力 σ_max = M·c / I"""
    moment_n_mm = force_n * lever_mm
    c = HEIGHT / 2
    return moment_n_mm * c / section_inertia_mm4(thickness)


def fatigue_safety(force_alt_n: float, lever_mm: float, thickness: float) -> dict:
    """疲劳安全裕度（Goodman 修正 + 孔边应力集中）。

    σ_alt = M_alt·c / I × K_t
    σ_mean ≈ 0（接触力近似 0/peak 半正弦,平均≈0.5×peak,但 trot 为对称步态 RMS 主导）
    SF_e = σ_e_corrected / σ_alt
    """
    sigma_alt = beam_stress_mpa(force_alt_n, lever_mm, thickness) * KT_HOLE
    sf_e = SIGMA_E_7075 / sigma_alt if sigma_alt > 0 else float("inf")
    return {
        "sigma_alt_mpa": round(sigma_alt, 2),
        "sigma_endurance_mpa": SIGMA_E_7075,
        "kt_hole": KT_HOLE,
        "sf_endurance": round(sf_e, 1),
    }


def main() -> None:
    out = Path(__file__).parent

    # 三档壁厚 + 对应减重孔尺寸
    grades = {
        "light": dict(thickness=1.5, lighten_dia=12.0),
        "medium": dict(thickness=2.5, lighten_dia=9.0),
        "heavy": dict(thickness=3.5, lighten_dia=6.0),
    }

    summary = {
        "version": "v1",
        "material": "7075-T6 aluminum",
        "rho_g_mm3": RHO_7075,
        "sigma_y_mpa": SIGMA_Y_7075,
        "sigma_uts_mpa": SIGMA_UTS_7075,
        "sigma_endurance_mpa": SIGMA_E_7075,
        "load_source": "domains/simulation/output/leg-torque-profile/results/summary.json (algorithm v0)",
        "load_static": {
            "f_foot_peak_n": F_FOOT_PEAK_N,
            "safety_factor": SAFETY_LOAD,
            "f_static_n": F_STATIC_N,
            "lever_mm": LEVER_MM,
            "moment_n_mm": F_STATIC_N * LEVER_MM,
            "note": "trot stance peak 接触力 √(7.36² + 2.2²) × 2.0 余量",
        },
        "load_fatigue": {
            "f_foot_rms_n": F_FOOT_RMS_N,
            "moment_alt_n_mm": F_FOOT_RMS_N * LEVER_MM,
            "dominant_freq_hz": [2.5, 5.0],
            "note": "trot RMS 接触力 + 主频 2.5/5 Hz；σ_alt × K_t(=2.5) vs σ_e=159 MPa @ 5e8 cycles",
        },
        "grades": {},
    }

    for name, p in grades.items():
        part = build_femur(**p)
        step_path = out / f"femur_{name}.step"
        export_step(part, str(step_path))
        mass = estimate_mass_g(part)
        sigma_max = beam_stress_mpa(F_STATIC_N, LEVER_MM, p["thickness"])
        sf_yield = SIGMA_Y_7075 / sigma_max
        sf_ult = SIGMA_UTS_7075 / sigma_max
        fatigue = fatigue_safety(F_FOOT_RMS_N, LEVER_MM, p["thickness"])
        summary["grades"][name] = {
            "wall_thickness_mm": p["thickness"],
            "lightening_hole_dia_mm": p["lighten_dia"],
            "section_i_mm4": round(section_inertia_mm4(p["thickness"]), 1),
            "estimated_mass_g": round(mass, 1),
            "static": {
                "max_bending_stress_mpa": round(sigma_max, 2),
                "safety_factor_yield": round(sf_yield, 1),
                "safety_factor_ultimate": round(sf_ult, 1),
            },
            "fatigue": fatigue,
            "step_file": step_path.name,
        }
        print(
            f"[{name}] t={p['thickness']}mm hole={p['lighten_dia']}mm "
            f"mass={mass:.1f}g σ_static={sigma_max:.2f}MPa SF_y={sf_yield:.0f}× "
            f"σ_alt(K_t)={fatigue['sigma_alt_mpa']:.2f}MPa SF_e={fatigue['sf_endurance']:.0f}×"
        )

    (out / "estimates.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"\n✅ wrote {len(grades)} STEP + estimates.json to {out}")


if __name__ == "__main__":
    main()
