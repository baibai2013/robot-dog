"""LF-MECH-leg-front 渲染:iso / front / side / top / exploded。

读 asm_parts/*.stl(由 build_leg_front_final.py 生成,带姿态),
按 placed.json 配色,vtk off-screen 出 PNG。
"""
from __future__ import annotations

import json
from pathlib import Path

import vtk

ROOT = Path(__file__).parent
ASM_DIR = ROOT / "asm_parts"

W, H = 1280, 900
NAMED = vtk.vtkNamedColors()


def _load_meta() -> list[dict]:
    return json.loads((ROOT / "placed.json").read_text())["placed"]


def _stl_actor(stl_path: Path, color_name: str, opacity: float = 1.0,
               transform: vtk.vtkTransform | None = None) -> vtk.vtkActor:
    reader = vtk.vtkSTLReader()
    reader.SetFileName(str(stl_path))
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
    actor.GetProperty().SetSpecular(0.3)
    actor.GetProperty().SetSpecularPower(25)
    actor.GetProperty().SetOpacity(opacity)
    if transform is not None:
        actor.SetUserTransform(transform)
    return actor


def _make_light(pos):
    L = vtk.vtkLight()
    L.SetPosition(*pos)
    L.SetFocalPoint(60, 60, 0)
    L.SetIntensity(0.7)
    return L


def _new_renderer():
    ren = vtk.vtkRenderer()
    ren.SetBackground(NAMED.GetColor3d("WhiteSmoke"))
    ren.AddLight(_make_light((150, -200, 250)))
    ren.AddLight(_make_light((-100, 200, 150)))
    return ren


def _add_axes(ren, length=40):
    """leg 坐标系小轴标(在 hip pivot)。"""
    axes = vtk.vtkAxesActor()
    axes.SetTotalLength(length, length, length)
    axes.SetXAxisLabelText("X(forward)")
    axes.SetYAxisLabelText("Y(down)")
    axes.SetZAxisLabelText("Z(right)")
    for cap in (axes.GetXAxisCaptionActor2D(),
                axes.GetYAxisCaptionActor2D(),
                axes.GetZAxisCaptionActor2D()):
        cap.GetTextActor().SetTextScaleModeToNone()
        cap.GetCaptionTextProperty().SetFontSize(14)
        cap.GetCaptionTextProperty().SetColor(0.1, 0.1, 0.1)
    ren.AddActor(axes)


def _save(ren, out: Path, cam_pos, cam_focal=(60, 60, 0), view_up=(0, -1, 0)):
    cam = ren.GetActiveCamera()
    cam.SetPosition(*cam_pos)
    cam.SetFocalPoint(*cam_focal)
    cam.SetViewUp(*view_up)
    ren.ResetCameraClippingRange()
    rw = vtk.vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.AddRenderer(ren)
    rw.SetSize(W, H)
    rw.Render()
    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(rw)
    w2i.Update()
    pw = vtk.vtkPNGWriter()
    pw.SetFileName(str(out))
    pw.SetInputConnection(w2i.GetOutputPort())
    pw.Write()
    print(f"  → {out.name}")


def _populate(ren, meta, opacity_map=None):
    opacity_map = opacity_map or {}
    for item in meta:
        slug = item["slug"]
        color = item["color"]
        op = opacity_map.get(item["label"], 1.0)
        stl = ASM_DIR / f"{slug}.stl"
        ren.AddActor(_stl_actor(stl, color, opacity=op))


def render_iso(meta):
    ren = _new_renderer()
    _populate(ren, meta)
    _add_axes(ren)
    _save(ren, ROOT / "leg_front_iso.png",
          cam_pos=(280, -250, 280), cam_focal=(60, 70, 0))


def render_front(meta):
    """front view: 沿 +X 看,看到 YZ 平面。"""
    ren = _new_renderer()
    _populate(ren, meta)
    _add_axes(ren, length=30)
    _save(ren, ROOT / "leg_front_front.png",
          cam_pos=(400, 70, 0), cam_focal=(60, 70, 0),
          view_up=(0, -1, 0))


def render_side(meta):
    """side view: 沿 +Z 看,看到矢状面 XY(主 IK 平面)。"""
    ren = _new_renderer()
    _populate(ren, meta)
    _add_axes(ren, length=30)
    _save(ren, ROOT / "leg_front_side.png",
          cam_pos=(60, 70, 400), cam_focal=(60, 70, 0),
          view_up=(0, -1, 0))


def render_top(meta):
    """top view: 沿 +Y 看(从上往下,Y 轴向下)。"""
    ren = _new_renderer()
    _populate(ren, meta)
    _add_axes(ren, length=30)
    _save(ren, ROOT / "leg_front_top.png",
          cam_pos=(60, -300, 0), cam_focal=(60, 70, 0),
          view_up=(1, 0, 0))


def render_exploded(meta):
    """爆炸图:沿 leg +Z 拉开关节模块,展示 stator/rotor 拆分。"""
    ren = _new_renderer()
    explode_z = {
        "hip_abduction_rotor": -25,   # abduction 沿 leg +X(它自己已经被旋了),用世界 +X 推 rotor
        "hip_pitch_rotor": 25,
        "knee_rotor": 25,
    }
    # 简化:直接给 rotor 们加平移
    for item in meta:
        slug = item["slug"]
        color = item["color"]
        stl = ASM_DIR / f"{slug}.stl"
        T = vtk.vtkTransform()
        if item["label"] == "hip_abduction_rotor":
            T.Translate(25, 0, 0)
        elif item["label"] == "hip_pitch_rotor":
            T.Translate(0, 0, 25)
        elif item["label"] == "knee_rotor":
            T.Translate(0, 0, 25)
        ren.AddActor(_stl_actor(stl, color, transform=T))
    _add_axes(ren)
    _save(ren, ROOT / "leg_front_exploded.png",
          cam_pos=(300, -280, 280), cam_focal=(60, 70, 20))


def main():
    meta = _load_meta()
    print("== 渲染整腿 ==")
    render_iso(meta)
    render_front(meta)
    render_side(meta)
    render_top(meta)
    render_exploded(meta)
    print("✅ 渲染完成")


if __name__ == "__main__":
    main()
