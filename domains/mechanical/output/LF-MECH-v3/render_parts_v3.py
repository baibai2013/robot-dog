"""LF-MECH-v3 — 单件 ISO 视图渲染。

让用户看清每个 link 的曲面/loft/fillet 工作量。
输出 views/part_<slug>.png
"""
from __future__ import annotations

from pathlib import Path
import vtk

ROOT = Path(__file__).parent
PARTS_DIR = ROOT.parent.parent / "parts"
OUT_DIR = ROOT / "views"
OUT_DIR.mkdir(exist_ok=True)

W, H = 1400, 1000

PARTS = [
    ("hip_bracket_left_v3",  "lightslategray", "hip_bracket  (法兰 + Loft 桥接 + 减重椭圆窗)"),
    ("hip_abductor_left_v3", "steelblue",      "hip_abductor (Loft 椭圆腰身 25mm 臂 + 三孔减重)"),
    ("femur_left_v3",        "navy",           "femur        (8 段 Loft + 收腰 + 侧窗 + Fillet)"),
    ("tibia_left_v3",        "firebrick",      "tibia        (锥形 Loft + 球冠足端 + Fillet)"),
    ("qdd_module_v3",        "darkorange",     "QDD module   (Φ45×44 阶梯 + Chamfer)"),
]

NAMED = vtk.vtkNamedColors()


def render_part(slug, color, caption):
    stl = PARTS_DIR / f"{slug}.stl"
    if not stl.exists():
        print(f"  ⚠ skip {slug} (no STL)")
        return

    reader = vtk.vtkSTLReader()
    reader.SetFileName(str(stl))
    reader.Update()

    normals = vtk.vtkPolyDataNormals()
    normals.SetInputConnection(reader.GetOutputPort())
    normals.SetFeatureAngle(30)
    normals.Update()

    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(normals.GetOutputPort())

    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(NAMED.GetColor3d(color))
    actor.GetProperty().SetAmbient(0.22)
    actor.GetProperty().SetDiffuse(0.7)
    actor.GetProperty().SetSpecular(0.5)
    actor.GetProperty().SetSpecularPower(40)

    renderer = vtk.vtkRenderer()
    renderer.SetBackground(0.97, 0.97, 0.98)
    renderer.SetBackground2(0.83, 0.86, 0.92)
    renderer.GradientBackgroundOn()
    renderer.AddActor(actor)

    for pos, intensity in [
        ((300, 250, 400), 0.95),
        ((-200, -150, 300), 0.45),
        ((0, -300, 200), 0.35),
    ]:
        light = vtk.vtkLight()
        light.SetPosition(*pos)
        light.SetFocalPoint(0, 0, 0)
        light.SetIntensity(intensity)
        renderer.AddLight(light)

    # 自动 ISO 视角
    renderer.ResetCamera()
    cam = renderer.GetActiveCamera()
    cam.Azimuth(35)
    cam.Elevation(25)
    renderer.ResetCamera()
    cam.Zoom(1.05)
    renderer.ResetCameraClippingRange()

    title = vtk.vtkTextActor()
    title.SetInput(f"LF-MECH-v3  —  {slug}")
    tp = title.GetTextProperty()
    tp.SetFontSize(28); tp.SetBold(True); tp.SetColor(0.1, 0.12, 0.18)
    title.SetDisplayPosition(30, H - 50)
    renderer.AddActor2D(title)

    cap = vtk.vtkTextActor()
    cap.SetInput(caption)
    cp = cap.GetTextProperty()
    cp.SetFontSize(20); cp.SetColor(0.25, 0.27, 0.33)
    cap.SetDisplayPosition(30, H - 80)
    renderer.AddActor2D(cap)

    rw = vtk.vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.SetSize(W, H)
    rw.SetMultiSamples(8)
    rw.AddRenderer(renderer)
    rw.Render()

    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(rw); w2i.Update()
    out = OUT_DIR / f"part_{slug}.png"
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(out))
    writer.SetInputConnection(w2i.GetOutputPort())
    writer.Write()
    print(f"  ✓ {slug:24s} → {out.name}")


def main():
    for slug, color, cap in PARTS:
        render_part(slug, color, cap)
    print("\n✅ part renders done")


if __name__ == "__main__":
    main()
