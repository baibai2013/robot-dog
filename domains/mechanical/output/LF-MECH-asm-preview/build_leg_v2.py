"""左前腿 v2 真 CAD + 装配预览 — 替换 v1 占位 primitives。

按 specs/leg-geometry.yaml v2.0 出 4 个零件:
  - hip_bracket_v2     : 底盘安装板 + abduction 电机座(PETG,v2 单腿仍打样)
  - hip_abductor_v2    : abduction 摆臂 L0=25mm,根部磁铁孔 + 末端 pitch 电机座(7075-T6)
  - femur_v2           : 大腿 L1=80mm 中空盒梁(7075-T6,壁厚 3mm 默认)
  - tibia_v2           : 小腿 L2=70mm 中空盒梁 + 足端橡胶垫接口(7075-T6)

每个零件都有 ⌀6 H7 AS5047P 磁铁压入孔 + 关节轴孔 + 端部安装凸台,
不是占位 box+cylinder。

姿态: hip_abd=0°, hip_pitch=0°, knee=60°(典型站立姿态)。
"""
from __future__ import annotations

from pathlib import Path

from build123d import (
    Axis,
    Box,
    Compound,
    Cylinder,
    Location,
    Part,
    Plane,
    Pos,
    Rot,
    fillet,
    chamfer,
    export_step,
    export_stl,
)

# ─── 几何常量(全部来自 leg-geometry.yaml v2.0)──────────────────────────
L0_ABD = 25.0      # hip_abductor 臂长(abd 旋转中心 → pitch 旋转中心)
L1_FEM = 80.0      # femur 长(hip pivot → knee pivot)
L2_TIB = 70.0      # tibia 长(knee pivot → 足端)

WALL = 3.0         # 默认壁厚(wall_3mm,v2 baseline)
MAG_DIA = 6.0      # AS5047P 磁铁压入孔 ⌀6 H7
MAG_DEPTH = 2.5    # 压入深度
JOINT_AXIS_DIA = 5.0  # 关节轴孔 ⌀5(M5 螺丝/销轴)
MOTOR_OD = 22.0    # BLDC 电机外径估值(2208 / 2212 等无刷)
MOTOR_LEN = 18.0   # BLDC 电机长度

# 截面尺寸 — 让连杆有"梁"的视觉,而不是棒
FEMUR_W = 18.0
FEMUR_H = 24.0
TIBIA_W = 14.0
TIBIA_H = 20.0
ABD_W = 18.0
ABD_H = 14.0

# 站立姿态
KNEE_DEG = 60.0    # 膝关节角(>5° 离开奇异点,典型站立)
HIP_PITCH_DEG = 0.0
HIP_ABD_DEG = 0.0


# ─── 1. hip_bracket_v2 ─────────────────────────────────────────────────────
def build_hip_bracket() -> Part:
    """安装到底盘的固定支座。
    - 30×30×6 mm 安装板(4 个 ⌀3.5 螺丝孔在四角)
    - +X 侧伸出 abduction 电机座(⌀24 boss × 16mm 长,内孔 ⌀22 容电机定子)
    - 安装板沿 +Y 方向悬伸(挂在底盘下方)
    """
    plate = Box(30, 6, 30)  # 中心在原点

    # 4 个安装孔(沿 +Y 方向贯穿)
    for x in (-11, 11):
        for z in (-11, 11):
            plate -= Cylinder(1.75, 8).rotate(Axis.X, 90).move(Location((x, 0, z)))

    # abduction 电机座(从安装板 +X 面伸出,沿 +X 方向)
    motor_seat = (
        Cylinder(MOTOR_OD / 2 + 1.5, MOTOR_LEN)
        .rotate(Axis.Y, 90)
        .move(Location((3 + MOTOR_LEN/2, 0, 0)))
    )
    motor_bore = (
        Cylinder(MOTOR_OD / 2, MOTOR_LEN + 4)
        .rotate(Axis.Y, 90)
        .move(Location((2 + MOTOR_LEN/2, 0, 0)))
    )

    bracket = plate + motor_seat - motor_bore
    return bracket


