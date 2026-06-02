"""LF-MECH-v3 — 工业级左前腿建模(曲面 + Loft + Spline + Fillet)。

替换 v2 纯 Box+Cylinder 几何体演示。改造目标:
  1. 三关节 instance Φ45×45 QDD 模组(宇树 A1 / Mini Cheetah 风格的圆筒模组)
  2. hip_bracket:flange + 弧形过渡到 abduction stator 座
  3. hip_abductor:loft 椭圆腰身 25 mm 臂(abduction→pitch)
  4. femur:loft + 中段收腰 + 倒圆,80 mm
  5. tibia:loft 收尖 + 足端弧 + 倒圆,70 mm

输出:
  parts/*_v3.step  +  parts/*_v3.stl
  output/LF-MECH-v3/leg_assembly_v3.step  +  leg_assembly_v3.stl
"""
from __future__ import annotations

import math
from pathlib import Path

from build123d import (
    Align,
    Axis,
    Box,
    BuildLine,
    BuildPart,
    BuildSketch,
    Circle,
    Compound,
    Cylinder,
    Ellipse,
    Hole,
    Location,
    Mode,
    Part,
    Plane,
    Polyline,
    Pos,
    RegularPolygon,
    Rot,
    Solid,
    Spline,
    Vector,
    add,
    chamfer,
    export_step,
    export_stl,
    fillet,
    loft,
    make_face,
    make_hull,
    offset,
    revolve,
    sweep,
)

ROOT = Path(__file__).parent
PARTS_DIR = ROOT.parent.parent / "parts"
PARTS_DIR.mkdir(parents=True, exist_ok=True)

# ── QDD 模组(parts-lib qdd_module_proxy 等价尺寸)──────────────────
QDD_OUTER_R = 22.5     # Φ45 外径
QDD_MOTOR_R = 20.0     # Φ40 定子外
QDD_HARMONIC_R = 18.0  # Φ36 谐波区
QDD_FLANGE_R = 20.0
QDD_ENCODER_R = 15.0
ENC_H = 8.0
STA_H = 10.0
HAR_H = 20.0
FLG_H = 6.0
QDD_TOTAL_H = ENC_H + STA_H + HAR_H + FLG_H  # 44

# ── link 几何参数 ─────────────────────────────────────────────────
L0 = 25.0   # abductor 臂长(abduction → pitch)
L1 = 80.0   # femur (pitch → knee)
L2 = 70.0   # tibia (knee → foot)

# 共同界面:link 端头通过 Φ40 圆盘座和 QDD flange 对接
HUB_R = QDD_FLANGE_R         # 20 mm
HUB_H = 4.0                   # 端头法兰盘厚
SHAFT_BORE = 6.0 / 2          # 中心轴孔 Φ6


# ─── 工具:四角圆角矩形(用于 link 截面)────────────────────────
def rounded_rect_face(w: float, h: float, r: float) -> Solid:
    """Sketch a rounded rect 面,r 是四角倒圆半径。"""
    with BuildSketch() as s:
        from build123d import RectangleRounded
        RectangleRounded(width=w, height=h, radius=r)
    return s.sketch


def ellipse_face(rx: float, ry: float) -> Solid:
    """椭圆截面。"""
    with BuildSketch() as s:
        Ellipse(x_radius=rx, y_radius=ry)
    return s.sketch


