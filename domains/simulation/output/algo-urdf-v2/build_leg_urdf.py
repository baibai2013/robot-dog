#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LF-ALGO-2 — 左前腿 v2 单腿 URDF 生成器(3-DOF)

唯一真值来源:domains/mechanical/specs/leg-geometry.yaml v2.1(status: frozen)
本脚本把 spec 的连杆长度 / 关节轴 / clamp / 质量,确定性地转成
domains/simulation/models/leg_left_v2.urdf。

设计决策(均可追溯到 spec):
  坐标系(腿局部,沿用 spec):+X 前进 / +Y 重力向下 / +Z 右侧。
  link 帧约定:本文件让每个 link 帧与"腿坐标系"轴向对齐(不旋转),
    link 沿 +Y(向下)延伸。spec 的 com_offset 写在"link 本地系(+X=连杆方向)",
    因 zero 位 femur/tibia 都指向 +Y(竖直向下),故等价映射:
      femur com  [40,0,0](沿连杆) → [0, 40, 0] mm(本帧 +Y)
      tibia com  [35,0,0](沿连杆) → [0, 35, 0] mm
      abductor com[0,0,12](+Z)    → [0, 0, 12] mm(不变,本就沿 +Z)
    knee pivot   [80,0,0](沿 femur)→ [0, 80, 0] mm(femur 末端,向下 80)
  关节轴直接取 spec axis 字段:
      hip_abduction [1,0,0] / hip_pitch [0,0,1] / knee [0,0,1]
  关节限位取 spec joint_clamps 的 clamp_deg(已含 5° 安全余量),转弧度。

惯量:用 spec 给出的截面尺寸做长方体(box)近似。spec 的 mass 来自
  build123d 实体(可信),但未发布惯量张量;box 近似是 URDF baseline 的
  通行做法,精确张量待二轮从 STEP 用 build123d 的 Solid.matrix_of_inertia
  回填(见 README 的 refine 路径)。

单位:spec 用 mm/g/deg;URDF 用 m/kg/rad。
"""

import math
import os
from xml.sax.saxutils import escape  # noqa: F401  (预留)

# ── 路径 ────────────────────────────────────────────────────────────
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))  # robot-dog/
URDF_OUT = os.path.join(ROOT, "domains", "simulation", "models", "leg_left_v2.urdf")

D2R = math.pi / 180.0


def box_inertia(mass_kg, a, b, c):
    """实心长方体(沿本地 x/y/z 边长 a/b/c,单位 m)绕质心的惯量张量。"""
    ixx = mass_kg * (b * b + c * c) / 12.0
    iyy = mass_kg * (a * a + c * c) / 12.0
    izz = mass_kg * (a * a + b * b) / 12.0
    return ixx, iyy, izz


# ── 从 spec 摘取的参数(单位转换到 SI)──────────────────────────────
# 连杆(mass = wall_3mm 默认 baseline)
LINKS = {
    # name        mass_g  box 边长(mm) a,b,c   com(mm) x,y,z      颜色
    "hip_bracket": dict(mass_g=22, dims_mm=(30, 20, 30),  com_mm=(0, 0, 0),  rgba="0.5 0.5 0.5 1"),
    "hip_abductor":dict(mass_g=36, dims_mm=(20, 20, 25),  com_mm=(0, 0, 12), rgba="0.2 0.6 0.9 1"),
    # femur: 截面 25(x,前后)×18(z,侧向),沿 +Y 长 80
    "femur":       dict(mass_g=55, dims_mm=(25, 80, 18),  com_mm=(0, 40, 0), rgba="0.9 0.5 0.2 1"),
    # tibia: 截面 20(x)×15(z),沿 +Y 长 70
    "tibia":       dict(mass_g=37, dims_mm=(20, 70, 15),  com_mm=(0, 35, 0), rgba="0.1 0.1 0.1 1"),
}

# 关节:axis 直取 spec;origin 为子帧在父帧中的位置;limit 取 clamp_deg
# effort/velocity:BLDC FOC 直驱,型号未定(LF-HW-3 出),此处为占位估值,
# 待本 URDF 跑扭矩扫描 + 选型后回填(spec: "扭矩需求估值在 sim 后回填")。
EFFORT_NM = 3.0
VEL_RAD_S = 20.0
JOINTS = [
    dict(name="hip_abduction", parent="hip_bracket", child="hip_abductor",
         origin_mm=(0, 0, 0), axis=(1, 0, 0), clamp_deg=(-20, 20)),
    dict(name="hip_pitch",     parent="hip_abductor", child="femur",
         origin_mm=(0, 0, 0), axis=(0, 0, 1), clamp_deg=(-30, 30)),
    dict(name="knee",          parent="femur",        child="tibia",
         origin_mm=(0, 80, 0), axis=(0, 0, 1), clamp_deg=(5, 88)),
]


def link_xml(name, spec):
    m = spec["mass_g"] / 1000.0
    a, b, c = (d / 1000.0 for d in spec["dims_mm"])
    cx, cy, cz = (d / 1000.0 for d in spec["com_mm"])
    ixx, iyy, izz = box_inertia(m, a, b, c)
    return f"""  <link name="{name}">
    <inertial>
      <origin xyz="{cx:.6f} {cy:.6f} {cz:.6f}" rpy="0 0 0"/>
      <mass value="{m:.4f}"/>
      <inertia ixx="{ixx:.3e}" iyy="{iyy:.3e}" izz="{izz:.3e}" ixy="0" ixz="0" iyz="0"/>
    </inertial>
    <visual>
      <origin xyz="{cx:.6f} {cy:.6f} {cz:.6f}" rpy="0 0 0"/>
      <geometry><box size="{a:.4f} {b:.4f} {c:.4f}"/></geometry>
      <material name="{name}_mat"><color rgba="{spec['rgba']}"/></material>
    </visual>
    <collision>
      <origin xyz="{cx:.6f} {cy:.6f} {cz:.6f}" rpy="0 0 0"/>
      <geometry><box size="{a:.4f} {b:.4f} {c:.4f}"/></geometry>
    </collision>
  </link>
