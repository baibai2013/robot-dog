"""LF-MECH-v3 — VTK offscreen 渲 4 视图 PNG。

输入:asm_parts/asm_NN.stl (已带装配位姿) + placed.json(颜色)
输出:views/iso.png / side.png / front.png / top.png  1600×1200
"""
from __future__ import annotations

import json
from pathlib import Path

import vtk

ROOT = Path(__file__).parent
ASM_DIR = ROOT / "asm_parts"
OUT_DIR = ROOT / "views"
OUT_DIR.mkdir(exist_ok=True)

W, H = 1600, 1200

# 颜色名 → RGB
NAMED = vtk.vtkNamedColors()


def load_stl(path: Path, color_name: str) -> vtk.vtkActor:
    reader = vtk.vtkSTLReader()
    reader.SetFileName(str(path))
    reader.Update()

    normals = vtk.vtkPolyDataNormals()
    normals.SetInputConnection(reader.GetOutputPort())
    normals.SetFeatureAngle(30.0)
    normals.Update()

    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(normals.GetOutputPort())

    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    rgb = NAMED.GetColor3d(color_name)
    actor.GetProperty().SetColor(rgb)
    actor.GetProperty().SetAmbient(0.22)
    actor.GetProperty().SetDiffuse(0.65)
    actor.GetProperty().SetSpecular(0.4)
    actor.GetProperty().SetSpecularPower(35)
    return actor


def render(view_name: str,
           cam_pos, cam_focal, cam_up,
           parallel: bool = False,
           parallel_scale: float = 80) -> Path:
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(0.96, 0.96, 0.97)
    renderer.SetBackground2(0.84, 0.86, 0.92)
    renderer.GradientBackgroundOn()

    # 加零件
    placed = json.loads((ROOT / "placed.json").read_text())
    for entry in placed:
        stl = ASM_DIR / f"{entry['slug']}.stl"
        if not stl.exists():
            continue
        actor = load_stl(stl, entry["color"])
        renderer.AddActor(actor)

    # 三点光源
    for pos, intensity in [
        ((400, -400, 400), 0.9),
        ((-300, -200, 300), 0.45),
        ((0, 500, 100), 0.35),
    ]:
        light = vtk.vtkLight()
        light.SetPosition(*pos)
        light.SetFocalPoint(0, 50, 0)
        light.SetIntensity(intensity)
        light.SetLightTypeToSceneLight()
        renderer.AddLight(light)

    cam = renderer.GetActiveCamera()
    cam.SetPosition(*cam_pos)
    cam.SetFocalPoint(*cam_focal)
    cam.SetViewUp(*cam_up)
    if parallel:
        cam.ParallelProjectionOn()
        cam.SetParallelScale(parallel_scale)
    renderer.ResetCameraClippingRange()

    # 标题文字
    txt = vtk.vtkTextActor()
    txt.SetInput(f"LF-MECH-v3 leg  —  {view_name}")
    tp = txt.GetTextProperty()
    tp.SetFontSize(28)
    tp.SetColor(0.1, 0.12, 0.18)
    tp.SetBold(True)
    txt.SetDisplayPosition(30, H - 60)
    renderer.AddActor2D(txt)

    sub = vtk.vtkTextActor()
    sub.SetInput("3-DOF QDD x3 + Loft/Spline/Fillet links  —  build123d v0.10")
    sp = sub.GetTextProperty()
    sp.SetFontSize(18)
    sp.SetColor(0.25, 0.27, 0.33)
    sub.SetDisplayPosition(30, H - 92)
    renderer.AddActor2D(sub)

    # 坐标轴
    axes = vtk.vtkAxesActor()
    axes.SetTotalLength(40, 40, 40)
    axes.SetXAxisLabelText("X+(forward)")
    axes.SetYAxisLabelText("Y+(down)")
    axes.SetZAxisLabelText("Z+(right)")
    for lbl in (axes.GetXAxisCaptionActor2D(),
                axes.GetYAxisCaptionActor2D(),
                axes.GetZAxisCaptionActor2D()):
        lbl.GetCaptionTextProperty().SetFontSize(14)
        lbl.GetCaptionTextProperty().SetColor(0.05, 0.05, 0.05)
    om = vtk.vtkOrientationMarkerWidget()

    rw = vtk.vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.SetSize(W, H)
    rw.AddRenderer(renderer)
    rw.SetMultiSamples(8)
    rw.Render()

    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(rw)
    w2i.SetScale(1)
    w2i.Update()

    out = OUT_DIR / f"{view_name}.png"
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(out))
    writer.SetInputConnection(w2i.GetOutputPort())
    writer.Write()
    print(f"  ✓ {view_name:12s} → {out}")
    return out


def main():
    # 装配 bbox 中心(估算 = leg origin 附近),根据腿姿态:
    #   abductor end at (44+L0=69, 0, 0); femur 沿 +Y 80; tibia 折 60° → 总腿 reach ~ 130
    focal = (60, 60, 0)  # 大致中心(X 60, Y 60)

    # ISO:右前上方俯视
    render("iso",
           cam_pos=(280, -180, 240),
           cam_focal=focal,
           cam_up=(0, -1, 0),  # +Y 是 down,所以 up = -Y
           parallel=True,
           parallel_scale=130)

    # 矢状侧视(从 +Z 方向看 → 看到 XY 平面;hip_pitch + knee 在此平面)
    render("side",
           cam_pos=(60, 60, 400),
           cam_focal=focal,
           cam_up=(0, -1, 0),
           parallel=True,
           parallel_scale=110)

    # 冠状前视(从 +X 方向看 → 看到 YZ 平面;abduction 在此平面)
    render("front",
           cam_pos=(400, 60, 0),
           cam_focal=(0, 60, 0),
           cam_up=(0, -1, 0),
           parallel=True,
           parallel_scale=100)

    # 顶视(从 -Y 方向看 → 看到 XZ 平面)
    render("top",
           cam_pos=(60, -300, 0),
           cam_focal=(60, 60, 0),
           cam_up=(1, 0, 0),
           parallel=True,
           parallel_scale=110)

    print("\n✅ 4 views rendered")


if __name__ == "__main__":
    main()
