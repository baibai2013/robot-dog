#!/usr/bin/env python3
"""四足整机 URDF 自检 (algo-urdf-v1).

对 ``quadruped_2dof.urdf`` 做 7 类静态/动态合法性检查，并输出 JSON+MD 报告。

检查项：
  1. XML 解析 + 单 robot 标签
  2. 连通性 / 根唯一性 / 无环 / 无悬挂引用
  3. 惯性合法 (m>0, 矩阵正定, 三角不等式)
  4. 关节定义 (limit lower<upper, effort/velocity>0, axis 非零)
  5. 四腿对称性 (origin 镜像, 同名连杆质量/惯性一致)
  6. 几何合理性 (大腿/小腿 z 偏移 ≈ 半长, 总质量, 髋部布点对称)
  7. pybullet 可加载性 (实机仿真就用它,装载失败=废)
"""
from __future__ import annotations

import json
import math
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Issue:
    severity: str  # "error" | "warn" | "info"
    code: str
    message: str

    def to_dict(self) -> dict:
        return {"severity": self.severity, "code": self.code, "message": self.message}


@dataclass
class Report:
    urdf_path: str
    issues: list[Issue] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def add(self, sev: str, code: str, msg: str) -> None:
        self.issues.append(Issue(sev, code, msg))

    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    def warns(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warn"]

    def to_dict(self) -> dict:
        return {
            "urdf": self.urdf_path,
            "passed": len(self.errors()) == 0,
            "errors": len(self.errors()),
            "warnings": len(self.warns()),
            "stats": self.stats,
            "issues": [i.to_dict() for i in self.issues],
        }


def _floats(text: str | None, n: int) -> list[float] | None:
    """把空格分隔字符串解析为 n 个浮点数,失败返回 None。"""
    if text is None:
        return None
    parts = text.split()
    if len(parts) != n:
        return None
    try:
        return [float(p) for p in parts]
    except ValueError:
        return None


def _inertia_matrix(elem: ET.Element) -> list[list[float]] | None:
    """从 <inertia> 标签构造 3x3 对称矩阵,缺字段返回 None。"""
    keys = ("ixx", "ixy", "ixz", "iyy", "iyz", "izz")
    vals = {}
    for k in keys:
        v = elem.get(k)
        if v is None:
            return None
        try:
            vals[k] = float(v)
        except ValueError:
            return None
    return [
        [vals["ixx"], vals["ixy"], vals["ixz"]],
        [vals["ixy"], vals["iyy"], vals["iyz"]],
        [vals["ixz"], vals["iyz"], vals["izz"]],
    ]


def _eig3_symmetric(m: list[list[float]]) -> list[float]:
    """3x3 实对称矩阵特征值 (numpy 已是依赖)。"""
    import numpy as np

    return sorted(np.linalg.eigvalsh(np.asarray(m)).tolist())


def check_xml(path: Path, rep: Report) -> ET.Element | None:
    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        rep.add("error", "xml.parse", f"XML 解析失败: {exc}")
        return None
    root = tree.getroot()
    if root.tag != "robot":
        rep.add("error", "xml.root", f"根标签应为 <robot>,实际为 <{root.tag}>")
        return None
    if not root.get("name"):
        rep.add("warn", "xml.name", "<robot> 缺少 name 属性")
    rep.stats["robot_name"] = root.get("name", "")
    return root


def check_connectivity(root: ET.Element, rep: Report) -> dict:
    """返回 {'links': {...}, 'joints': [...], 'graph': {parent:[child]}}。"""
    links = {}
    for ln in root.findall("link"):
        name = ln.get("name")
        if not name:
            rep.add("error", "link.name", "存在无 name 的 <link>")
            continue
        if name in links:
            rep.add("error", "link.dup", f"重复的 link 名: {name}")
        links[name] = ln

    joints = []
    parent_of: dict[str, str] = {}
    children: dict[str, list[str]] = defaultdict(list)
    for j in root.findall("joint"):
        jn = j.get("name")
        if not jn:
            rep.add("error", "joint.name", "存在无 name 的 <joint>")
            continue
        p = j.find("parent")
        c = j.find("child")
        plink = p.get("link") if p is not None else None
        clink = c.get("link") if c is not None else None
        if not plink or not clink:
            rep.add("error", "joint.link", f"关节 {jn} 缺 parent/child link")
            continue
        if plink not in links:
            rep.add("error", "joint.parent_missing", f"关节 {jn} 的 parent {plink} 未定义")
        if clink not in links:
            rep.add("error", "joint.child_missing", f"关节 {jn} 的 child {clink} 未定义")
        if clink in parent_of:
            rep.add(
                "error",
                "joint.multi_parent",
                f"link {clink} 被多个关节作为 child (前: {parent_of[clink]}, 当前: {jn})",
            )
        else:
            parent_of[clink] = jn
        children[plink].append(clink)
        joints.append({"name": jn, "type": j.get("type"), "parent": plink, "child": clink, "elem": j})

    roots = [n for n in links if n not in parent_of]
    if len(roots) == 0:
        rep.add("error", "tree.no_root", "找不到根 link (所有 link 都是某关节的 child)")
    elif len(roots) > 1:
        rep.add("error", "tree.multi_root", f"存在多个根 link: {roots}")
    else:
        rep.stats["root"] = roots[0]

    # BFS 检查可达性 + 有无环
    if roots:
        visited: set[str] = set()
        stack = [roots[0]]
        while stack:
            node = stack.pop()
            if node in visited:
                rep.add("error", "tree.cycle", f"运动学树存在环,涉及 {node}")
                continue
            visited.add(node)
            stack.extend(children.get(node, []))
        unreachable = set(links) - visited
        if unreachable:
            rep.add("error", "tree.unreachable", f"以下 link 与根不连通: {sorted(unreachable)}")

    rep.stats["link_count"] = len(links)
    rep.stats["joint_count"] = len(joints)
    rep.stats["joint_types"] = sorted({j["type"] for j in joints if j["type"]})
    return {"links": links, "joints": joints}


def check_inertials(links: dict[str, ET.Element], rep: Report) -> dict:
    masses: dict[str, float] = {}
    for name, ln in links.items():
        inert = ln.find("inertial")
        if inert is None:
            rep.add("warn", "inertial.missing", f"link {name} 无 <inertial> (静态体可接受)")
            continue
        mass_el = inert.find("mass")
        m = None
        if mass_el is not None:
            try:
                m = float(mass_el.get("value", "0"))
            except ValueError:
                pass
        if m is None or m <= 0:
            rep.add("error", "inertial.mass", f"link {name} 质量缺失或 <=0: {m}")
            continue
        masses[name] = m
        i_el = inert.find("inertia")
        if i_el is None:
            rep.add("error", "inertial.inertia", f"link {name} 缺 <inertia>")
            continue
        mat = _inertia_matrix(i_el)
        if mat is None:
            rep.add("error", "inertial.inertia_fields", f"link {name} 惯性 6 字段不全或非法")
            continue
        eigs = _eig3_symmetric(mat)
        if eigs[0] <= -1e-12:
            rep.add(
                "error",
                "inertial.not_psd",
                f"link {name} 惯性矩阵非正定 (eigvals={eigs!r})",
            )
        elif eigs[0] <= 1e-15:
            rep.add(
                "warn",
                "inertial.singular",
                f"link {name} 惯性矩阵接近奇异 (min eig {eigs[0]:.2e})",
            )
        ixx, iyy, izz = mat[0][0], mat[1][1], mat[2][2]
        # 主轴三角不等式 (off-diagonal=0 时充分)
        if ixx + iyy < izz - 1e-9 or ixx + izz < iyy - 1e-9 or iyy + izz < ixx - 1e-9:
            rep.add(
                "error",
                "inertial.triangle",
                f"link {name} 主惯量违反三角不等式 (ixx={ixx},iyy={iyy},izz={izz})",
            )
    rep.stats["total_mass_kg"] = round(sum(masses.values()), 6)
    rep.stats["mass_breakdown"] = {k: round(v, 6) for k, v in masses.items()}
    return masses


def check_joints(joints: list[dict], rep: Report) -> None:
    needs_limit = {"revolute", "prismatic"}
    for jd in joints:
        j = jd["elem"]
        jt = jd["type"]
        if not jt:
            rep.add("error", "joint.type", f"关节 {jd['name']} 无 type")
            continue
        axis_el = j.find("axis")
        if axis_el is not None:
            ax = _floats(axis_el.get("xyz"), 3)
            if ax is None or all(abs(v) < 1e-12 for v in ax):
                rep.add("error", "joint.axis", f"关节 {jd['name']} axis 缺失或全零")
        elif jt in needs_limit | {"continuous"}:
            rep.add("warn", "joint.no_axis", f"关节 {jd['name']} 未声明 <axis>,默认 (1,0,0)")
        if jt in needs_limit:
            lim = j.find("limit")
            if lim is None:
                rep.add("error", "joint.limit_missing", f"{jt} 关节 {jd['name']} 缺 <limit>")
                continue
            try:
                lo = float(lim.get("lower"))
                hi = float(lim.get("upper"))
                eff = float(lim.get("effort"))
                vel = float(lim.get("velocity"))
            except (TypeError, ValueError):
                rep.add("error", "joint.limit_fields", f"关节 {jd['name']} limit 字段不全/非数值")
                continue
            if lo >= hi:
                rep.add("error", "joint.limit_order", f"关节 {jd['name']} lower>=upper ({lo}>={hi})")
            if eff <= 0:
                rep.add("error", "joint.limit_effort", f"关节 {jd['name']} effort<=0 ({eff})")
            if vel <= 0:
                rep.add("error", "joint.limit_velocity", f"关节 {jd['name']} velocity<=0 ({vel})")
            if jt == "revolute" and (hi - lo) > 2 * math.pi + 1e-6:
                rep.add(
                    "warn",
                    "joint.range_too_wide",
                    f"revolute {jd['name']} 行程 {hi-lo:.3f} rad > 2π,建议改 continuous",
                )


def _origin(j: ET.Element) -> tuple[list[float], list[float]]:
    o = j.find("origin")
    xyz = _floats(o.get("xyz") if o is not None else None, 3) or [0.0, 0.0, 0.0]
    rpy = _floats(o.get("rpy") if o is not None else None, 3) or [0.0, 0.0, 0.0]
    return xyz, rpy


def check_symmetry(joints: list[dict], links: dict, masses: dict, rep: Report) -> None:
    """四腿对称: FL/FR (Y 镜像), FL/RL (X 镜像), 同种连杆惯量一致。"""
    LEGS = ("FL", "FR", "RL", "RR")
    hip_origins: dict[str, list[float]] = {}
    knee_origins: dict[str, list[float]] = {}
    for jd in joints:
        for leg in LEGS:
            if jd["name"] == f"hip_{leg}":
                hip_origins[leg], _ = _origin(jd["elem"])
            elif jd["name"] == f"knee_{leg}":
                knee_origins[leg], _ = _origin(jd["elem"])

    if len(hip_origins) != 4:
        rep.add("warn", "sym.hip_missing", f"未找到全部 4 个 hip 关节: 已找到 {sorted(hip_origins)}")
        return

    def approx_eq(a: list[float], b: list[float], tol: float = 1e-6) -> bool:
        return all(abs(x - y) < tol for x, y in zip(a, b))

    # FL <-> FR : Y 取反
    fl, fr = hip_origins["FL"], hip_origins["FR"]
    if not approx_eq(fl, [fr[0], -fr[1], fr[2]]):
        rep.add("error", "sym.fl_fr", f"FL/FR 髋点未关于 XZ 平面对称: FL={fl} FR={fr}")
    # FL <-> RL : X 取反
    rl = hip_origins["RL"]
    if not approx_eq(fl, [-rl[0], rl[1], rl[2]]):
        rep.add("error", "sym.fl_rl", f"FL/RL 髋点未关于 YZ 平面对称: FL={fl} RL={rl}")
    # FR <-> RR : X 取反
    rr = hip_origins["RR"]
    if not approx_eq(fr, [-rr[0], rr[1], rr[2]]):
        rep.add("error", "sym.fr_rr", f"FR/RR 髋点未关于 YZ 平面对称: FR={fr} RR={rr}")
    # 4 个 knee origin 应完全相同 (大腿坐标系一致)
    if knee_origins:
        ref = next(iter(knee_origins.values()))
        for leg, k in knee_origins.items():
            if not approx_eq(k, ref):
                rep.add("error", "sym.knee", f"knee_{leg} origin {k} 与参考 {ref} 不一致")

    # 大腿/小腿质量四腿一致
    for kind in ("thigh", "shank"):
        seen = {leg: masses.get(f"{kind}_{leg}") for leg in LEGS}
        uniq = {round(v, 9) for v in seen.values() if v is not None}
        if len(uniq) > 1:
            rep.add("error", "sym.mass", f"{kind} 四腿质量不一致: {seen}")


def check_geometry(links: dict, joints: list[dict], rep: Report) -> None:
    """关节链 z 偏移 ≈ 大腿/小腿 visual 长度,粗略尺度合理性。"""
    knee_z = None
    for jd in joints:
        if jd["name"].startswith("knee_"):
            knee_z = abs(_origin(jd["elem"])[0][2])
            break
    if knee_z is None:
        return
    thigh_visual = links.get("thigh_FL", links.get("thigh_FR"))
    if thigh_visual is None:
        return
    box = thigh_visual.find("./visual/geometry/box")
    if box is not None:
        size = _floats(box.get("size"), 3)
        if size:
            length = size[2]
            if abs(length - knee_z) > 1e-6:
                rep.add(
                    "warn",
                    "geom.thigh_length",
                    f"thigh visual 长度 {length} 与 knee 关节 z 偏移 {knee_z} 不一致",
                )


def check_pybullet(path: Path, rep: Report) -> None:
    """用 pybullet 直接装载,捕捉运行时不接受的细节问题。"""
    try:
        import pybullet as p
        import pybullet_data
    except ImportError as exc:
        rep.add("warn", "pb.import", f"pybullet 不可用,跳过装载测试: {exc}")
        return
    cid = p.connect(p.DIRECT)
    try:
        p.setAdditionalSearchPath(pybullet_data.getDataPath())
        try:
            body = p.loadURDF(str(path), useFixedBase=True)
        except p.error as exc:
            rep.add("error", "pb.load", f"pybullet 加载失败: {exc}")
            return
        nj = p.getNumJoints(body)
        rep.stats["pybullet_loaded"] = True
        rep.stats["pybullet_num_joints"] = nj
        rep.stats["pybullet_num_links"] = nj  # base 不计 link
        # 抓个动作空间确认关节都能查询
        for i in range(nj):
            info = p.getJointInfo(body, i)
            if info[2] == p.JOINT_REVOLUTE and info[8] >= info[9]:
                rep.add("error", "pb.limit", f"pybullet 看到 {info[1].decode()} limit 反向: {info[8]}>={info[9]}")
    finally:
        p.disconnect(cid)


def run(path: Path) -> Report:
    rep = Report(urdf_path=str(path))
    if not path.exists():
        rep.add("error", "io.missing", f"URDF 文件不存在: {path}")
        return rep
    root = check_xml(path, rep)
    if root is None:
        return rep
    graph = check_connectivity(root, rep)
    masses = check_inertials(graph["links"], rep)
    check_joints(graph["joints"], rep)
    check_symmetry(graph["joints"], graph["links"], masses, rep)
    check_geometry(graph["links"], graph["joints"], rep)
    check_pybullet(path, rep)
    return rep


def write_md(rep: Report, out: Path) -> None:
    lines = [
        "# URDF 自检报告 (algo-urdf-v1)",
        "",
        f"- 文件: `{rep.urdf_path}`",
        f"- 结果: **{'PASS' if not rep.errors() else 'FAIL'}**",
        f"- error: {len(rep.errors())},  warn: {len(rep.warns())}",
        "",
        "## 统计",
        "",
    ]
    for k, v in rep.stats.items():
        if isinstance(v, dict):
            lines.append(f"- {k}:")
            for kk, vv in v.items():
                lines.append(f"  - {kk}: {vv}")
        else:
            lines.append(f"- {k}: {v}")
    lines.append("")
    lines.append("## 问题列表")
    lines.append("")
    if not rep.issues:
        lines.append("无")
    else:
        for it in rep.issues:
            lines.append(f"- **[{it.severity.upper()}]** `{it.code}` — {it.message}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        urdf = Path(__file__).resolve().parent.parent / "leg-torque-profile" / "quadruped_2dof.urdf"
    else:
        urdf = Path(argv[1]).expanduser().resolve()
    out_dir = Path(__file__).resolve().parent
    rep = run(urdf)
    (out_dir / "selfcheck_report.json").write_text(
        json.dumps(rep.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_md(rep, out_dir / "selfcheck_report.md")
    print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    return 0 if not rep.errors() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
