"""左前腿 v2 装配渲染 — 用 vtk offscreen 出 PNG。

输出 3 张视图:
  - leg_v2_iso.png   : 等距视图(略带俯视的右前 45°)
  - leg_v2_side.png  : 矢状面侧视(沿 +Z 看,XY 平面)
  - leg_v2_front.png : 冠状面前视(沿 +X 看,YZ 平面)
"""
from __future__ import annotations

import math
from pathlib import Path

import vtk

ROOT = Path(__file__).parent
PARTS_DIR = ROOT.parent.parent / "parts"

# 4 个零件 + 在装配中的位姿(必须与 build_leg_v2.py 的 assemble_leg 一致)
ABD_DEG = 0.0
PITCH_DEG = 0.0
KNEE_DEG = 60.0
L0 = 25.0
L1 = 80.0


def deg2rad(d):
    return d * math.pi / 180.0


def make_actor_from_step(step_path: Path, color, transform_seq) -> vtk.vtkActor:
    """从 STEP 加载并应用变换序列。
    transform_seq: list of ('R', axis, deg) | ('T', x, y, z),按 LIFT 顺序应用 = 列表里靠后的先施加(local 变换)。
    实际上我们按 列表顺序 直接 PostMultiply,等于 child→world。
    """
    # vtk 不直接读 STEP,所以走 STL 替身(每个零件单独导出 STL 给 vtk)
    stl_path = step_path.with_suffix(".stl")
    if not stl_path.exists():
        raise SystemExit(f"missing STL: {stl_path}")

    reader = vtk.vtkSTLReader()
    reader.SetFileName(str(stl_path))
    reader.Update()

    transform = vtk.vtkTransform()
    transform.PostMultiply()
    for op in transform_seq:
        if op[0] == "T":
            transform.Translate(op[1], op[2], op[3])
        elif op[0] == "R":
            axis, deg = op[1], op[2]
            if axis == "X":
                transform.RotateX(deg)
            elif axis == "Y":
                transform.RotateY(deg)
            elif axis == "Z":
                transform.RotateZ(deg)
        else:
            raise ValueError(op)

    tf = vtk.vtkTransformPolyDataFilter()
    tf.SetInputConnection(reader.GetOutputPort())
    tf.SetTransform(transform)
    tf.Update()

    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(tf.GetOutputPort())

    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(*color)
    actor.GetProperty().SetSpecular(0.3)
    actor.GetProperty().SetSpecularPower(20)
    actor.GetProperty().SetAmbient(0.25)
    actor.GetProperty().SetDiffuse(0.7)
    return actor


def export_part_stls():
    """每个零件单独导出 STL(build_leg_v2 只导出装配 STL,这里补单件)。"""
    import sys
    sys.path.insert(0, str(ROOT))
    from build_leg_v2 import (
        build_hip_bracket,
        build_hip_abductor,
        build_femur,
        build_tibia,
    )
    from build123d import export_stl

    parts = {
        "hip_bracket_left_v2": build_hip_bracket,
        "hip_abductor_left_v2": build_hip_abductor,
        "femur_left_v2": build_femur,
        "tibia_left_v2": build_tibia,
    }
    for name, fn in parts.items():
        stl_path = PARTS_DIR / f"{name}.stl"
        if stl_path.exists():
            continue
        print(f"  building STL: {name}")
        export_stl(fn(), str(stl_path))


