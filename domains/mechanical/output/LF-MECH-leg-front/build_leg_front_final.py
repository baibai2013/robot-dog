"""LF-MECH-leg-front — 左前腿最终装配。

把已有零件合体:
  连杆(v3 工业级 Loft):hip_bracket / hip_abductor / femur / tibia
  关节(v4 stator/rotor 拆分 + AS5047P 磁铁座):× 3

不重做几何,只 import_step 已生产的零件 + 摆位 + 装配 STEP。

姿态:abd=0°,hip_pitch=0°(femur 沿 +Y 竖直向下),knee=45°(对齐受力分析 §1)。

leg 坐标:原点=hip pivot,+X 前,+Y 下,+Z 右(右手系)。

输出:
  leg_front_final.step  整腿装配
  leg_front_final.stl   整腿三角网
  placed.json           各零件 placement 元数据(渲染消费)
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from build123d import (
    Compound,
    Location,
    Pos,
    Rot,
    export_step,
    export_stl,
    import_step,
)

ROOT = Path(__file__).parent
PARTS_DIR = ROOT.parent.parent / "parts"

# ── 几何常量(对齐 leg-geometry.yaml v2.1)──────────────────────────
L0 = 25.0   # abductor 臂长(abduction → pitch)
L1 = 80.0   # femur (pitch → knee)
L2 = 70.0   # tibia (knee → foot)

# 关节模块 v4 envelope
JOINT_TOTAL_H = 44.0
JOINT_OUTER_R = 22.5

# 站立姿态
ABD_DEG = 0.0
PITCH_DEG = 0.0
KNEE_DEG = 45.0   # 对齐 leg-load-analysis 工况


def load_parts() -> dict:
    """加载所有 STEP 零件。"""
    return {
        "joint_stator": import_step(str(PARTS_DIR / "joint_module_v4_stator.step")),
        "joint_rotor":  import_step(str(PARTS_DIR / "joint_module_v4_rotor.step")),
        "hip_bracket":  import_step(str(PARTS_DIR / "hip_bracket_left_v3.step")),
        "hip_abductor": import_step(str(PARTS_DIR / "hip_abductor_left_v3.step")),
        "femur":        import_step(str(PARTS_DIR / "femur_left_v3.step")),
        "tibia":        import_step(str(PARTS_DIR / "tibia_left_v3.step")),
    }


def assemble(parts: dict):
    """按站立姿态把零件摆到 leg 坐标系。

    关节模块 v4 自身坐标:+Z = 旋转轴,z=0 = stator 底(贴 parent),z=44 = rotor 输出法兰顶。
    连杆 v3 自身坐标:hip_bracket 是 +Z 抱 motor;abductor 沿 +Z 出 25mm;femur/tibia 沿 +X 出。
    """
    placed = []  # (part, label, color)

    # ─────── 1. hip_bracket(固定到机身)───────
    # bracket 自坐标 +Z = abduction 旋转轴 = leg +X
    # 把 bracket 的 +Z 旋到 leg +X
    bracket_loc = Rot(0, 90, 0)
    placed.append((parts["hip_bracket"].moved(bracket_loc),
                   "hip_bracket_left_v3", "lightslategray"))

    # ─────── 2. hip_abduction 关节模块(轴 = leg +X)───────
    # stator 自坐标 +Z 旋到 leg +X,stator 底面在 leg 原点
    # 让 stator 沿 leg +X 出 0~JOINT_TOTAL_H
    abd_joint_base = Rot(0, 90, 0)  # 自身 +Z → leg +X
    placed.append((parts["joint_stator"].moved(abd_joint_base),
                   "hip_abduction_stator", "dimgray"))
    # rotor 与 stator 共 stator base,绕 leg +X 旋转 ABD_DEG
    abd_rotor_loc = Rot(ABD_DEG, 0, 0) * abd_joint_base
    placed.append((parts["joint_rotor"].moved(abd_rotor_loc),
                   "hip_abduction_rotor", "darkorange"))

    # ─────── 3. hip_abductor 臂(连接 abduction → pitch)───────
    # abductor 自身 +Z = 臂方向(L0=25)
    # rotor 输出法兰顶在 leg +X 方向 z=JOINT_TOTAL_H
    # abductor 起点 = abduction rotor 输出法兰顶 = leg (JOINT_TOTAL_H, 0, 0)
    # 然后 abductor 自坐标 +Z 旋到 leg +X(与 abduction 旋转轴同向),再绕 leg +X 转 ABD_DEG
    abd_arm_loc = Rot(ABD_DEG, 0, 0) * Pos(JOINT_TOTAL_H, 0, 0) * Rot(0, 90, 0)
    placed.append((parts["hip_abductor"].moved(abd_arm_loc),
                   "hip_abductor_left_v3", "steelblue"))

    # abductor 末端在 leg 系(ABD=0 时):沿 +X 偏移 (JOINT_TOTAL_H + L0)
    abd_rad = math.radians(ABD_DEG)
    pitch_origin_x = JOINT_TOTAL_H + L0
    pitch_origin_y = 0.0   # ABD=0 时
    pitch_origin_z = 0.0
    pitch_origin = (pitch_origin_x, pitch_origin_y, pitch_origin_z)

    # ─────── 4. hip_pitch 关节模块(轴 = leg +Z)───────
    # pitch 旋转轴 = leg +Z(侧向),stator +Z 直接对齐 leg +Z(无需旋转)
    # 几何意图:rotor 输出法兰(自身 z=44)贴 femur hub 外侧(leg z=+4),
    # stator 底(自身 z=0)落在 leg z = -JOINT_TOTAL_H + 4 = -40。
    # 这样关节模块沿 leg -Z 方向延伸,rotor 与 femur hub 共心装配。
    pitch_z_offset = -JOINT_TOTAL_H + 4.0   # rotor 顶贴 femur hub 外侧
    pitch_joint_base = Pos(*pitch_origin) * Pos(0, 0, pitch_z_offset)
    placed.append((parts["joint_stator"].moved(pitch_joint_base),
                   "hip_pitch_stator", "dimgray"))
    pitch_rotor_loc = pitch_joint_base * Rot(0, 0, PITCH_DEG)
    placed.append((parts["joint_rotor"].moved(pitch_rotor_loc),
                   "hip_pitch_rotor", "darkorange"))

    # ─────── 5. femur(pitch → knee)───────
    # femur 自坐标 +X = 连杆方向
    # 站立中位:femur 沿 leg +Y(竖直向下) → 自身 +X 旋到 leg +Y
    # Rot(0, 0, 90):绕 leg +Z 旋 90° → 自身 +X 朝 leg +Y
    # PITCH_DEG 增加 → femur 末端向后(-X),所以加 -PITCH_DEG
    femur_angle_z = 90.0 + (-PITCH_DEG)
    femur_loc = Pos(*pitch_origin) * Rot(0, 0, femur_angle_z)
    placed.append((parts["femur"].moved(femur_loc),
                   "femur_left_v3", "navy"))

    # femur 末端在 leg 系
    pitch_rad = math.radians(PITCH_DEG)
    # femur 自身 +X 经 Rot(0,0,90+(-pitch))后:
    #   分量 = (cos(90-pitch), sin(90-pitch), 0) = (sin(pitch), cos(pitch), 0)
    knee_x = pitch_origin_x + L1 * math.sin(-pitch_rad)
    knee_y = pitch_origin_y + L1 * math.cos(-pitch_rad)
    knee_z = pitch_origin_z
    knee_origin = (knee_x, knee_y, knee_z)

    # ─────── 6. knee 关节模块(轴 = leg +Z,与 pitch 同向)───────
    knee_joint_base = Pos(*knee_origin) * Pos(0, 0, pitch_z_offset)
    placed.append((parts["joint_stator"].moved(knee_joint_base),
                   "knee_stator", "dimgray"))
    knee_rotor_loc = knee_joint_base * Rot(0, 0, -KNEE_DEG)
    placed.append((parts["joint_rotor"].moved(knee_rotor_loc),
                   "knee_rotor", "darkorange"))

    # ─────── 7. tibia(knee → foot)───────
    # tibia 自坐标 +X 旋到当前 femur 方向再绕 -KNEE_DEG
    # 即 femur 角 + (-KNEE_DEG)
    tibia_angle_z = 90.0 + (-PITCH_DEG) + (-KNEE_DEG)
    tibia_loc = Pos(*knee_origin) * Rot(0, 0, tibia_angle_z)
    placed.append((parts["tibia"].moved(tibia_loc),
                   "tibia_left_v3", "firebrick"))

    # 足端坐标(用于报告/校验)
    tibia_rad = math.radians(tibia_angle_z)
    foot_x = knee_x + L2 * math.cos(tibia_rad)
    foot_y = knee_y + L2 * math.sin(tibia_rad)
    foot_z = knee_z

    return placed, {
        "pose": {"abd_deg": ABD_DEG, "pitch_deg": PITCH_DEG, "knee_deg": KNEE_DEG},
        "key_points_leg_xyz_mm": {
            "hip_pivot": [0, 0, 0],
            "abd_to_pitch_pivot": [pitch_origin_x, pitch_origin_y, pitch_origin_z],
            "knee_pivot": [round(knee_x, 2), round(knee_y, 2), round(knee_z, 2)],
            "foot_tip": [round(foot_x, 2), round(foot_y, 2), round(foot_z, 2)],
        },
    }


def main():
    print("== 加载零件 STEP ==")
    parts = load_parts()
    for k, p in parts.items():
        bb = p.bounding_box().size
        print(f"  {k:14s} bbox=({bb.X:.1f}, {bb.Y:.1f}, {bb.Z:.1f}) mm")

    print("\n== 装配(站立姿态:abd=0, pitch=0, knee=45)==")
    placed, meta = assemble(parts)
    children = [p for p, _, _ in placed]
    asm = Compound(label="leg_front_final", children=children)

    asm_step = ROOT / "leg_front_final.step"
    asm_stl = ROOT / "leg_front_final.stl"
    export_step(asm, str(asm_step))
    export_stl(asm, str(asm_stl))
    print(f"  → {asm_step.name}")
    print(f"  → {asm_stl.name}")

    # 单零件 STL(渲染用,带在装配中的位姿)
    asm_dir = ROOT / "asm_parts"
    asm_dir.mkdir(exist_ok=True)
    placed_meta = []
    for i, (p, label, color) in enumerate(placed):
        slug = f"asm_{i:02d}_{label}"
        export_stl(p, str(asm_dir / f"{slug}.stl"))
        placed_meta.append({"slug": slug, "label": label, "color": color})

    meta_full = {
        "id": "leg-front-final",
        "name": "Left Front Leg Assembly (v3 links + v4 joint modules)",
        "owner": "mechanical",
        "version": "v1.0",
        "spec_anchor": "domains/mechanical/specs/leg-geometry.yaml v2.1",
        "load_analysis_anchor": "domains/mechanical/specs/leg-load-analysis.md v1.0",
        "pose": meta["pose"],
        "key_points_leg_xyz_mm": meta["key_points_leg_xyz_mm"],
        "placed": placed_meta,
        "files": {
            "assembly_step": "domains/mechanical/output/LF-MECH-leg-front/leg_front_final.step",
            "assembly_stl":  "domains/mechanical/output/LF-MECH-leg-front/leg_front_final.stl",
        },
    }
    (ROOT / "placed.json").write_text(json.dumps(meta_full, indent=2, ensure_ascii=False))
    print(f"  → placed.json")

    print("\n== 关键点(leg 坐标)==")
    for k, v in meta["key_points_leg_xyz_mm"].items():
        print(f"  {k:24s} = {v}")

    print("\n✅ leg_front_final 装配完成")


if __name__ == "__main__":
    main()