"""


def joint_xml(j):
    ox, oy, oz = (d / 1000.0 for d in j["origin_mm"])
    ax, ay, az = j["axis"]
    lo = j["clamp_deg"][0] * D2R
    hi = j["clamp_deg"][1] * D2R
    return f"""  <joint name="{j['name']}" type="revolute">
    <parent link="{j['parent']}"/>
    <child link="{j['child']}"/>
    <origin xyz="{ox:.6f} {oy:.6f} {oz:.6f}" rpy="0 0 0"/>
    <axis xyz="{ax} {ay} {az}"/>
    <limit lower="{lo:.5f}" upper="{hi:.5f}" effort="{EFFORT_NM}" velocity="{VEL_RAD_S}"/>
    <dynamics damping="0.05" friction="0.02"/>
  </joint>
"""


def build():
    parts = ['<?xml version="1.0"?>',
             '<robot name="leg_left_front_v2">',
             '',
             '  <!-- 生成自 build_leg_urdf.py;真值 = mechanical/specs/leg-geometry.yaml v2.1 -->',
             '  <!-- 坐标系:+X 前 / +Y 下 / +Z 右。link 帧腿坐标系对齐,沿 +Y 向下延伸。 -->',
             '']
    # base 固定锚(把 hip_bracket 钉到世界,单腿台架)
    parts.append('  <link name="world"/>')
    parts.append('  <joint name="fixed_to_world" type="fixed">')
    parts.append('    <parent link="world"/>')
    parts.append('    <child link="hip_bracket"/>')
    parts.append('    <origin xyz="0 0 0" rpy="0 0 0"/>')
    parts.append('  </joint>')
    parts.append('')
    for name, spec in LINKS.items():
        parts.append(link_xml(name, spec))
    for j in JOINTS:
        parts.append(joint_xml(j))
    parts.append('</robot>')
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    xml = build()
    os.makedirs(os.path.dirname(URDF_OUT), exist_ok=True)
    with open(URDF_OUT, "w") as f:
        f.write(xml)
    # stdlib 解析校验
    from xml.dom import minidom
    minidom.parseString(xml)
    print(f"✅ 已生成 {URDF_OUT}")
    print(f"   links={len(LINKS)} joints(revolute)={len(JOINTS)} + 1 fixed")