def build_scene():
    """组合 4 个 actor 为一个左前腿装配。"""
    # 颜色(让每段可分辨)
    C_BRACKET = (0.65, 0.65, 0.70)   # 灰白(PETG)
    C_ABD = (0.90, 0.55, 0.20)       # 橙(7075-T6,abd 摆臂)
    C_FEM = (0.30, 0.55, 0.85)       # 蓝(7075-T6,大腿)
    C_TIB = (0.85, 0.30, 0.30)       # 红(7075-T6,小腿)

    actors = []

    # bracket: 固定在原点,无变换
    actors.append(make_actor_from_step(
        PARTS_DIR / "hip_bracket_left_v2.step",
        C_BRACKET,
        [],
    ))

    # abductor: 局部建模沿 +Z,装配时绕 +X 旋转 ABD_DEG
    actors.append(make_actor_from_step(
        PARTS_DIR / "hip_abductor_left_v2.step",
        C_ABD,
        [("R", "X", ABD_DEG)],
    ))

    # femur: 局部建模沿 +Y,装配=
    #   1) 绕 Z 旋转 pitch
    #   2) 平移到 abd 末端 (0,0,L0)
    #   3) 绕 X 旋转 abd
    actors.append(make_actor_from_step(
        PARTS_DIR / "femur_left_v2.step",
        C_FEM,
        [
            ("R", "Z", PITCH_DEG),
            ("T", 0, 0, L0),
            ("R", "X", ABD_DEG),
        ],
    ))

    # tibia:
    #   1) 绕 Z 旋转 knee(局部)
    #   2) 平移到 femur 末端 (0, L1, 0)
    #   3) 绕 Z 旋转 pitch(femur 系下的 pitch 旋转传递)
    #   4) 平移到 abd 末端 (0,0,L0)
    #   5) 绕 X 旋转 abd
    actors.append(make_actor_from_step(
        PARTS_DIR / "tibia_left_v2.step",
        C_TIB,
        [
            ("R", "Z", KNEE_DEG),
            ("T", 0, L1, 0),
            ("R", "Z", PITCH_DEG),
            ("T", 0, 0, L0),
            ("R", "X", ABD_DEG),
        ],
    ))

    return actors


def render_view(actors, out_png: Path, view: str):
    ren = vtk.vtkRenderer()
    ren.SetBackground(0.95, 0.96, 0.98)  # 浅灰白
    for a in actors:
        ren.AddActor(a)

    # 加坐标轴
    axes = vtk.vtkAxesActor()
    axes.SetTotalLength(30, 30, 30)
    axes.SetXAxisLabelText("X(forward)")
    axes.SetYAxisLabelText("Y(down)")
    axes.SetZAxisLabelText("Z(lateral)")
    for label in (axes.GetXAxisCaptionActor2D(),
                  axes.GetYAxisCaptionActor2D(),
                  axes.GetZAxisCaptionActor2D()):
        label.GetTextActor().SetTextScaleModeToNone()
        label.GetCaptionTextProperty().SetFontSize(14)
        label.GetCaptionTextProperty().SetColor(0.1, 0.1, 0.1)
        label.GetCaptionTextProperty().BoldOff()
        label.GetCaptionTextProperty().ShadowOff()
    axes_tf = vtk.vtkTransform()
    axes_tf.Translate(-40, -40, -40)
    axes.SetUserTransform(axes_tf)
    ren.AddActor(axes)

    # 灯光
    light = vtk.vtkLight()
    light.SetPosition(100, -120, 100)
    light.SetIntensity(0.9)
    ren.AddLight(light)
    light2 = vtk.vtkLight()
    light2.SetPosition(-80, -80, -80)
    light2.SetIntensity(0.5)
    ren.AddLight(light2)

    # 让 vtk 先自动框景,再做轻调整保留视角
    ren.ResetCamera()
    cam = ren.GetActiveCamera()
    focal = (15, 70, 12)
    cam.SetFocalPoint(*focal)
    if view == "iso":
        cam.SetPosition(220, -120, 280)
        cam.SetViewUp(0, -1, 0)
    elif view == "side":
        cam.SetPosition(15, 70, 480)
        cam.SetViewUp(0, -1, 0)
    elif view == "front":
        cam.SetPosition(480, 70, 12)
        cam.SetViewUp(0, -1, 0)
    else:
        raise ValueError(view)
    cam.SetViewAngle(30)
    ren.ResetCameraClippingRange()

    rw = vtk.vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.SetSize(1280, 960)
    rw.AddRenderer(ren)
    rw.Render()

    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(rw)
    w2i.Update()

    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(out_png))
    writer.SetInputConnection(w2i.GetOutputPort())
    writer.Write()
    print(f"  ✅ {out_png.name}")


def main():
    print("[1/2] exporting part STLs ...")
    export_part_stls()

    print("[2/2] rendering views ...")
    actors = build_scene()
    for view in ("iso", "side", "front"):
        # 每张图重建 actor,因为 vtk 不允许 actor 跨 renderer
        actors = build_scene()
        render_view(actors, ROOT / f"leg_v2_{view}.png", view)


if __name__ == "__main__":
    main()
