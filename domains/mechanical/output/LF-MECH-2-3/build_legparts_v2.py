"""LF-MECH-2 + LF-MECH-3 — femur + tibia 7075-T6 三梯度 + AS5047P 磁铁压入孔。

加做 hip_abductor 臂(spec 里点名的件,与 hip_bracket_v2 同批 7075 打样)。

材料:7075-T6 CNC(DEC-04)。
载荷源:domains/simulation/output/leg-torque-profile/results/summary.json
  trot peak τ_hip=0.38 N·m, RMS 0.18 N·m (2.5/5 Hz 主频)
  足端反作用 F_z=7.36 N, F_x=2.2 N → F_resultant=7.68 N × 2.0 SF = 15.4 N
疲劳:Goodman 修正 + 孔边 K_t=2.5 vs 7075-T6 σ_e=159 MPa @ 5×10⁸ cycles。

三梯度壁厚:2 / 3 / 4 mm(对应 spec 里 mass_g_by_wall),配减重孔阵列。

磁铁压入孔:⌀6 H7,深 2.5 mm,同轴度 ≤0.25 mm。
  - femur 根部(hip 端):AS5047P_hip_pitch 反馈
  - tibia 根部(knee 端):AS5047P_knee 反馈
  - abductor 臂根部(abduction 端):AS5047P_hip_abduction 反馈

输出(6 个 STEP femur×3 + tibia×3 + 1 个 abductor):
  parts/femur_left_v2_w{2,3,4}.step
  parts/tibia_left_v2_w{2,3,4}.step
  parts/femur_left_v2.step   ← 默认指向 w3
  parts/tibia_left_v2.step   ← 默认指向 w3
  parts/hip_abductor_left_v2.step
  parts/{femur,tibia,hip_abductor}_left_v2.json
  output/LF-MECH-2-3/estimates.json(质量 / 静载 SF / 疲劳 SF)
"""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

from build123d import (
    Axis,
    BuildPart,
    Box,
    Cylinder,
    Location,
    Mode,
    Part,
    add,
    export_step,
)


# ─── 材料 7075-T6 ─────────────────────────────────────────────────
RHO_7075 = 2.81e-3
SIGMA_Y_7075 = 503.0
SIGMA_UTS_7075 = 572.0
SIGMA_E_7075 = 159.0
KT_HOLE = 2.5

# ─── femur ────────────────────────────────────────────────────────
FEMUR_LEN = 80.0
FEMUR_W = 25.0
FEMUR_H = 18.0
FEMUR_END_PAD = 10.0
FEMUR_HUB_HOLE_DIA = 6.0   # 关节轴孔(贯穿 Y)
N_LIGHTEN_FEMUR = 3

# ─── tibia ────────────────────────────────────────────────────────
TIBIA_LEN = 70.0
TIBIA_W = 20.0
TIBIA_H = 15.0
TIBIA_END_PAD = 8.0
TIBIA_HUB_HOLE_DIA = 6.0
N_LIGHTEN_TIBIA = 2

# ─── abductor 臂(LF-MECH-1 spec 里 hip_abductor_left_v2) ────────
ABD_LEN = 25.0       # 沿 Z 方向(abductor 从 hip pivot 沿 +Z 出)
ABD_W = 22.0         # 沿 X(前后)
ABD_H = 20.0         # 沿 Y(竖直)
ABD_HUB_HOLE_DIA = 6.0
ABD_PIVOT_BOSS_DIA = 22.0   # abduction 端轴端凸台 ⌀22(对接 hip_bracket 圆筒 ID)
ABD_PITCH_BOSS_DIA = 22.0   # pitch 端凸台

# ─── AS5047P 磁铁压入孔 ──────────────────────────────────────────
MAGNET_HOLE_DIA = 6.0  # H7 公差由加工保证
MAGNET_HOLE_DEPTH = 2.5

