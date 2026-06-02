"""关节模块 v4 渲染:iso / 拆解 / sweep。用 vtk + STL,与 v3 套路一致。"""
from __future__ import annotations

import math
from pathlib import Path

import vtk
import build123d as bd

ROOT = Path(__file__).parent
PARTS_DIR = ROOT.parent.parent / "parts"

W, H = 1280, 900
NAMED = vtk.vtkNamedColors()


def _ensure_stl(step_path: Path) -> Path:
    stl = step_path.with_suffix(".stl")
    if not stl.exists():
        part = bd.import_step(str(step_path))
        bd.export_stl(part, str(stl))
    return stl


def _stl_actor(stl_path: Path, rgb=(0.5, 0.5, 0.5), opacity=1.0,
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
    actor.GetProperty().SetColor(*rgb)
    actor.GetProperty().SetSpecular(0.25)
    actor.GetProperty().SetSpecularPower(20)
    actor.GetProperty().SetOpacity(opacity)
    if transform is not None:
        actor.SetUserTransform(transform)
    return actor


def _new_renderer():
    ren = vtk.vtkRenderer()
    ren.SetBackground(NAMED.GetColor3d("WhiteSmoke"))
    ren.AddLight(_make_light((150, 150, 200)))
    ren.AddLight(_make_light((-150, 100, 50)))
    return ren


def _make_light(pos) -> vtk.vtkLight:
    L = vtk.vtkLight()
    L.SetPosition(*pos)
    L.SetFocalPoint(0, 0, 22)
    L.SetIntensity(0.8)
    return L


def _save(ren: vtk.vtkRenderer, out: Path, cam_pos, cam_focal=(0, 0, 22)):
    cam = ren.GetActiveCamera()
    cam.SetPosition(*cam_pos)
    cam.SetFocalPoint(*cam_focal)
    cam.SetViewUp(0, 0, 1)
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
    print(f"✅ {out}")


def render_iso(stator_stl, rotor_stl):
    ren = _new_renderer()
    ren.AddActor(_stl_actor(stator_stl, rgb=(0.42, 0.45, 0.50)))
    ren.AddActor(_stl_actor(rotor_stl, rgb=(0.94, 0.55, 0.12)))
    out = ROOT / "joint_v4_iso.png"
    _save(ren, out, cam_pos=(120, -120, 80))


def render_exploded(stator_stl, rotor_stl):
    ren = _new_renderer()
    ren.AddActor(_stl_actor(stator_stl, rgb=(0.42, 0.45, 0.50)))
    # rotor 抬高 35mm 露出磁铁座
    T = vtk.vtkTransform()
    T.Translate(0, 0, 35)
    ren.AddActor(_stl_actor(rotor_stl, rgb=(0.94, 0.55, 0.12), transform=T))
    out = ROOT / "joint_v4_exploded.png"
    _save(ren, out, cam_pos=(140, -140, 110), cam_focal=(0, 0, 35))


def render_sweep(stator_stl, rotor_stl):
    """单关节扫角度:0/+15/+30°,横向并排展示。"""
    ren = _new_renderer()
    angles = [0, 15, 30]
    colors = [(0.94, 0.55, 0.12), (0.85, 0.78, 0.20), (0.78, 0.30, 0.30)]
    spacing = 70  # 沿 -Y 间距

    for i, (ang, col) in enumerate(zip(angles, colors)):
        y_offset = -i * spacing
        # stator(每态都画一个)
        T_s = vtk.vtkTransform()
        T_s.Translate(0, y_offset, 0)
        ren.AddActor(_stl_actor(stator_stl, rgb=(0.42, 0.45, 0.50),
                                 opacity=0.7, transform=T_s))
        # rotor:绕 +Z 转 ang°(关节运动)+ 平移
        T_r = vtk.vtkTransform()
        T_r.Translate(0, y_offset, 0)
        T_r.RotateZ(ang)
        ren.AddActor(_stl_actor(rotor_stl, rgb=col, transform=T_r))

        # 添加 femur 示意 box(沿 +X 80mm,绑在 rotor 法兰顶面 z=44)
        cube = vtk.vtkCubeSource()
        cube.SetXLength(80); cube.SetYLength(16); cube.SetZLength(10)
        cube.SetCenter(40, 0, 49)   # 法兰顶 z=44 + 半厚 5
        cube_mapper = vtk.vtkPolyDataMapper()
        cube_mapper.SetInputConnection(cube.GetOutputPort())
        cube_actor = vtk.vtkActor()
        cube_actor.SetMapper(cube_mapper)
        cube_actor.GetProperty().SetColor(*col)
        cube_actor.GetProperty().SetOpacity(0.85)
        T_c = vtk.vtkTransform()
        T_c.Translate(0, y_offset, 0)
        T_c.RotateZ(ang)
        cube_actor.SetUserTransform(T_c)
        ren.AddActor(cube_actor)

    # 文本
    txt = vtk.vtkTextActor()
    txt.SetInput("hip_pitch sweep:  0°   +15°   +30°  (rotor 绕 +Z)")
    txt.GetTextProperty().SetFontSize(22)
    txt.GetTextProperty().SetColor(0.1, 0.1, 0.1)
    txt.SetDisplayPosition(30, H - 40)
    ren.AddActor2D(txt)

    out = ROOT / "joint_v4_sweep_pitch.png"
    _save(ren, out, cam_pos=(180, -250, 140), cam_focal=(20, -70, 25))


def main():
    stator_stl = _ensure_stl(PARTS_DIR / "joint_module_v4_stator.step")
    rotor_stl = _ensure_stl(PARTS_DIR / "joint_module_v4_rotor.step")
    render_iso(stator_stl, rotor_stl)
    render_exploded(stator_stl, rotor_stl)
    render_sweep(stator_stl, rotor_stl)


if __name__ == "__main__":
    main()
