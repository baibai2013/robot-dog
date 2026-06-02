"""QDD 关节模块 v4 — 把 v3 单实体 placeholder 升级成 stator/rotor 拆分 + 磁铁座 + M3 接口。

三关节(hip_abduction / hip_pitch / knee)共用同一物理模块,差异只在装配位姿。
本脚本输出:
  parts/joint_module_v4.step          — 整体装配体
  parts/joint_module_v4_stator.step   — stator(固定到 parent_link)
  parts/joint_module_v4_rotor.step    — rotor + output flange + magnet seat(固定到 child_link)
  output/LF-MECH-joint-v4/joint_module_v4.json — meta(质量/接口/磁铁座)

坐标系:
  +Z = 关节旋转轴(rotor 绕 +Z 转)
  z=0       : encoder 盖板底面(stator 端,贴 parent_link)
  z=2.5     : 磁铁座底(在 rotor 内,⌀6 H7,从轴尾凹下)
  z=8       : encoder 段顶 / motor stator 起点
  z=18      : motor stator 顶 / harmonic 起点
  z=38      : harmonic 顶 / output flange 起点
  z=44      : output flange 顶面(贴 child_link)
"""
from __future__ import annotations

import json
from pathlib import Path

from build123d import (
    Align,
    Axis,
    BuildPart,
    BuildSketch,
    Cylinder,
    GridLocations,
    Hole,
    Location,
    Locations,
    Mode,
    Part,
    Plane,
    Pos,
    Rectangle,
    chamfer,
    export_step,
    extrude,
)

ROOT = Path(__file__).parent
PARTS_DIR = ROOT.parent.parent / "parts"
PARTS_DIR.mkdir(parents=True, exist_ok=True)

# ───────── QDD 模组主尺寸(沿用 v3,Φ45×44 风格)─────────
ENCODER_R = 15.0
STATOR_R = 20.0
HARMONIC_R = 22.5
FLANGE_R = 20.0

ENC_H = 8.0
STA_H = 10.0
HAR_H = 20.0
FLG_H = 6.0

TOTAL_H = ENC_H + STA_H + HAR_H + FLG_H  # 44.0

# 中心轴
SHAFT_R = 4.0   # Φ8 主轴
SHAFT_THROUGH = SHAFT_R   # 整体贯穿轴

# AS5047P 磁铁座(spec leg-geometry.yaml v2.0)
MAGNET_DIA = 6.0
MAGNET_DEPTH = 2.5
MAGNET_FIT = "H7"

# Stator 安装(parent_link 接口):harmonic 外壳一圈 4×M3
STATOR_BOLT_R = HARMONIC_R - 2.5    # 20 mm 圈半径(在外壳壁内)
STATOR_BOLT_TAP = 2.5 / 2           # M3 攻丝底孔 Φ2.5
STATOR_BOLT_DEPTH = 6.0
STATOR_BOLT_Z = ENC_H + STA_H + HAR_H * 0.5  # 18 + 10 = 28(harmonic 中段)

# Rotor 输出法兰(child_link 接口):flange 顶面一圈 4×M3 通孔
FLANGE_BOLT_R = 14.0
FLANGE_BOLT_DIA = 3.4 / 2           # M3 通孔 Φ3.4
FLANGE_BOLT_Z = ENC_H + STA_H + HAR_H  # 38(法兰底)