# ─── 载荷 ───────────────────────────────────────────────────────
F_FOOT_PEAK = 7.68
F_FOOT_RMS = 3.64
SAFETY_LOAD = 2.0
F_STATIC = F_FOOT_PEAK * SAFETY_LOAD


# =============================================================================
# femur:box-beam + 侧面减重孔 + hip 端磁铁孔
# =============================================================================
def build_femur(thickness: float, lighten_dia: float) -> Part:
    body = Box(FEMUR_LEN, FEMUR_W, FEMUR_H)

    # 中段开内腔
    hollow_len = FEMUR_LEN - 2 * FEMUR_END_PAD
    cavity = Box(hollow_len, FEMUR_W - 2 * thickness, FEMUR_H - 2 * thickness)
    body = body - cavity

    # 侧面 ±Y 减重孔阵列
    pitch = hollow_len / (N_LIGHTEN_FEMUR + 1)
    for i in range(1, N_LIGHTEN_FEMUR + 1):
        x = -hollow_len / 2 + i * pitch
        h = Cylinder(lighten_dia / 2, FEMUR_W * 1.2).rotate(Axis.X, 90)
        h = h.locate(Location((x, 0, 0)))
        body = body - h

    # 两端关节轴孔(沿 Y 贯穿)
    for x in (-FEMUR_LEN / 2 + FEMUR_END_PAD / 2, FEMUR_LEN / 2 - FEMUR_END_PAD / 2):
        boss = Cylinder(FEMUR_HUB_HOLE_DIA / 2, FEMUR_W * 1.2).rotate(Axis.X, 90)
        boss = boss.locate(Location((x, 0, 0)))
        body = body - boss

    # AS5047P 磁铁压入孔:在 hip 端(femur 根部,即 -X 端)轴孔旁,
    # 沿 +Z 方向(端面)钻深 2.5 mm,对正 hip_pitch 旋转轴(=femur 根部铰孔轴心)
    # 这里简化:在 femur -X 端面上,Z 方向钻 ⌀6 × 2.5 深
    # 实际 AS5047P 的磁铁安装在转轴端面,所以孔在 femur 端面板上,沿 -X 钻入
    # 我们把它做在 -X 端面正中,沿 -X 方向钻 2.5 mm
    magnet_seat_x = -FEMUR_LEN / 2
    magnet_hole = Cylinder(MAGNET_HOLE_DIA / 2, MAGNET_HOLE_DEPTH * 2).rotate(Axis.Y, 90)
    magnet_hole = magnet_hole.locate(
        Location((magnet_seat_x - MAGNET_HOLE_DEPTH, 0, 0))
    )
    # 注:此孔实际刻在 femur 与 hip_abductor 的 pitch 端铰接处的轴端面上
    # 同轴度依加工保证(≤0.25 mm vs 关节铰孔轴心)
    body = body - magnet_hole

    return body


# =============================================================================
# tibia:更轻量的 box-beam,knee 端磁铁孔,foot pad 端不开孔
# =============================================================================
def build_tibia(thickness: float, lighten_dia: float) -> Part:
    body = Box(TIBIA_LEN, TIBIA_W, TIBIA_H)

    hollow_len = TIBIA_LEN - 2 * TIBIA_END_PAD
    cavity = Box(hollow_len, TIBIA_W - 2 * thickness, TIBIA_H - 2 * thickness)
    body = body - cavity

    pitch = hollow_len / (N_LIGHTEN_TIBIA + 1)
    for i in range(1, N_LIGHTEN_TIBIA + 1):
        x = -hollow_len / 2 + i * pitch
        h = Cylinder(lighten_dia / 2, TIBIA_W * 1.2).rotate(Axis.X, 90)
        h = h.locate(Location((x, 0, 0)))
        body = body - h

    # knee 端轴孔(-X 端,沿 Y 贯穿)
    knee_x = -TIBIA_LEN / 2 + TIBIA_END_PAD / 2
    knee_hub = Cylinder(TIBIA_HUB_HOLE_DIA / 2, TIBIA_W * 1.2).rotate(Axis.X, 90)
    knee_hub = knee_hub.locate(Location((knee_x, 0, 0)))
    body = body - knee_hub

    # foot pad 端(+X)不开关节孔,留实心面与橡胶垫胶合

    # AS5047P 磁铁孔:knee 端,在 tibia -X 端面上沿 -X 钻 ⌀6 × 2.5 深
    magnet_seat_x = -TIBIA_LEN / 2
    magnet_hole = Cylinder(MAGNET_HOLE_DIA / 2, MAGNET_HOLE_DEPTH * 2).rotate(Axis.Y, 90)
    magnet_hole = magnet_hole.locate(
        Location((magnet_seat_x - MAGNET_HOLE_DEPTH, 0, 0))
    )
    body = body - magnet_hole

    return body


