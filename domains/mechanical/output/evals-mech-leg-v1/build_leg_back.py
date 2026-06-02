"""evals:mech-leg-v1 — 后腿 v1 STEP 模型导出

任务: 用 build123d 设计 4-DOF 后腿,腿长 250 mm,导出 leg_back.STEP,
      髋/膝/踝三个挂载点齐全。

注意: 这是 eval fixture 的合成任务,参数(腿长 250 / 4-DOF / 踝关节)
      与本项目真实左前腿生产 spec(leg-geometry.yaml v2.1 的 80+70=150,
      3-DOF 无踝)不同,产物不进 parts/ 主线,只在本 evals 目录内。

模型结构(矢状面投影,Y 轴方向):
    ●──── hip_mount     (M3 4 孔法兰)
    │ thigh L1 = 95 mm
    ●──── knee_mount    (M3 4 孔法兰)
    │ shank L2 = 95 mm
    ●──── ankle_mount   (M3 4 孔法兰)
    │ foot  L3 = 60 mm
    ●  足端
总长 = 95 + 95 + 60 = 250 mm
"""
from __future__ import annotations

import math
from pathlib import Path

from build123d import (
    Box,
    Compound,
    Cylinder,
    Location,
    Pos,
    Rot,
    export_step,
)


HERE = Path(__file__).resolve().parent

# ── 参数 ─────────────────────────────────────
L1_THIGH = 95.0
L2_SHANK = 95.0
L3_FOOT = 60.0
TOTAL_LEN = L1_THIGH + L2_SHANK + L3_FOOT  # 250

LINK_W = 18.0     # Z 向连杆宽
LINK_T = 12.0     # X 向连杆厚
JOINT_DIA = 22.0
JOINT_LEN = 18.0  # 沿 Z 向延伸

FLANGE_DIA = 26.0
FLANGE_T = 4.0
MOUNT_BCD = 16.0
MOUNT_HOLE_DIA = 3.2


def link_segment(length: float, y_origin: float):
    """连杆: Box,沿 +Y 延伸 length,中心在 y_origin + length/2。"""
    return Box(LINK_T, length, LINK_W).locate(Pos(0, y_origin + length / 2, 0))


def joint_module(y_center: float):
    """关节模组: 圆柱,轴沿 Z,中心在 (0, y_center, 0)。"""
    # 默认 Cylinder 轴沿 Z;不旋转就是绕 Z 旋转 — 这里我们要绕 Z 轴的关节,
    # 所以圆柱轴沿 Z 即可,不需要旋转
    return Cylinder(radius=JOINT_DIA / 2, height=JOINT_LEN).locate(Pos(0, y_center, 0))


def mount_flange(y_center: float):
    """挂载法兰: 圆柱 + 4× M3 通孔(BCD=16),轴沿 Z,中心在 (0, y_center, 0)。
    通孔贯穿法兰厚度。返回 (法兰本体, 4 个孔的 Compound)。"""
    body = Cylinder(radius=FLANGE_DIA / 2, height=FLANGE_T).locate(Pos(0, y_center, 0))
    holes = []
    for i in range(4):
        ang = math.radians(90 * i + 45)
        cx = (MOUNT_BCD / 2) * math.cos(ang)
        cy_offset_z = (MOUNT_BCD / 2) * math.sin(ang)
        # 孔轴沿 Z(法兰平面法向),贯穿法兰厚度
        h = Cylinder(
            radius=MOUNT_HOLE_DIA / 2,
            height=FLANGE_T * 1.5,
        ).locate(Pos(cx, y_center, cy_offset_z))
        holes.append(h)
    return body, holes


def build_rear_leg() -> Compound:
    """组装 4-DOF 后腿。返回一个 Compound,从 hip(y=0) 到足端(y=250)清晰对账。

    挂点位置(沿 +Y,每个法兰是 Z 轴向的薄圆盘,Y 方向无厚度叠加):
      hip_mount   y = 0     (4× M3 BCD=16, 圆盘外径 26)
      knee_mount  y = L1    (= 95)
      ankle_mount y = L1+L2 (= 190)
      足端        y = L1+L2+L3 = 250

    bbox Y 期望 = 250 mm(精确)。
    """
    bodies = []
    holes_all = []

    # 1) 髋挂载法兰 (y = 0) + 髋关节模组
    b, hs = mount_flange(0.0)
    bodies.append(b)
    holes_all.extend(hs)
    bodies.append(joint_module(0.0))

    # 2) thigh 连杆 (y = 0 → L1)
    bodies.append(link_segment(L1_THIGH, 0.0))

    # 3) 膝挂载法兰 + 关节模组 (y = L1)
    knee_y = L1_THIGH
    b, hs = mount_flange(knee_y)
    bodies.append(b)
    holes_all.extend(hs)
    bodies.append(joint_module(knee_y))

    # 4) shank 连杆 (y = L1 → L1+L2)
    bodies.append(link_segment(L2_SHANK, knee_y))

    # 5) 踝挂载法兰 + 关节模组 (y = L1+L2)
    ankle_y = L1_THIGH + L2_SHANK
    b, hs = mount_flange(ankle_y)
    bodies.append(b)
    holes_all.extend(hs)
    bodies.append(joint_module(ankle_y))

    # 6) foot 段 (y = L1+L2 → L1+L2+L3 = 250)
    bodies.append(link_segment(L3_FOOT, ankle_y))

    # 合并 + 减孔
    leg = bodies[0]
    for b in bodies[1:]:
        leg = leg + b
    for h in holes_all:
        leg = leg - h
    return leg


def main() -> None:
    print("build123d 后腿 v1 (eval mech-leg-v1)")
    print(f"  thigh L1 = {L1_THIGH} mm")
    print(f"  shank L2 = {L2_SHANK} mm")
    print(f"  foot  L3 = {L3_FOOT} mm")
    print(f"  total    = {TOTAL_LEN} mm")
    print("  4-DOF: hip_pitch + knee + ankle + abduction(整机挂底盘前实现)")

    leg = build_rear_leg()

    out = HERE / "leg_back.STEP"
    export_step(leg, str(out))
    print(f"  exported: {out}")

    bbox = leg.bounding_box()
    print(f"  bbox: {bbox.size.X:.1f} × {bbox.size.Y:.1f} × {bbox.size.Z:.1f} mm")


if __name__ == "__main__":
    main()