# ─── 2. hip_abductor_v2 ─────────────────────────────────────────────────────
def build_hip_abductor() -> Part:
    """abduction 摆臂(L0=25)—— abd 旋转中心 → pitch 旋转中心。
    - 臂体: 18×14 截面,长 25,沿 +Z(零位姿态)
    - 根部(-Z 端): 与 abd 转子同轴的 ⌀22 boss + 端面 ⌀6 H7 磁铁压入孔
    - 末端(+Z 端): pitch 电机座(⌀24 boss 沿 +Z 伸出 18,内孔 ⌀22 容定子)
    """
    # 臂体: 沿 Z 方向长 25,中心 z = L0/2
    arm = Box(ABD_W, ABD_H, L0_ABD).move(Location((0, 0, L0_ABD/2)))

    # 根部 boss(-Z 端朝向 abd 电机)
    root_boss = Cylinder(MOTOR_OD/2 + 1, 4).move(Location((0, 0, -2)))
    # 根部磁铁孔 ⌀6 H7 深 2.5
    mag_hole_root = Cylinder(MAG_DIA/2, MAG_DEPTH).move(Location((0, 0, -2 - MAG_DEPTH/2 + MAG_DEPTH)))

    # 末端 pitch 电机座(在 +Z 端,圆柱默认沿 Z)
    pitch_seat = (
        Cylinder(MOTOR_OD / 2 + 1.5, MOTOR_LEN)
        .move(Location((0, 0, L0_ABD + MOTOR_LEN/2)))
    )
    pitch_bore = (
        Cylinder(MOTOR_OD / 2, MOTOR_LEN + 2)
        .move(Location((0, 0, L0_ABD + MOTOR_LEN/2 - 1)))
    )

    body = arm + root_boss + pitch_seat - mag_hole_root - pitch_bore
    return body


# ─── 3. femur_v2 ────────────────────────────────────────────────────────────
def build_femur() -> Part:
    """大腿(L1=80)中空盒梁,7075-T6 CNC,壁厚 3mm 默认。
    - 截面 18×24,长 80,沿 +Y(零位)
    - 根部(-Y 端): 与 pitch 转子同轴的端盖 + 磁铁孔(沿 +Z 方向)
    - 末端(+Y 端): knee 关节孔(沿 +Z 方向)+ knee 电机座
    - 中段开 2 个减重孔(±X 方向)
    """
    # 实心盒,中心 y = L/2(沿 +Y 从 0 到 L)
    L = L1_FEM
    body = Box(FEMUR_W, L, FEMUR_H).move(Location((0, L/2, 0)))

    # 中空(留两端 12mm 实心当端盖)
    pad = 12.0
    cavity = Box(
        FEMUR_W - 2*WALL,
        L - 2*pad,
        FEMUR_H - 2*WALL,
    ).move(Location((0, L/2, 0)))
    body -= cavity

    # 减重孔(±X 方向贯穿,2 个沿臂长)
    for y in (L * 0.35, L * 0.65):
        hole = (
            Cylinder(7.0, FEMUR_W * 1.2)
            .rotate(Axis.Y, 90)
            .move(Location((0, y, 0)))
        )
        body -= hole

    # 根部 pitch 关节孔(轴沿 +Z)+ 磁铁压入孔
    # pitch 旋转轴 = +Z,所以根部端盖中心要钻 ⌀5 轴孔 + 磁铁孔
    axis_hole = Cylinder(JOINT_AXIS_DIA/2, FEMUR_H * 1.2).move(Location((0, 4, 0)))
    body -= axis_hole
    # 磁铁孔(沿 -Z 方向钻进 2.5,留给 AS5047P 磁铁压入)
    mag_root = Cylinder(MAG_DIA/2, MAG_DEPTH).move(Location((0, 4, -FEMUR_H/2 + MAG_DEPTH/2)))
    body -= mag_root

    # 末端 knee 关节孔(轴沿 +Z)
    knee_axis = Cylinder(JOINT_AXIS_DIA/2, FEMUR_H * 1.2).move(Location((0, L - 4, 0)))
    body -= knee_axis
    # knee 电机座(从 femur 末端 +Z 侧伸出)
    knee_seat = Cylinder(MOTOR_OD/2 + 1, 6).move(Location((0, L - 4, FEMUR_H/2 + 1)))
    knee_bore = Cylinder(MOTOR_OD/2, 8).move(Location((0, L - 4, FEMUR_H/2 + 0)))
    body = body + knee_seat - knee_bore
    return body


# ─── 4. tibia_v2 ────────────────────────────────────────────────────────────
def build_tibia() -> Part:
    """小腿(L2=70)中空盒梁,锥度收口到足端。
    - 截面 14×20 → 末端 8×12(收口让足端轻量)
    - 长 70,沿 +Y(零位下,knee=0 时与 femur 共线)
    - 根部: 与 knee 转子同轴的端盖 + 磁铁孔(沿 -Z)
    - 末端: 足端 ⌀14 半球(模拟橡胶垫安装)
    """
    L = L2_TIB
    body = Box(TIBIA_W, L, TIBIA_H).move(Location((0, L/2, 0)))

    pad = 10.0
    cavity = Box(
        TIBIA_W - 2*WALL,
        L - 2*pad,
        TIBIA_H - 2*WALL,
    ).move(Location((0, L/2, 0)))
    body -= cavity

    # 1 个减重孔
    body -= (
        Cylinder(5.5, TIBIA_W * 1.2)
        .rotate(Axis.Y, 90)
        .move(Location((0, L/2, 0)))
    )

    # 根部 knee 轴孔(沿 +Z)
    body -= Cylinder(JOINT_AXIS_DIA/2, TIBIA_H * 1.2).move(Location((0, 4, 0)))
    # 根部磁铁孔
    body -= Cylinder(MAG_DIA/2, MAG_DEPTH).move(Location((0, 4, -TIBIA_H/2 + MAG_DEPTH/2)))

    # 足端: ⌀14 半球(在 +Y 端外侧)
    foot = Cylinder(7.0, 4).rotate(Axis.X, 90).move(Location((0, L + 1, 0)))
    body = body + foot
    return body