# =============================================================================
# hip_abductor 臂:abduction 端 ⌀22 凸台 → 沿 +Z 出 25mm → pitch 端 ⌀22 凸台
#   abduction 端磁铁孔(对 AS5047P_abduction)在 abduction 凸台 -X 端面
# =============================================================================
def build_hip_abductor() -> Part:
    # 主体 box(从 abduction 端到 pitch 端,沿 Z 方向)
    main_body = Box(ABD_W, ABD_H, ABD_LEN)
    # 中心位移到 abduction → pitch 中点(沿 Z 方向),即 z = ABD_LEN/2
    main_body = main_body.locate(Location((0, 0, ABD_LEN / 2)))

    # abduction 端凸台(z=0 端),⌀22 凸出 5 mm 给 hip_bracket 圆筒 ID 配合
    abd_boss_h = 6.0
    abd_boss = Cylinder(ABD_PIVOT_BOSS_DIA / 2, abd_boss_h).rotate(Axis.X, 90)
    abd_boss = abd_boss.locate(Location((0, 0, -abd_boss_h / 2)))

    # pitch 端凸台(z=ABD_LEN+5),⌀22 凸出 5 mm 给 hip_pitch BLDC 配合
    pitch_boss_h = 6.0
    pitch_boss = Cylinder(ABD_PITCH_BOSS_DIA / 2, pitch_boss_h).rotate(Axis.X, 90)
    pitch_boss = pitch_boss.locate(Location((0, 0, ABD_LEN + pitch_boss_h / 2)))

    # 中心穿线孔(从 abduction 端走线到 pitch 端,Power+Signal FFC)
    cable_hole = Box(ABD_W * 0.3, ABD_H * 0.3, ABD_LEN * 1.2)
    cable_hole = cable_hole.locate(Location((0, 0, ABD_LEN / 2)))

    # AS5047P 磁铁孔:abduction 端 -Z 端面上,沿 -Z 钻 ⌀6 × 2.5 深
    magnet_hole_abd = Cylinder(MAGNET_HOLE_DIA / 2, MAGNET_HOLE_DEPTH * 2)
    magnet_hole_abd = magnet_hole_abd.locate(Location((0, 0, -abd_boss_h - MAGNET_HOLE_DEPTH)))

    with BuildPart() as bp:
        add(main_body)
        add(abd_boss)
        add(pitch_boss)
        add(cable_hole, mode=Mode.SUBTRACT)
        add(magnet_hole_abd, mode=Mode.SUBTRACT)

    return bp.part


# =============================================================================
# 力学估算
# =============================================================================
def section_inertia_box(width: float, height: float, thickness: float) -> float:
    return (
        width * height**3 - (width - 2 * thickness) * (height - 2 * thickness) ** 3
    ) / 12.0


def beam_stress(force_n: float, lever_mm: float, width: float, height: float, t: float) -> float:
    moment = force_n * lever_mm
    c = height / 2
    return moment * c / section_inertia_box(width, height, t)