def build_stator() -> Part:
    """Stator = encoder cover + motor housing + harmonic 外壳。
    固定到 parent_link,中心被 rotor 轴贯穿。
    """
    with BuildPart() as bp:
        # encoder 段(空心,内嵌 PCB + 磁铁正对)
        Cylinder(ENCODER_R, ENC_H,
                 align=(Align.CENTER, Align.CENTER, Align.MIN))
        # motor housing
        with BuildPart(Pos(0, 0, ENC_H), mode=Mode.ADD):
            Cylinder(STATOR_R, STA_H,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
        # harmonic 外壳(最外径)
        with BuildPart(Pos(0, 0, ENC_H + STA_H), mode=Mode.ADD):
            Cylinder(HARMONIC_R, HAR_H,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 中心通孔:rotor 轴贯穿 stator(SHAFT_R + 0.3 间隙)
        with BuildPart(mode=Mode.SUBTRACT):
            Cylinder(SHAFT_R + 0.3, TOTAL_H - FLG_H + 0.5,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))

        # Stator → parent_link 安装孔阵(harmonic 中段一圈 4×M3 攻丝底孔,径向)
        # 4 个对称孔,arch_R = HARMONIC_R, depth = STATOR_BOLT_DEPTH
        for ang_deg in (0, 90, 180, 270):
            import math
            ang = math.radians(ang_deg)
            cx = HARMONIC_R * math.cos(ang)
            cy = HARMONIC_R * math.sin(ang)
            with BuildPart(
                Location((cx, cy, STATOR_BOLT_Z)),
                mode=Mode.SUBTRACT,
            ):
                # 沿径向钻入 STATOR_BOLT_DEPTH
                # 用沿 +X 方向的圆柱旋转到对应方向
                from build123d import Rot
                axis_loc = Rot(0, 90, ang_deg)  # 让圆柱轴向朝径向内
                with BuildPart(axis_loc, mode=Mode.ADD):
                    Cylinder(
                        STATOR_BOLT_TAP, STATOR_BOLT_DEPTH * 2,
                        align=(Align.CENTER, Align.CENTER, Align.CENTER),
                    )

        # 阶梯倒角 0.4 mm
        try:
            chamfer(bp.edges().filter_by(Axis.Z, reverse=True), length=0.4)
        except Exception:
            pass

    return bp.part


def build_rotor() -> Part:
    """Rotor = 中心轴 + 输出法兰 + 磁铁座(尾端)。
    固定到 child_link,绕 +Z 转。
    """
    with BuildPart() as bp:
        # 中心轴(从 z=0 到 z=38,贯穿 stator)
        Cylinder(SHAFT_R, ENC_H + STA_H + HAR_H,
                 align=(Align.CENTER, Align.CENTER, Align.MIN))
        # 输出法兰(z=38~44)
        with BuildPart(Pos(0, 0, ENC_H + STA_H + HAR_H), mode=Mode.ADD):
            Cylinder(FLANGE_R, FLG_H,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))

        # AS5047P 磁铁座(轴尾端面凹,从 z=0 向 +Z 凹 MAGNET_DEPTH)
        with BuildPart(mode=Mode.SUBTRACT):
            Cylinder(MAGNET_DIA / 2, MAGNET_DEPTH,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 输出法兰 → child_link 安装孔阵(顶面 4×M3 通孔)
        for ang_deg in (45, 135, 225, 315):
            import math
            ang = math.radians(ang_deg)
            cx = FLANGE_BOLT_R * math.cos(ang)
            cy = FLANGE_BOLT_R * math.sin(ang)
            with BuildPart(
                Location((cx, cy, FLANGE_BOLT_Z)),
                mode=Mode.SUBTRACT,
            ):
                Cylinder(FLANGE_BOLT_DIA, FLG_H + 1,
                         align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 倒角
        try:
            chamfer(bp.edges().filter_by(Axis.Z, reverse=True), length=0.3)
        except Exception:
            pass

    return bp.part


def main():
    stator = build_stator()
    rotor = build_rotor()

    # 整体装配 = stator + rotor(rotor 默认 0° 位)
    with BuildPart() as full:
        with BuildPart(mode=Mode.ADD):
            from build123d import add
            add(stator)
        with BuildPart(mode=Mode.ADD):
            from build123d import add
            add(rotor)

    # 导出
    out_assembly = PARTS_DIR / "joint_module_v4.step"
    out_stator = PARTS_DIR / "joint_module_v4_stator.step"
    out_rotor = PARTS_DIR / "joint_module_v4_rotor.step"
    export_step(full.part, str(out_assembly))
    export_step(stator, str(out_stator))
    export_step(rotor, str(out_rotor))

    # 估质量(7075-T6 ρ=2.81 g/cm³;encoder/PCB 段当作 plastic ρ=1.2)
    # 这里用 build123d volume 估算,简化:全 7075 估上限
    rho_alu = 2.81e-3   # g/mm³
    m_stator = stator.volume * rho_alu
    m_rotor = rotor.volume * rho_alu
    m_total = m_stator + m_rotor

    meta = {
        "id": "joint_module_v4",
        "name": "QDD Joint Module v4 (stator/rotor split + AS5047P magnet seat)",
        "owner": "mechanical",
        "version": "v4.0",
        "spec_anchor": "domains/mechanical/specs/leg-geometry.yaml v2.0",
        "supersedes": "qdd_module_v3 (placeholder, 单实体无拆分)",
        "applies_to_joints": ["hip_abduction", "hip_pitch", "knee"],
        "envelope": {
            "outer_dia_mm": HARMONIC_R * 2,
            "total_height_mm": TOTAL_H,
            "shaft_dia_mm": SHAFT_R * 2,
        },
        "mass_g_estimate": {
            "stator": round(m_stator, 1),
            "rotor": round(m_rotor, 1),
            "total": round(m_total, 1),
            "note": "假设全 7075-T6 ρ=2.81 g/cm³ 的上限估算;实际 encoder PCB 段更轻",
        },
        "interfaces": {
            "stator_to_parent_link": {
                "type": "4× M3 攻丝底孔(径向)",
                "bolt_circle_dia_mm": HARMONIC_R * 2,
                "z_mm": STATOR_BOLT_Z,
                "tap_dia_mm": STATOR_BOLT_TAP * 2,
                "depth_mm": STATOR_BOLT_DEPTH,
            },
            "rotor_to_child_link": {
                "type": "4× M3 通孔(顶面)",
                "bolt_circle_dia_mm": FLANGE_BOLT_R * 2,
                "z_mm": FLANGE_BOLT_Z,
                "thru_dia_mm": FLANGE_BOLT_DIA * 2,
            },
        },
        "magnet_seat": {
            "dia_mm": MAGNET_DIA,
            "depth_mm": MAGNET_DEPTH,
            "fit": MAGNET_FIT,
            "concentricity_max_mm": 0.25,
            "location": "rotor 轴尾端面 (z=0)",
            "purpose": "AS5047P 磁铁压入,与 stator encoder PCB 正对",
        },
        "axis_convention": {
            "rotation_axis": "+Z (rotor 绕 +Z 转)",
            "stator_face_to_parent": "z=0 (encoder 盖板底)",
            "rotor_face_to_child": "z=44 (输出法兰顶面)",
        },
        "files": {
            "assembly_step": "domains/mechanical/parts/joint_module_v4.step",
            "stator_step": "domains/mechanical/parts/joint_module_v4_stator.step",
            "rotor_step": "domains/mechanical/parts/joint_module_v4_rotor.step",
        },
    }
    meta_path = ROOT / "joint_module_v4.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False))

    print(f"✅ stator volume = {stator.volume:.1f} mm³, mass ≈ {m_stator:.1f} g")
    print(f"✅ rotor  volume = {rotor.volume:.1f} mm³, mass ≈ {m_rotor:.1f} g")
    print(f"✅ total  ≈ {m_total:.1f} g")
    print(f"✅ STEP -> {out_assembly}")
    print(f"✅ STEP -> {out_stator}")
    print(f"✅ STEP -> {out_rotor}")
    print(f"✅ meta -> {meta_path}")


if __name__ == "__main__":
    main()
