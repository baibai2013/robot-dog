"""Programmatic URDF generator for the 2-DOF-per-leg quadruped (v1).

几何对齐 prd/leg-2dof-v1.md + firmware/algo/ik_2dof.py + mechanical/leg-topo-opt-v1:
- L1 (femur) = 80 mm, L2 (tibia) = 70 mm
- 整机 1.5 kg(同 v0 假设、leg-topo-opt-v1 载荷输入)

注:domains/mechanical/output/e2e-test-leg/SPEC-mini.md 写 L2=90 / m=1.2,
是早一天(5/20)的 e2e-test 单腿规格,与生产 PRD 不一致。本文件以
firmware/algo + leg-topo-opt-v1 为准。如要切到 SPEC-mini,改 L2 / 质量重跑。
"""

from __future__ import annotations

# meters
L1 = 0.080
L2 = 0.070
BODY_LEN = 0.20
BODY_WID = 0.10
BODY_HEIGHT = 0.05
# 1.5 kg 整机 = base 1.000 + 4 × (thigh 0.097 + shank 0.028)
# thigh = femur 0.042 + knee 舵机 0.055;shank = tibia 0.028
BODY_MASS = 1.000
THIGH_MASS = 0.097
SHANK_MASS = 0.028
HIP_OFFSET_X = 0.080  # half body length forward/back
HIP_OFFSET_Y = 0.060  # half body width plus servo standoff
HIP_OFFSET_Z = 0.0

# leg names: FL, FR, RL, RR
LEGS = [
    ("FL", +HIP_OFFSET_X, +HIP_OFFSET_Y),
    ("FR", +HIP_OFFSET_X, -HIP_OFFSET_Y),
    ("RL", -HIP_OFFSET_X, +HIP_OFFSET_Y),
    ("RR", -HIP_OFFSET_X, -HIP_OFFSET_Y),
]


def _box_inertia(mass: float, lx: float, ly: float, lz: float) -> tuple[float, float, float]:
    ixx = mass * (ly**2 + lz**2) / 12.0
    iyy = mass * (lx**2 + lz**2) / 12.0
    izz = mass * (lx**2 + ly**2) / 12.0
    return ixx, iyy, izz


def build_urdf() -> str:
    parts: list[str] = ['<?xml version="1.0"?>', '<robot name="quadruped_2dof">']

    # base
    bxx, byy, bzz = _box_inertia(BODY_MASS, BODY_LEN, BODY_WID, BODY_HEIGHT)
    parts.append(
        f"""
  <link name="base_link">
    <inertial>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <mass value="{BODY_MASS}"/>
      <inertia ixx="{bxx}" iyy="{byy}" izz="{bzz}" ixy="0" ixz="0" iyz="0"/>
    </inertial>
    <visual>
      <geometry><box size="{BODY_LEN} {BODY_WID} {BODY_HEIGHT}"/></geometry>
      <material name="grey"><color rgba="0.5 0.5 0.5 1"/></material>
    </visual>
    <collision>
      <geometry><box size="{BODY_LEN} {BODY_WID} {BODY_HEIGHT}"/></geometry>
    </collision>
  </link>
"""
    )

    for name, ox, oy in LEGS:
        # thigh: extends from hip joint downward by L1, treated as box
        txx, tyy, tzz = _box_inertia(THIGH_MASS, 0.02, 0.02, L1)
        sxx, syy, szz = _box_inertia(SHANK_MASS, 0.015, 0.015, L2)

        thigh = f"thigh_{name}"
        shank = f"shank_{name}"
        hip_j = f"hip_{name}"
        knee_j = f"knee_{name}"

        parts.append(
            f"""
  <link name="{thigh}">
    <inertial>
      <origin xyz="0 0 -{L1/2:.4f}" rpy="0 0 0"/>
      <mass value="{THIGH_MASS}"/>
      <inertia ixx="{txx}" iyy="{tyy}" izz="{tzz}" ixy="0" ixz="0" iyz="0"/>
    </inertial>
    <visual>
      <origin xyz="0 0 -{L1/2:.4f}" rpy="0 0 0"/>
      <geometry><box size="0.020 0.020 {L1:.4f}"/></geometry>
      <material name="orange"><color rgba="0.9 0.5 0.2 1"/></material>
    </visual>
    <collision>
      <origin xyz="0 0 -{L1/2:.4f}" rpy="0 0 0"/>
      <geometry><box size="0.020 0.020 {L1:.4f}"/></geometry>
    </collision>
  </link>

  <link name="{shank}">
    <inertial>
      <origin xyz="0 0 -{L2/2:.4f}" rpy="0 0 0"/>
      <mass value="{SHANK_MASS}"/>
      <inertia ixx="{sxx}" iyy="{syy}" izz="{szz}" ixy="0" ixz="0" iyz="0"/>
    </inertial>
    <visual>
      <origin xyz="0 0 -{L2/2:.4f}" rpy="0 0 0"/>
      <geometry><box size="0.015 0.015 {L2:.4f}"/></geometry>
      <material name="black"><color rgba="0.1 0.1 0.1 1"/></material>
    </visual>
    <collision>
      <origin xyz="0 0 -{L2/2:.4f}" rpy="0 0 0"/>
      <geometry><box size="0.015 0.015 {L2:.4f}"/></geometry>
    </collision>
  </link>

  <joint name="{hip_j}" type="revolute">
    <parent link="base_link"/>
    <child link="{thigh}"/>
    <origin xyz="{ox:.4f} {oy:.4f} {-BODY_HEIGHT/2:.4f}" rpy="0 0 0"/>
    <axis xyz="0 -1 0"/>
    <limit lower="-0.7854" upper="0.7854" effort="1.5" velocity="6.0"/>
    <dynamics damping="0.02" friction="0.02"/>
  </joint>

  <joint name="{knee_j}" type="revolute">
    <parent link="{thigh}"/>
    <child link="{shank}"/>
    <origin xyz="0 0 -{L1:.4f}" rpy="0 0 0"/>
    <axis xyz="0 -1 0"/>
    <limit lower="-0.1" upper="1.7" effort="1.5" velocity="6.0"/>
    <dynamics damping="0.02" friction="0.02"/>
  </joint>
"""
        )

    parts.append("</robot>")
    return "\n".join(parts)


def write_urdf(path: str) -> None:
    with open(path, "w") as f:
        f.write(build_urdf())


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "quadruped_2dof.urdf"
    write_urdf(out)
    print(f"wrote {out}")