def static_safety(thickness: float, w: float, h: float, lever: float) -> dict:
    sigma = beam_stress(F_STATIC, lever, w, h, thickness)
    return {
        "max_bending_stress_mpa": round(sigma, 2),
        "sf_yield": round(SIGMA_Y_7075 / sigma, 1),
        "sf_ultimate": round(SIGMA_UTS_7075 / sigma, 1),
    }


def fatigue_safety(thickness: float, w: float, h: float, lever: float) -> dict:
    sigma_alt = beam_stress(F_FOOT_RMS, lever, w, h, thickness) * KT_HOLE
    return {
        "sigma_alt_mpa": round(sigma_alt, 2),
        "sigma_endurance_mpa": SIGMA_E_7075,
        "kt_hole": KT_HOLE,
        "sf_endurance": round(SIGMA_E_7075 / sigma_alt, 1) if sigma_alt > 0 else None,
    }


# =============================================================================
# main
# =============================================================================
def build_part_metadata(
    part_id: str, name: str, mass_g: float, vol: float, length: float, **extra
) -> dict:
    base = {
        "id": part_id,
        "name": name,
        "owner": "mechanical",
        "version": "v2.0",
        "spec_anchor": "domains/mechanical/specs/leg-geometry.yaml v2.0",
        "mass_g": round(mass_g, 1),
        "volume_mm3": round(vol, 1),
        "material": "7075-T6 CNC",
        "length_mm": length,
        "magnet_seat": {
            "dia_mm": MAGNET_HOLE_DIA,
            "depth_mm": MAGNET_HOLE_DEPTH,
            "fit": "H7",
            "concentricity_max_mm": 0.25,
            "purpose": "AS5047P 磁铁压入孔",
        },
    }
    base.update(extra)
    return base


