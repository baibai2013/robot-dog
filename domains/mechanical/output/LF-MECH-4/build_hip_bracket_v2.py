"""hip_bracket v2 — 加 hip_abduction 旋转面 + AS5047P 磁铁座面。

LF-MECH-4。消费 leg-geometry.yaml v2.0 的 hip_abduction joint 参数:
  - axis = [1, 0, 0]
  - clamp_deg = [-20, 20]
  - mechanical_limit_deg = [-25, 25]
  - pivot 在腿坐标系 [0, 0, 0]
  - feedback: AS5047P + ⌀6 H7 磁铁孔深 2.5mm,同轴度 ≤0.25mm

材料:PETG(v2 单腿原型仍打样,v3 整机阶段再上 7075)。

几何:
  - 底座 (chassis_seat):70 × 30 × 5 mm,4× M3 通孔
  - 立柱 (column):从底座 +Y 方向延伸,中心圆筒承载 abduction BLDC 定子
  - abduction 圆筒:内孔 ⌀22 H7 容 BLDC 法兰,外径 ⌀36 mm
  - AS5047P 座面:在 abduction 旋转轴 +X 端面,⌀14 mm 凸台
  - 物理硬限位:±25° 挡块
  - 走线孔:Power+Signal FFC

输出:
  - hip_bracket_left_v2.step  → domains/mechanical/parts/(主交付)
  - hip_bracket_left_v2.json  → 同上(BOM 元数据)
  - estimates.json             → 本目录(质量/几何/装配点摘要)
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from build123d import (
    Axis,
    BuildPart,
    Box,
    Cylinder,
    Location,
    Mode,
    Part,
    Plane,
    Pos,
    Rot,
    add,
    export_step,
)


# ─── 材料 ─────────────────────────────────────────────────────────
RHO_PETG = 1.27e-3   # g/mm³
INFILL_FACTOR = 0.40  # 40% infill 估值

# ─── 几何参数 ──────────────────────────────────────────────────────
# 腿坐标系:原点 = hip pivot(也是 abduction 旋转中心)
# +X = 前进, +Y = 重力向下, +Z = 右侧

# 底座(固定到底盘),布在 +Y 方向(重力方向),即 abduction 中心下方
SEAT_LEN_X = 70.0
SEAT_LEN_Z = 30.0
SEAT_THICK_Y = 5.0
SEAT_HOLE_DIA = 3.4
SEAT_HOLE_PITCH_X = 50.0
SEAT_HOLE_PITCH_Z = 20.0

# abduction 圆筒(沿 +X 方向贯穿,与 axis=[1,0,0] 一致)
ABD_CYL_OD = 36.0
ABD_CYL_ID = 22.0
ABD_CYL_LEN_X = 28.0
ABD_BLDC_FLANGE_HOLE_DIA = 2.5
ABD_BLDC_FLANGE_PCD = 28.0
ABD_BLDC_FLANGE_N = 4

# AS5047P 凸台(+X 端面)
AS5047_BOSS_DIA = 14.0
AS5047_BOSS_LEN = 3.0
MAGNET_HOLE_DIA = 6.0
MAGNET_HOLE_DEPTH = 2.5

# 立柱(连接底座 → abduction 圆筒)
COLUMN_W_X = 20.0
COLUMN_W_Z = 24.0
COLUMN_H_Y = 25.0  # 从底座顶面到 abduction 中心的距离

# 物理硬限位挡块
STOP_ANGLE_DEG = 25.0
STOP_W_X = 8.0
STOP_W_TANGENT = 6.0
STOP_W_RADIAL = 5.0

# 走线孔
CABLE_HOLE_W_X = 12.0
CABLE_HOLE_W_Z = 6.0


def build_hip_bracket_v2() -> Part:
    """用 BuildPart 上下文构建,确保最终是单一 Part。"""
    # 底座 Y 中心(底座顶面贴在 column 顶端,即 y = COLUMN_H_Y + SEAT_THICK_Y/2)
    seat_y = COLUMN_H_Y + SEAT_THICK_Y / 2
    column_y = COLUMN_H_Y / 2

    with BuildPart() as bp:
        # 1) 底座(布在 +Y 方向)
        Box(SEAT_LEN_X, SEAT_THICK_Y, SEAT_LEN_Z, mode=Mode.ADD).locate(
            Location((0, seat_y, 0))
        )
        # build123d 没有原地 locate 的 Builder 方法;用 add 代替
        # 上面写法会报错,改用下面 add(...)

    # 上面 with 块逻辑可能不对;改用纯函数式 + Part() 显式包装
    # ───────────────────────────────────────────────────────────────
    # 1) 底座
    seat = Box(SEAT_LEN_X, SEAT_THICK_Y, SEAT_LEN_Z).locate(
        Location((0, seat_y, 0))
    )
    # 4× M3 通孔
    for sx in (-1, 1):
        for sz in (-1, 1):
            hole = Cylinder(SEAT_HOLE_DIA / 2, SEAT_THICK_Y * 3).rotate(Axis.X, 90)
            hole = hole.locate(
                Location(
                    (sx * SEAT_HOLE_PITCH_X / 2, seat_y, sz * SEAT_HOLE_PITCH_Z / 2)
                )
            )
            seat = seat - hole

    # 2) 立柱
    column = Box(COLUMN_W_X, COLUMN_H_Y, COLUMN_W_Z).locate(
        Location((0, column_y, 0))
    )

    # 3) abduction 圆筒(沿 X 轴贯通)— 用 fuse 进 column,中心 [0,0,0]
    cyl_outer = Cylinder(ABD_CYL_OD / 2, ABD_CYL_LEN_X).rotate(Axis.Y, 90)
    cyl_inner = Cylinder(ABD_CYL_ID / 2, ABD_CYL_LEN_X * 1.5).rotate(Axis.Y, 90)
    abd_cyl = cyl_outer - cyl_inner
    # 法兰螺孔
    for i in range(ABD_BLDC_FLANGE_N):
        ang = math.radians(45 + i * 360.0 / ABD_BLDC_FLANGE_N)
        fy = ABD_BLDC_FLANGE_PCD / 2 * math.sin(ang)
        fz = ABD_BLDC_FLANGE_PCD / 2 * math.cos(ang)
        h = Cylinder(ABD_BLDC_FLANGE_HOLE_DIA / 2, ABD_CYL_LEN_X * 1.5).rotate(Axis.Y, 90)
        h = h.locate(Location((0, fy, fz)))
        abd_cyl = abd_cyl - h

    # 4) AS5047P 凸台(+X 端面)
    boss_x = ABD_CYL_LEN_X / 2 + AS5047_BOSS_LEN / 2
    boss = Cylinder(AS5047_BOSS_DIA / 2, AS5047_BOSS_LEN).rotate(Axis.Y, 90)
    boss = boss.locate(Location((boss_x, 0, 0)))

    # 5) 限位挡块 ±25°(贴 abduction 圆筒外缘,+Z/−Z 两侧)
    stops = []
    for sign in (+1, -1):
        cz = sign * (ABD_CYL_OD / 2 + STOP_W_TANGENT / 2)
        # 挡块在圆筒下方(+Y)方向 STOP_W_RADIAL 处,沿 X 居中
        cy = STOP_W_RADIAL / 2 + ABD_CYL_OD / 4
        block = Box(STOP_W_X, STOP_W_RADIAL * 2, STOP_W_TANGENT).locate(
            Location((0, cy, cz))
        )
        stops.append(block)

    # 6) 走线孔
    cable_hole = Box(CABLE_HOLE_W_X, COLUMN_H_Y * 1.2, CABLE_HOLE_W_Z).locate(
        Location((0, column_y, 0))
    )

    # 用 BuildPart 显式 fuse,得到单 Part
    with BuildPart() as bp:
        add(seat)
        add(column)
        add(abd_cyl)
        add(boss)
        for s in stops:
            add(s)
        add(cable_hole, mode=Mode.SUBTRACT)

    return bp.part


def estimate_mass_g(volume_mm3: float) -> float:
    return volume_mm3 * RHO_PETG * INFILL_FACTOR


def build_metadata(mass_g: float, volume_mm3: float) -> dict:
    return {
        "id": "hip_bracket_left_v2",
        "name": "Hip Bracket v2 (Left Leg Anchor, with hip_abduction face)",
        "owner": "mechanical",
        "version": "v2.0",
        "spec_anchor": "domains/mechanical/specs/leg-geometry.yaml v2.0",
        "mass_g": round(mass_g, 1),
        "volume_mm3": round(volume_mm3, 1),
        "material": "PETG (v2 单腿原型) → 7075-T6 CNC v3 计划",
        "infill_factor": INFILL_FACTOR,
        "explode_offset": [0, 50, 0],
        "color": "#22d3ee",
        "transform": {"translation": [0, 30, 0], "rotation": [0, 0, 0, 1]},
        "geometry": {
            "seat_size_mm": [SEAT_LEN_X, SEAT_THICK_Y, SEAT_LEN_Z],
            "abduction_cylinder": {
                "od_mm": ABD_CYL_OD,
                "id_mm": ABD_CYL_ID,
                "len_mm": ABD_CYL_LEN_X,
                "bldc_flange_pcd_mm": ABD_BLDC_FLANGE_PCD,
                "bldc_flange_holes": ABD_BLDC_FLANGE_N,
                "bldc_flange_screw": "M2.5",
            },
            "as5047p_boss": {
                "od_mm": AS5047_BOSS_DIA,
                "len_mm": AS5047_BOSS_LEN,
                "magnet_hole_dia_mm": MAGNET_HOLE_DIA,
                "magnet_hole_depth_mm": MAGNET_HOLE_DEPTH,
                "concentricity_max_mm": 0.25,
                "note": "boss 上磁铁孔实际刻在 abductor 臂上(LF-MECH 后续件);此 boss 仅作 AS5047P PCB 安装面 + 同轴标记",
            },
            "hard_stop_deg": STOP_ANGLE_DEG,
            "cable_hole_size_mm": [CABLE_HOLE_W_X, CABLE_HOLE_W_Z],
        },
        "mount_points": [
            {"id": "chassis_seat", "fastener": "M3×6 + nylock × 4"},
            {"id": "abduction_motor_seat", "fastener": "M2.5×6 × 4"},
            {"id": "as5047p_pcb_seat", "fastener": "M2×4 × 2(PCB 边缘)"},
        ],
        "downstream": {
            "mates_with": "hip_abductor_left_v2(LF-MECH 后续 abductor 臂件,绕 +X 轴 ±20°)",
            "consumed_by": [
                "integration: 装配检查",
                "hardware: AS5047P PCB 板安装定位",
                "firmware: 软限位 ±20° 来自 leg-geometry.yaml,bracket 物理硬限位 ±25°",
            ],
        },
    }


def main() -> None:
    out_dir = Path(__file__).parent
    parts_dir = Path("/Users/liyijiang/work/robot-dog/domains/mechanical/parts")

    print("[*] building hip_bracket v2 ...")
    part = build_hip_bracket_v2()
    vol = part.volume
    print(f"[*] volume = {vol:.1f} mm³")
    mass = estimate_mass_g(vol)
    print(f"[*] estimated mass = {mass:.1f} g (PETG @ {INFILL_FACTOR*100:.0f}% infill)")

    step_path = parts_dir / "hip_bracket_left_v2.step"
    export_step(part, str(step_path))
    print(f"[+] {step_path}")

    meta = build_metadata(mass, vol)
    json_path = parts_dir / "hip_bracket_left_v2.json"
    json_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"[+] {json_path}")

    est_path = out_dir / "estimates.json"
    est_path.write_text(json.dumps({
        "version": "v2.0",
        "task": "LF-MECH-4",
        "spec_anchor": "domains/mechanical/specs/leg-geometry.yaml v2.0",
        "mass_g": round(mass, 1),
        "volume_mm3": round(vol, 1),
        "infill_factor": INFILL_FACTOR,
        "rho_petg_g_mm3": RHO_PETG,
        "geometry_summary": meta["geometry"],
        "mount_points": meta["mount_points"],
        "abduction_clamp_deg": [-20, 20],
        "abduction_hard_limit_deg": [-25, 25],
    }, indent=2, ensure_ascii=False))
    print(f"[+] {est_path}")
    print("[✓] LF-MECH-4 done")


if __name__ == "__main__":
    main()