# ─── QDD 模组(简化为 4 段堆叠圆筒 + 倒角)────────────────────────
def build_qdd_module() -> Part:
    """Φ45 × 45 堆叠圆筒模组,带阶梯倒角。

    z=0  encoder cover      Φ30 × 8
    z=8  motor stator        Φ40 × 10
    z=18 harmonic + housing  Φ45 × 20  (外壳贴外径)
    z=38 output flange       Φ40 × 6
    """
    with BuildPart() as bp:
        Cylinder(
            radius=QDD_ENCODER_R, height=ENC_H,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
        with BuildPart(Location((0, 0, ENC_H))) as _:
            Cylinder(
                radius=QDD_MOTOR_R, height=STA_H,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
        # 把上面这段加进主 part
    # 简洁做法:重做一次完整 BuildPart 用 add 累加
    with BuildPart() as full:
        Cylinder(QDD_ENCODER_R, ENC_H,
                 align=(Align.CENTER, Align.CENTER, Align.MIN))
        with BuildPart(Location((0, 0, ENC_H)), mode=Mode.ADD):
            Cylinder(QDD_MOTOR_R, STA_H,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
        with BuildPart(Location((0, 0, ENC_H + STA_H)), mode=Mode.ADD):
            Cylinder(QDD_OUTER_R, HAR_H,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
        with BuildPart(Location((0, 0, ENC_H + STA_H + HAR_H)), mode=Mode.ADD):
            Cylinder(QDD_FLANGE_R, FLG_H,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
        # 阶梯倒角:每个段间 0.5 mm 小倒角凸显加工感
        edges = full.edges().filter_by(Axis.Z, reverse=True)  # 水平圆环边
        try:
            chamfer(edges, length=0.4)
        except Exception:
            pass
    return full.part


# ─── hip_bracket:底盘法兰 → abduction stator 座 ───────────────────
def build_hip_bracket() -> Part:
    """U 形托架:左侧法兰盘贴底盘,右侧弧形抱住 abduction motor 后端(encoder cover 一侧)。

    布局(自身坐标):
      origin = abduction 旋转中心
      +X 前进  +Y 下  +Z 右(abduction stator 沿 +Z 安装,encoder 在 -Z 端)
      bracket 抱住 motor 在 z<0 区域(即 encoder + stator 段),flange 在 z=-44 处贴底盘
    """
    flange_w, flange_h, flange_t = 70.0, 50.0, 6.0
    hub_r_outer = QDD_OUTER_R + 4.0   # 26.5 mm
    hub_r_inner = QDD_OUTER_R + 0.2   # 紧配
    bridge_len = 32.0                  # 法兰到 hub 的桥接长度

    with BuildPart() as bp:
        # 1) 法兰(贴底盘)— 圆角矩形板
        with BuildPart(Location((0, 0, -bridge_len - flange_t / 2))):
            with BuildSketch(Plane.XY):
                from build123d import RectangleRounded
                RectangleRounded(flange_w, flange_h, 8.0)
            from build123d import extrude
            extrude(amount=flange_t / 2, both=True)

        # 2) hub:抱 motor 的圆筒外壳(同心,Z 轴向)
        with BuildPart(mode=Mode.ADD):
            Cylinder(
                hub_r_outer, QDD_TOTAL_H * 0.55,  # 抱 encoder+stator 段
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
        # 减掉内孔(让 motor 滑入)
        with BuildPart(mode=Mode.SUBTRACT):
            Cylinder(
                hub_r_inner, QDD_TOTAL_H * 0.55 + 1,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )

        # 3) 桥接:用 Loft 连法兰背面到 hub 背面,做出弧形过渡
        # 法兰背面在 z=-bridge_len,hub 背面 z=0
        with BuildSketch(Plane.XY.offset(-bridge_len)) as s_flange:
            from build123d import RectangleRounded
            RectangleRounded(54, 36, 6)
        with BuildSketch(Plane.XY.offset(-3)) as s_hub:
            Circle(hub_r_outer)
        loft([s_flange.sketch, s_hub.sketch])

        # 4) 中央减重通孔(在桥接段沿 X 方向掏椭圆窗)
        with BuildPart(Location((0, 0, -bridge_len * 0.55)),
                       mode=Mode.SUBTRACT):
            with BuildSketch(Plane.XZ):
                Ellipse(x_radius=14, y_radius=8)
            from build123d import extrude
            extrude(amount=40, both=True)

        # 5) 整体倒圆 — 大圆角让外形柔和
        try:
            edges_to_round = bp.edges().filter_by(Axis.Z).group_by(Axis.Z)[0]
        except Exception:
            edges_to_round = bp.edges()
        try:
            fillet(bp.edges() - bp.edges().filter_by(Axis.Z), radius=1.5)
        except Exception:
            pass

    return bp.part


# ─── hip_abductor:abduction → pitch,L0=25 弧形臂 ────────────────
def build_hip_abductor() -> Part:
    """abduction flange(z=0)→ pitch flange(z=L0=25),中段椭圆收腰。

    自身坐标:abductor 臂沿 +Z 出,两端各一个 hub 圆盘(对接 QDD flange)。
    + Z 方向:abduction → pitch
    """
    z0 = 0.0
    z_mid_lo = 5.0
    z_mid_hi = L0 - 5.0
    z1 = L0

    with BuildPart() as bp:
        # 端头法兰盘 1 (abduction 端)
        with BuildSketch(Plane.XY.offset(z0)) as s0:
            Circle(HUB_R)
        # 入口段(把法兰拉出 4mm 厚)
        with BuildSketch(Plane.XY.offset(z_mid_lo)) as s_lo:
            # 椭圆腰身 - 沿 X(前后)厚 14,沿 Y(上下)瘦 9
            Ellipse(x_radius=14, y_radius=9)
        with BuildSketch(Plane.XY.offset(L0 / 2)) as s_mid:
            Ellipse(x_radius=11, y_radius=7)
        with BuildSketch(Plane.XY.offset(z_mid_hi)) as s_hi:
            Ellipse(x_radius=14, y_radius=9)
        with BuildSketch(Plane.XY.offset(z1)) as s1:
            Circle(HUB_R)
        loft([s0.sketch, s_lo.sketch, s_mid.sketch, s_hi.sketch, s1.sketch])

        # AS5047P 磁铁压入孔(abduction 端中心 ⌀6 H7 深 2.5)
        with BuildPart(Location((0, 0, z0)), mode=Mode.SUBTRACT):
            Cylinder(3.0, 2.5,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))

        # pitch 端中心轴孔(Φ6 贯穿 4mm 法兰)
        with BuildPart(Location((0, 0, z1 - 2)), mode=Mode.SUBTRACT):
            Cylinder(3.0, 4.0,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 减重:两端法兰盘上对称三孔阵
        for end_z in (z0 + 0.001, z1 - 4):
            for ang in (60, 180, 300):
                rad = math.radians(ang)
                cx, cy = 13 * math.cos(rad), 13 * math.sin(rad)
                with BuildPart(Location((cx, cy, end_z)),
                               mode=Mode.SUBTRACT):
                    Cylinder(2.0, 4.5,
                             align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 整体大倒圆
        try:
            fillet(bp.edges().filter_by(Axis.Z, reverse=True), radius=0.6)
        except Exception:
            pass
    return bp.part


# ─── femur:pitch → knee,L1=80,Mini Cheetah 风弧形大腿 ──────────
def build_femur() -> Part:
    """pitch flange(x=0)→ knee flange(x=L1=80)。

    自身坐标:femur 沿 +X 出,两端各一个 Φ40 hub。
    中段做 Spline 轮廓的"骨头形"收腰。
    """
    # link 沿 +X 方向布置;截面在 YZ 平面
    # 用 Loft 多截面:每个 sketch 在 YZ 平面 + offset 到 +X
    sections = []
    # 端头(hub,圆形)
    sections.append((0.0, "circle", HUB_R, HUB_R))
    # 入口短段
    sections.append((HUB_H, "ellipse", 16.0, 11.0))
    # 主梁中前段 — 竖直方向(Y/Z)厚一点,前后(其实是 Y/Z 平面)
    sections.append((L1 * 0.20, "ellipse", 14.0, 18.0))   # 高 18 厚 14
    # 中段收腰
    sections.append((L1 * 0.45, "ellipse", 11.0, 16.0))
    sections.append((L1 * 0.55, "ellipse", 11.0, 16.0))
    # 出口扩张
    sections.append((L1 * 0.80, "ellipse", 14.0, 18.0))
    sections.append((L1 - HUB_H, "ellipse", 16.0, 11.0))
    sections.append((L1, "circle", HUB_R, HUB_R))

    with BuildPart() as bp:
        sk_list = []
        for x, kind, a, b in sections:
            plane = Plane(origin=(x, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
            with BuildSketch(plane) as sk:
                if kind == "circle":
                    Circle(a)
                else:
                    Ellipse(x_radius=a, y_radius=b)
            sk_list.append(sk.sketch)
        loft(sk_list)

        # AS5047P 磁铁孔(hip 端)
        with BuildPart(
                Location((0.001, 0, 0), (0, 90, 0)),  # 法向沿 +X
                mode=Mode.SUBTRACT):
            Cylinder(3.0, 2.5,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
        # knee 端中心轴孔
        with BuildPart(
                Location((L1 - 2, 0, 0), (0, 90, 0)),
                mode=Mode.SUBTRACT):
            Cylinder(3.0, 4.0,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 减重侧窗 — 两侧 ±Y 各一个长椭圆穿透孔
        for sign in (+1, -1):
            with BuildPart(
                    Location((L1 / 2, sign * 0, 0), (90, 0, 0)),
                    mode=Mode.SUBTRACT):
                with BuildSketch(Plane.XY):
                    Ellipse(x_radius=22, y_radius=5)
                from build123d import extrude
                extrude(amount=12, both=True)

        # 大倒圆
        try:
            fillet(bp.edges().filter_by(Axis.X, reverse=True), radius=0.8)
        except Exception:
            pass
    return bp.part


# ─── tibia:knee → foot,L2=70,锥形收尖 + 足端弧 ─────────────────
def build_tibia() -> Part:
    """knee flange(x=0)→ foot tip(x=L2=70)。

    自身坐标:tibia 沿 +X 出。
    knee 端 Φ40 hub,foot 端收成 Φ12 弧形足。
    """
    sections = [
        (0.0,        "circle", HUB_R, HUB_R),
        (HUB_H,      "ellipse", 14.0, 9.0),
        (L2 * 0.20,  "ellipse", 13.0, 16.0),
        (L2 * 0.45,  "ellipse", 10.0, 14.0),
        (L2 * 0.70,  "ellipse",  8.0, 11.0),
        (L2 * 0.88,  "ellipse",  7.0,  9.0),
        (L2,         "circle",   6.0,  6.0),  # 足端球冠基底
    ]

    with BuildPart() as bp:
        sk_list = []
        for x, kind, a, b in sections:
            plane = Plane(origin=(x, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
            with BuildSketch(plane) as sk:
                if kind == "circle":
                    Circle(a)
                else:
                    Ellipse(x_radius=a, y_radius=b)
            sk_list.append(sk.sketch)
        loft(sk_list)

        # 足端球冠
        with BuildPart(Location((L2, 0, 0)), mode=Mode.ADD):
            from build123d import Sphere
            Sphere(8.0)

        # AS5047P 磁铁孔(knee 端)
        with BuildPart(
                Location((0.001, 0, 0), (0, 90, 0)),
                mode=Mode.SUBTRACT):
            Cylinder(3.0, 2.5,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 减重 2 个侧窗
        for x_c in (L2 * 0.30, L2 * 0.55):
            with BuildPart(Location((x_c, 0, 0), (90, 0, 0)),
                           mode=Mode.SUBTRACT):
                with BuildSketch(Plane.XY):
                    Ellipse(x_radius=8, y_radius=4)
                from build123d import extrude
                extrude(amount=10, both=True)

        try:
            fillet(bp.edges().filter_by(Axis.X, reverse=True), radius=0.6)
        except Exception:
            pass
    return bp.part


# ─── 装配 ────────────────────────────────────────────────────────
def _copy_part(p):
    import copy
    return copy.copy(p)


def assemble_leg(parts: dict) -> Compound:
    """根据 spec 坐标系把零件摆到一起。

    leg 坐标系:原点在 hip 旋转中心,+X 前进,+Y 下,+Z 右(右手系)。
    姿态:abd=0,pitch=0,knee=60(典型站立)
    """
    ABD_DEG = 0.0
    PITCH_DEG = 0.0
    KNEE_DEG = 60.0

    placed = []

    # bracket:固定到机身,bracket 自坐标 Z 轴 = abduction 旋转轴 = leg +X
    # 把 bracket 的 +Z 旋到 leg +X
    bracket_loc = Location((0, 0, 0)) * Rot(0, 90, 0)
    placed.append((_copy_part(parts["hip_bracket"]).locate(bracket_loc), "lightslategray"))

    # abduction QDD:坐在 bracket hub 内,沿 +X 安装
    abd_qdd_loc = Location((0, 0, 0)) * Rot(0, 90, 0) * Pos(0, 0, 0)
    placed.append((_copy_part(parts["qdd"]).locate(abd_qdd_loc), "darkorange"))

    # abductor 臂:输出端(QDD output_flange,z=44)到 leg +X 方向,
    # abductor 自坐标 +Z = leg +X 旋转方向 + abduction 角度后的方向
    # 先把 abductor 的 +Z 旋到 leg +X,再绕 leg +X 旋转 ABD_DEG
    abd_arm_base = Location((QDD_TOTAL_H, 0, 0)) * Rot(0, 90, 0)
    abd_arm_rot = Rot(ABD_DEG, 0, 0)  # 绕 leg +X
    abd_arm_loc = abd_arm_rot * abd_arm_base
    placed.append((_copy_part(parts["hip_abductor"]).locate(abd_arm_loc), "steelblue"))

    # abductor 末端在 leg 坐标的位置(abduction 旋转后 +Z 偏移 L0)
    # leg 系下 abductor end = (QDD_TOTAL_H + L0) along +X 方向 ?
    # 不,abductor 自身 +Z 经过两次旋转后:
    #   1) Rot(0,90,0):+Z → +X
    #   2) Rot(ABD_DEG,0,0)绕 +X:不影响 +X 分量
    # 所以 end 沿 +X 距离 L0 = 25,但在 abduction 后的 YZ 上有偏移
    abd_rad = math.radians(ABD_DEG)
    end_x_after_abd = QDD_TOTAL_H + L0
    end_y = 0  # ABD=0 时
    end_z = 0  # ABD=0 时

    # pitch QDD:坐在 abductor pitch 端(自坐标 +Z = L0),其轴必须是 leg +Z(侧向)
    # 因此 pitch QDD 自身 +Z 旋到 leg +Z
    pitch_qdd_loc = Location((end_x_after_abd, end_y, end_z))
    placed.append((_copy_part(parts["qdd"]).locate(pitch_qdd_loc), "darkorange"))

    # femur:从 pitch 输出旋转,自身 +X 在 leg +Y(竖直向下,中位)
    # spec 写 motor 0° = femur 沿 +Y 竖直向下
    # femur 自坐标 +X = leg +Y(竖直向下)
    # 旋转链:Rot(0,0,90) 让 +X→+Y 没错... let's place 端在 pitch QDD 的 flange 顶部
    pitch_flange_top_x = end_x_after_abd
    pitch_flange_top_z = QDD_TOTAL_H  # pitch QDD 沿 +Z 向 leg +Z 安装
    # 但 QDD 占 +Z 方向 44mm,pitch 旋转中心在 motor 中段
    # 简化:femur 起点 = pitch 旋转中心
    femur_origin = (end_x_after_abd, 0, 0)
    # femur 自身 +X 旋到 leg +Y(向下)
    # Rot(0,0,90) 把自身 +X → leg +Y(因为 z 轴旋转 90°)
    femur_loc = Location(femur_origin) * Rot(0, 0, 90 + (-PITCH_DEG))
    placed.append((_copy_part(parts["femur"]).locate(femur_loc), "navy"))

    # knee QDD 在 femur 末端
    # femur 末端在 leg 系: 沿 leg +Y 方向 L1
    pitch_rad = math.radians(PITCH_DEG)
    knee_x = end_x_after_abd - L1 * math.sin(pitch_rad)
    knee_y = L1 * math.cos(pitch_rad)
    knee_z = end_z
    # knee QDD 沿 leg +Z 方向(与 pitch 同轴向)
    knee_qdd_loc = Location((knee_x, knee_y, knee_z))
    placed.append((_copy_part(parts["qdd"]).locate(knee_qdd_loc), "darkorange"))

    # tibia:knee 折叠 KNEE_DEG
    # tibia 自身 +X 在 leg 系 = pitch 方向再旋 -KNEE_DEG(膝盖向前突 = -X 反侧折叠)
    tibia_total_angle = 90 + (-PITCH_DEG) - KNEE_DEG  # 在绕 +Z 旋转的角度
    tibia_loc = Location((knee_x, knee_y, knee_z)) * Rot(0, 0, tibia_total_angle)
    placed.append((_copy_part(parts["tibia"]).locate(tibia_loc), "firebrick"))

    return Compound(label="leg_v3",
                    children=[p for p, _ in placed]), placed


# ─── 主流程 ──────────────────────────────────────────────────────
def main():
    print("== building parts ==")
    parts = {
        "qdd":          build_qdd_module(),
        "hip_bracket":  build_hip_bracket(),
        "hip_abductor": build_hip_abductor(),
        "femur":        build_femur(),
        "tibia":        build_tibia(),
    }
    for k, p in parts.items():
        print(f"  {k:14s} bbox={p.bounding_box().size!r}")

    # 单件导出
    name_map = {
        "hip_bracket":  "hip_bracket_left_v3",
        "hip_abductor": "hip_abductor_left_v3",
        "femur":        "femur_left_v3",
        "tibia":        "tibia_left_v3",
        "qdd":          "qdd_module_v3",
    }
    for k, slug in name_map.items():
        step = PARTS_DIR / f"{slug}.step"
        stl  = PARTS_DIR / f"{slug}.stl"
        export_step(parts[k], str(step))
        export_stl(parts[k], str(stl))
        print(f"  → {slug}.step / .stl")

    # 装配
    print("\n== assembling ==")
    asm, placed = assemble_leg(parts)
    asm_step = ROOT / "leg_assembly_v3.step"
    asm_stl  = ROOT / "leg_assembly_v3.stl"
    export_step(asm, str(asm_step))
    export_stl(asm, str(asm_stl))
    print(f"  → {asm_step.name} / .stl")

    # 导出每个被定位过的零件的 STL(单独 STL,带在装配中的位姿)
    asm_dir = ROOT / "asm_parts"
    asm_dir.mkdir(exist_ok=True)
    for i, (p, color) in enumerate(placed):
        slug = f"asm_{i:02d}"
        export_stl(p, str(asm_dir / f"{slug}.stl"))

    # 写 placed 元数据(渲染用)
    import json
    meta = []
    for i, (p, color) in enumerate(placed):
        meta.append({"slug": f"asm_{i:02d}", "color": color})
    (ROOT / "placed.json").write_text(json.dumps(meta, indent=2))

    print("\n✅ build_legparts_v3 done")


if __name__ == "__main__":
    main()