def main():
    out_dir = Path(__file__).parent
    parts_dir = Path("/Users/liyijiang/work/robot-dog/domains/mechanical/parts")

    grades = {
        "wall_2mm": dict(thickness=2.0, lighten_dia_femur=12.0, lighten_dia_tibia=10.0),
        "wall_3mm": dict(thickness=3.0, lighten_dia_femur=10.0, lighten_dia_tibia=8.0),
        "wall_4mm": dict(thickness=4.0, lighten_dia_femur=8.0, lighten_dia_tibia=6.0),
    }

    summary = {
        "version": "v2.0",
        "task": "LF-MECH-2 + LF-MECH-3",
        "spec_anchor": "domains/mechanical/specs/leg-geometry.yaml v2.0",
        "material": "7075-T6 CNC",
        "rho_g_mm3": RHO_7075,
        "sigma_y_mpa": SIGMA_Y_7075,
        "sigma_uts_mpa": SIGMA_UTS_7075,
        "sigma_endurance_mpa": SIGMA_E_7075,
        "load_static": {
            "f_foot_peak_n": F_FOOT_PEAK,
            "safety_factor_load": SAFETY_LOAD,
            "f_static_n": F_STATIC,
        },
        "load_fatigue": {
            "f_foot_rms_n": F_FOOT_RMS,
            "kt_hole": KT_HOLE,
        },
        "magnet_seat_global": {
            "dia_mm": MAGNET_HOLE_DIA,
            "depth_mm": MAGNET_HOLE_DEPTH,
            "fit": "H7",
            "concentricity_max_mm": 0.25,
            "encoder": "AS5047P (DEC-02)",
            "locations": [
                "femur 根部(-X 端面),hip_pitch 反馈",
                "tibia 根部(-X 端面),knee 反馈",
                "hip_abductor 臂 abduction 端(-Z 端面),hip_abduction 反馈",
            ],
        },
        "femur": {"length_mm": FEMUR_LEN, "section_mm": [FEMUR_W, FEMUR_H], "grades": {}},
        "tibia": {"length_mm": TIBIA_LEN, "section_mm": [TIBIA_W, TIBIA_H], "grades": {}},
    }

    # ── femur 三梯度 ─────────────────────────────────────────────
    print("[*] building femur 7075-T6 (3 grades) ...")
    for name, p in grades.items():
        part = build_femur(p["thickness"], p["lighten_dia_femur"])
        vol = part.volume
        mass = vol * RHO_7075
        sigma = static_safety(p["thickness"], FEMUR_W, FEMUR_H, FEMUR_LEN)
        fat = fatigue_safety(p["thickness"], FEMUR_W, FEMUR_H, FEMUR_LEN)

        step_path = parts_dir / f"femur_left_v2_w{int(p['thickness'])}.step"
        export_step(part, str(step_path))
        print(
            f"  [{name}] t={p['thickness']}mm hole={p['lighten_dia_femur']}mm "
            f"mass={mass:.1f}g σ_static={sigma['max_bending_stress_mpa']}MPa "
            f"SF_y={sigma['sf_yield']}× SF_e={fat['sf_endurance']}×"
        )
        summary["femur"]["grades"][name] = {
            "wall_thickness_mm": p["thickness"],
            "lighten_dia_mm": p["lighten_dia_femur"],
            "estimated_mass_g": round(mass, 1),
            "volume_mm3": round(vol, 1),
            "static": sigma,
            "fatigue": fat,
            "step_file": step_path.name,
        }
        if name == "wall_3mm":
            shutil.copy(step_path, parts_dir / "femur_left_v2.step")

    femur_meta = build_part_metadata(
        "femur_left_v2",
        "Femur Shell v2 (Left Leg Thigh, 7075-T6)",
        summary["femur"]["grades"]["wall_3mm"]["estimated_mass_g"],
        summary["femur"]["grades"]["wall_3mm"]["volume_mm3"],
        FEMUR_LEN,
        explode_offset=[0, 30, 0],
        color="#a78bfa",
        transform={"translation": [0, 0, 0], "rotation": [0, 0, 0, 1]},
        mount_points=[
            {"id": "hip_mount", "mounted_to": "hip_pitch BLDC 输出轴", "fastener": "M3×6 + nylock"},
            {"id": "knee_mount", "mounted_to": "knee BLDC 定子", "fastener": "M3×8"},
        ],
        wall_grades=list(grades.keys()),
        default_wall="wall_3mm",
    )
    (parts_dir / "femur_left_v2.json").write_text(
        json.dumps(femur_meta, indent=2, ensure_ascii=False)
    )

    # ── tibia 三梯度 ─────────────────────────────────────────────
    print("[*] building tibia 7075-T6 (3 grades) ...")
    for name, p in grades.items():
        part = build_tibia(p["thickness"], p["lighten_dia_tibia"])
        vol = part.volume
        mass = vol * RHO_7075
        sigma = static_safety(p["thickness"], TIBIA_W, TIBIA_H, TIBIA_LEN)
        fat = fatigue_safety(p["thickness"], TIBIA_W, TIBIA_H, TIBIA_LEN)

        step_path = parts_dir / f"tibia_left_v2_w{int(p['thickness'])}.step"
        export_step(part, str(step_path))
        print(
            f"  [{name}] t={p['thickness']}mm hole={p['lighten_dia_tibia']}mm "
            f"mass={mass:.1f}g σ_static={sigma['max_bending_stress_mpa']}MPa "
            f"SF_y={sigma['sf_yield']}× SF_e={fat['sf_endurance']}×"
        )
        summary["tibia"]["grades"][name] = {
            "wall_thickness_mm": p["thickness"],
            "lighten_dia_mm": p["lighten_dia_tibia"],
            "estimated_mass_g": round(mass, 1),
            "volume_mm3": round(vol, 1),
            "static": sigma,
            "fatigue": fat,
            "step_file": step_path.name,
        }
        if name == "wall_3mm":
            shutil.copy(step_path, parts_dir / "tibia_left_v2.step")

    tibia_meta = build_part_metadata(
        "tibia_left_v2",
        "Tibia Shell v2 (Left Leg Shin, 7075-T6)",
        summary["tibia"]["grades"]["wall_3mm"]["estimated_mass_g"],
        summary["tibia"]["grades"]["wall_3mm"]["volume_mm3"],
        TIBIA_LEN,
        explode_offset=[0, -30, 0],
        color="#f472b6",
        transform={"translation": [0, -50, 0], "rotation": [0, 0, 0, 1]},
        mount_points=[
            {"id": "knee_top", "mounted_to": "knee BLDC 输出轴", "fastener": "M3×6 + spring washer"},
            {"id": "foot_pad", "fastener": "rubber pad cementing"},
        ],
        wall_grades=list(grades.keys()),
        default_wall="wall_3mm",
    )
    (parts_dir / "tibia_left_v2.json").write_text(
        json.dumps(tibia_meta, indent=2, ensure_ascii=False)
    )

    # ── hip_abductor 臂(单件,LF-MECH-1 spec 里点名) ─────────────
    print("[*] building hip_abductor 7075-T6 ...")
    abd_part = build_hip_abductor()
    abd_vol = abd_part.volume
    abd_mass = abd_vol * RHO_7075
    print(f"  mass={abd_mass:.1f}g vol={abd_vol:.1f}mm³")
    abd_step = parts_dir / "hip_abductor_left_v2.step"
    export_step(abd_part, str(abd_step))
    summary["hip_abductor"] = {
        "length_mm": ABD_LEN,
        "estimated_mass_g": round(abd_mass, 1),
        "volume_mm3": round(abd_vol, 1),
        "boss_dia_mm": ABD_PIVOT_BOSS_DIA,
        "step_file": abd_step.name,
    }
    abd_meta = build_part_metadata(
        "hip_abductor_left_v2",
        "Hip Abductor Arm v2 (between hip_bracket and hip_pitch motor)",
        abd_mass,
        abd_vol,
        ABD_LEN,
        explode_offset=[0, 0, 30],
        color="#fbbf24",
        transform={"translation": [0, 0, 12], "rotation": [0, 0, 0, 1]},
        mount_points=[
            {"id": "abduction_mount", "mounted_to": "hip_bracket abduction 圆筒 ID 22", "fastener": "M2.5×6 × 4"},
            {"id": "pitch_mount", "mounted_to": "hip_pitch BLDC 定子", "fastener": "M2.5×6 × 4"},
        ],
    )
    (parts_dir / "hip_abductor_left_v2.json").write_text(
        json.dumps(abd_meta, indent=2, ensure_ascii=False)
    )

    # ── 写汇总 ──────────────────────────────────────────────────
    summary["v2_active_mass_g_estimate"] = {
        "wall_2mm": round(
            summary["femur"]["grades"]["wall_2mm"]["estimated_mass_g"]
            + summary["tibia"]["grades"]["wall_2mm"]["estimated_mass_g"]
            + summary["hip_abductor"]["estimated_mass_g"],
            1,
        ),
        "wall_3mm": round(
            summary["femur"]["grades"]["wall_3mm"]["estimated_mass_g"]
            + summary["tibia"]["grades"]["wall_3mm"]["estimated_mass_g"]
            + summary["hip_abductor"]["estimated_mass_g"],
            1,
        ),
        "wall_4mm": round(
            summary["femur"]["grades"]["wall_4mm"]["estimated_mass_g"]
            + summary["tibia"]["grades"]["wall_4mm"]["estimated_mass_g"]
            + summary["hip_abductor"]["estimated_mass_g"],
            1,
        ),
        "v2_target_g": 70.0,
        "note": "活动质量(femur+tibia+abductor),不含 hip_bracket(17.8g)",
    }

    (out_dir / "estimates.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False)
    )
    print(f"[+] estimates → {out_dir / 'estimates.json'}")
    print("[✓] LF-MECH-2/3 done")


if __name__ == "__main__":
    main()