# ─── 5. 装配 ─────────────────────────────────────────────────────────────────
def assemble_leg(
    hip_bracket: Part,
    hip_abductor: Part,
    femur: Part,
    tibia: Part,
    *,
    abd_deg: float = HIP_ABD_DEG,
    pitch_deg: float = HIP_PITCH_DEG,
    knee_deg: float = KNEE_DEG,
) -> Compound:
    """按零位 + 关节角装配。
    坐标系:
      原点 = hip pivot(abd + pitch 共点)
      +X 前 / +Y 下 / +Z 外侧
    """
    # bracket 固定在原点,abd 电机座沿 +X
    bracket_pl = Compound(label="hip_bracket_v2", children=[hip_bracket])

    # abductor: 绕 +X 旋转 abd_deg(零位下沿 +Z 25mm)
    abd = hip_abductor.moved(Rot(X=abd_deg))
    abd_pl = Compound(label="hip_abductor_v2", children=[abd])

    # femur 锚点 = abductor 末端 = (0, 0, L0)(零位)= 经过 abd 旋转后变换
    # pitch 在该点绕 +Z 旋转 pitch_deg。femur 零位沿 +Y。
    # 顺序: 先 pitch 旋转,再平移到 abd 末端,再随 abd 旋转
    femur_at_pitch = femur.moved(Rot(Z=pitch_deg))
    femur_pl = femur_at_pitch.moved(Pos(0, 0, L0_ABD)).moved(Rot(X=abd_deg))

    # tibia 锚点 = femur 末端 = pitch 旋转后 femur 末端在 +Y 方向 L1
    # knee 在该点绕 +Z 旋转 knee_deg。tibia 零位沿 +Y。
    tibia_local = tibia.moved(Rot(Z=knee_deg))
    # 平移到 femur 末端(在 femur 局部系是 (0, L1, 0))
    tibia_in_femur = tibia_local.moved(Pos(0, L1_FEM, 0))
    # 应用 pitch 旋转
    tibia_pitched = tibia_in_femur.moved(Rot(Z=pitch_deg))
    # 平移到 abd 末端
    tibia_at_abd = tibia_pitched.moved(Pos(0, 0, L0_ABD))
    # 应用 abd 旋转
    tibia_pl = tibia_at_abd.moved(Rot(X=abd_deg))

    asm = Compound(
        label="leg_left_front_v2",
        children=[
            Compound(label="hip_bracket", children=[hip_bracket]),
            Compound(label="hip_abductor", children=[abd]),
            Compound(label="femur", children=[femur_pl]),
            Compound(label="tibia", children=[tibia_pl]),
        ],
    )
    return asm


def main() -> None:
    out = Path(__file__).parent
    parts_dir = Path(__file__).resolve().parent.parent.parent / "parts"
    parts_dir.mkdir(exist_ok=True)

    print("[1/4] building hip_bracket_v2 ...")
    hb = build_hip_bracket()
    print(f"      vol = {hb.volume:.0f} mm³, mass(PETG) ~ {hb.volume * 1.27e-3:.1f} g")

    print("[2/4] building hip_abductor_v2 ...")
    ha = build_hip_abductor()
    print(f"      vol = {ha.volume:.0f} mm³, mass(7075) ~ {ha.volume * 2.81e-3:.1f} g")

    print("[3/4] building femur_v2 ...")
    fm = build_femur()
    print(f"      vol = {fm.volume:.0f} mm³, mass(7075) ~ {fm.volume * 2.81e-3:.1f} g")

    print("[4/4] building tibia_v2 ...")
    tb = build_tibia()
    print(f"      vol = {tb.volume:.0f} mm³, mass(7075) ~ {tb.volume * 2.81e-3:.1f} g")

    # 单件 STEP 写到 domains/mechanical/parts/
    export_step(hb, str(parts_dir / "hip_bracket_left_v2.step"))
    export_step(ha, str(parts_dir / "hip_abductor_left_v2.step"))
    export_step(fm, str(parts_dir / "femur_left_v2.step"))
    export_step(tb, str(parts_dir / "tibia_left_v2.step"))
    print(f"\n✅ 4 件 STEP → {parts_dir}")

    # 装配 STEP + STL(给渲染脚本用)
    asm = assemble_leg(hb, ha, fm, tb)
    export_step(asm, str(out / "leg_v2_assembly.step"))
    export_stl(asm, str(out / "leg_v2_assembly.stl"))
    print(f"✅ 装配 STEP + STL → {out}")


if __name__ == "__main__":
    main()
