"""LF-MECH-7 Layer B — 7-view 渲染装配体到 screenshots/。

使用 vtk offscreen 渲染,7 张:front / back / left / right / top / bottom / iso。
坐标系:X=forward,Y=down(重力),Z=lateral。
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import vtk

THIS = Path(__file__).resolve().parent
ASM_DIR = THIS.parent.parent / "LF-MECH-asm-preview"
PARTS_DIR = THIS.parent.parent.parent / "parts"
OUT_DIR = THIS / "screenshots"
OUT_DIR.mkdir(parents=True, exist_ok=True)

ABD_DEG = 0.0
PITCH_DEG = 0.0
KNEE_DEG = 60.0
L0 = 25.0
L1 = 80.0


def make_actor(stl_path: Path, color, transform_seq):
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


def build_scene():
    C_BRACKET = (0.65, 0.65, 0.70)
    C_ABD = (0.90, 0.55, 0.20)
    C_FEM = (0.30, 0.55, 0.85)
    C_TIB = (0.85, 0.30, 0.30)

    actors = []
    actors.append(make_actor(
        PARTS_DIR / "hip_bracket_left_v2.stl",
        C_BRACKET, [],
    ))
    actors.append(make_actor(
        PARTS_DIR / "hip_abductor_left_v2.stl",
        C_ABD, [("R", "X", ABD_DEG)],
    ))
    actors.append(make_actor(
        PARTS_DIR / "femur_left_v2.stl",
        C_FEM,
        [("R", "Z", PITCH_DEG), ("T", 0, 0, L0), ("R", "X", ABD_DEG)],
    ))
    actors.append(make_actor(
        PARTS_DIR / "tibia_left_v2.stl",
        C_TIB,
        [("R", "Z", KNEE_DEG), ("T", 0, L1, 0), ("R", "Z", PITCH_DEG),
         ("T", 0, 0, L0), ("R", "X", ABD_DEG)],
    ))
    return actors


VIEWS = {
    "front":  {"pos": (500, 60, 0),    "up": (0, -1, 0)},
    "back":   {"pos": (-500, 60, 0),   "up": (0, -1, 0)},
    "left":   {"pos": (0, 60, -500),   "up": (0, -1, 0)},
    "right":  {"pos": (0, 60, 500),    "up": (0, -1, 0)},
    "top":    {"pos": (0, -500, 0),    "up": (1, 0, 0)},
    "bottom": {"pos": (0, 500, 0),     "up": (1, 0, 0)},
    "iso":    {"pos": (300, -180, 320),"up": (0, -1, 0)},
}


def render_view(view: str, out_png: Path):
    actors = build_scene()
    ren = vtk.vtkRenderer()
    ren.SetBackground(0.95, 0.96, 0.98)
    for a in actors:
        ren.AddActor(a)

    axes = vtk.vtkAxesActor()
    axes.SetTotalLength(30, 30, 30)
    axes.SetXAxisLabelText("X(forward)")
    axes.SetYAxisLabelText("Y(down)")
    axes.SetZAxisLabelText("Z(lateral)")
    for cap in (axes.GetXAxisCaptionActor2D(),
                axes.GetYAxisCaptionActor2D(),
                axes.GetZAxisCaptionActor2D()):
        cap.GetTextActor().SetTextScaleModeToNone()
        cap.GetCaptionTextProperty().SetFontSize(12)
        cap.GetCaptionTextProperty().SetColor(0.1, 0.1, 0.1)
        cap.GetCaptionTextProperty().BoldOff()
        cap.GetCaptionTextProperty().ShadowOff()
    axes_tf = vtk.vtkTransform()
    axes_tf.Translate(-50, -40, -50)
    axes.SetUserTransform(axes_tf)
    ren.AddActor(axes)

    light = vtk.vtkLight()
    light.SetPosition(200, -200, 200)
    light.SetIntensity(0.9)
    ren.AddLight(light)
    light2 = vtk.vtkLight()
    light2.SetPosition(-150, 150, -150)
    light2.SetIntensity(0.4)
    ren.AddLight(light2)

    ren.ResetCamera()
    cam = ren.GetActiveCamera()
    cam.SetFocalPoint(0, 60, 0)
    v = VIEWS[view]
    cam.SetPosition(*v["pos"])
    cam.SetViewUp(*v["up"])
    cam.SetViewAngle(28)
    ren.ResetCameraClippingRange()

    title = vtk.vtkTextActor()
    title.SetInput(f"leg_v2 {view.upper()}")
    title.GetTextProperty().SetFontSize(22)
    title.GetTextProperty().SetColor(0.1, 0.1, 0.1)
    title.GetTextProperty().BoldOn()
    title.SetPosition(20, 20)
    ren.AddActor2D(title)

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
    print(f"[render-7view] PARTS={PARTS_DIR}")
    print(f"[render-7view] OUT  ={OUT_DIR}")
    for view in VIEWS:
        render_view(view, OUT_DIR / f"leg_v2_{view}.png")
    print(f"\n7 views written to {OUT_DIR}")


if __name__ == "__main__":
    main()
