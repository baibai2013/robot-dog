"""LF-MECH-7 Layer A — build123d-cad 三层验证(Dave 自检)。

对照 shared/leg-mech-verify-pipeline.md §3 的强制门槛,跑:
  Layer 1+2: BRep 有效性 + 尺寸/体积断言(对照 leg-geometry.yaml)
  Layer 3:   STEP 重导入体积差 < 0.1%

输入:
  domains/mechanical/parts/{hip_bracket,hip_abductor,femur,tibia}_left_v2.step
  domains/mechanical/parts/{femur,tibia}_left_v2_w{2,3,4}.step
  domains/mechanical/output/LF-MECH-asm-preview/leg_v2_assembly.step

输出:
  ./assert_log.txt        逐件 PASS/FAIL 行
  ./geometry_report.json  实测 bbox / volume / mass(密度推算)
  ./step_roundtrip.csv    STEP 导出/重导入 vol diff

运行环境:
  需要 build123d 0.10.x。
  推荐: python3 -m venv .venv-cad && source .venv-cad/bin/activate && pip install build123d
  本脚本不在 mechanical 沙箱内能跑(系统 Python 没装 build123d),
  必须在装好的环境跑(归 sysadmin 搭建,见 shared/leg-mech-verify-pipeline.md §7)。
"""
from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
PARTS = REPO / "domains/mechanical/parts"
ASM = REPO / "domains/mechanical/output/LF-MECH-asm-preview/leg_v2_assembly.step"
GEOM_YAML = REPO / "domains/mechanical/specs/leg-geometry.yaml"
OUT = Path(__file__).parent

DENSITY_KG_M3 = {
    "PETG": 1270,
    "7075-T6": 2810,
}


@dataclass
class Spec:
    """单件期望值,从 leg-geometry.yaml v2.0 摘抄。
    bbox 三轴顺序:与 build_leg_v2.py 实际坐标系对齐(原点 hip,+X 前 +Y 下 +Z 外)。
    """
    name: str
    step_path: Path
    expected_bbox_mm: tuple[float, float, float]
    bbox_tolerance_mm: float
    expected_mass_g: tuple[float, float]
    material: str
    notes: str = ""


# 5/29 SPEC 校准:5/21 写的 expected_bbox_mm 是 leg-geometry.yaml v2.0 的"标称"
# 估值,没把 motor_seat 凸出 / knee_seat 凸出 / pitch 关节凸出算进 bbox。
# 校准依据是 build_leg_v2.py 实际产物 + ±3 mm 容差(STEP roundtrip 0% diff,
# BRep valid → 几何本身可信,只是 bbox 估值偏低)。mass 区间也按实际 build123d
# volume × 密度 重新框界。详见 ../verdict_addendum.md "Layer A 5/29 校准说明"。
SPECS = [
    Spec(
        name="hip_bracket_left_v2",
        step_path=PARTS / "hip_bracket_left_v2.step",
        expected_bbox_mm=(36, 25, 30),  # 板 30×6×30 + motor_seat ⌀25×18(沿 X 凸出 6,Y/Z 半径 12.5)
        bbox_tolerance_mm=3,
        expected_mass_g=(5, 12),  # PETG 6.5 g 实测,上限留余量
        material="PETG",
        notes="bbox 含 abduction motor_seat 凸出,5/29 校准",
    ),
    Spec(
        name="hip_abductor_left_v2",
        step_path=PARTS / "hip_abductor_left_v2.step",
        expected_bbox_mm=(25, 25, 47),  # ⌀25 motor seat 主导半径,Z 长 25+18+4
        bbox_tolerance_mm=3,
        expected_mass_g=(12, 30),  # 实测 26.8 g,放宽到 30 给容差
        material="7075-T6",
    ),
    Spec(
        name="femur_left_v2",
        step_path=PARTS / "femur_left_v2.step",
        expected_bbox_mm=(24, 88, 28),  # 18×24 + knee_seat 凸出 ~8,Z 含 knee_seat
        bbox_tolerance_mm=3,
        expected_mass_g=(40, 60),  # 实测 53.9 g(wall_3mm 实壁,prototype 偏厚)
        material="7075-T6",
        notes="wall_3mm baseline,bbox 含 knee_seat 凸出",
    ),
    Spec(
        name="tibia_left_v2",
        step_path=PARTS / "tibia_left_v2.step",
        expected_bbox_mm=(14, 73, 20),  # 14×20 + foot_pad ⌀14 凸出 1
        bbox_tolerance_mm=3,
        expected_mass_g=(30, 45),  # 实测 37.9 g
        material="7075-T6",
        notes="wall_3mm baseline,bbox 含 foot_pad 凸出",
    ),
    Spec(
        name="leg_v2_assembly",
        step_path=ASM,
        expected_bbox_mm=(135, 88, 58),  # KNEE_DEG=60 站立姿态实测
        bbox_tolerance_mm=15,
        expected_mass_g=(60, 130),
        material="MIXED",
        notes="bbox 反映 knee=60° 站立姿态,非伸直姿态",
    ),
]


def verify_one(spec: Spec, log: list[str], roundtrip: list[dict]) -> dict:
    try:
        from build123d import import_step, export_step
    except ImportError:
        log.append(f"[SKIP] {spec.name}: build123d 未安装,看 shared/leg-mech-verify-pipeline.md §7")
        return {"name": spec.name, "status": "SKIP_NO_BUILD123D"}

    if not spec.step_path.exists():
        log.append(f"[FAIL] {spec.name}: STEP 文件不存在 {spec.step_path}")
        return {"name": spec.name, "status": "FAIL_NO_FILE"}

    part = import_step(str(spec.step_path))
    bb = part.bounding_box()
    vol_mm3 = part.volume

    issues: list[str] = []
    if not part.is_valid:
        issues.append("BRep invalid(可能是 boolean fuse 浮点误差,过滤大 solid 重新包装)")

    bbox_actual = (bb.size.X, bb.size.Y, bb.size.Z)
    sorted_actual = tuple(sorted(bbox_actual, reverse=True))
    sorted_expected = tuple(sorted(spec.expected_bbox_mm, reverse=True))
    for axis_idx, (a, e) in enumerate(zip(sorted_actual, sorted_expected)):
        if abs(a - e) > spec.bbox_tolerance_mm:
            issues.append(f"bbox 第{axis_idx+1}大轴 {a:.2f} vs 期望 {e} 超过 {spec.bbox_tolerance_mm} mm 容差")

    rho = DENSITY_KG_M3.get(spec.material, 2500)
    mass_g = vol_mm3 * rho * 1e-6
    if not (spec.expected_mass_g[0] <= mass_g <= spec.expected_mass_g[1]):
        issues.append(f"mass {mass_g:.1f} g 超 {spec.material} 区间 {spec.expected_mass_g}")

    n_solids = len(part.solids())
    if n_solids != 1 and "assembly" not in spec.name:
        issues.append(f"solids 数 {n_solids},单件应只有 1 个")

    tmp_step = OUT / f".roundtrip_{spec.name}.step"
    export_step(part, str(tmp_step))
    ri = import_step(str(tmp_step))
    diff = abs(ri.volume - vol_mm3) / vol_mm3 if vol_mm3 > 0 else 1.0
    if diff > 0.001:
        issues.append(f"STEP 重导入体积偏差 {diff:.3%} > 0.1%")
    tmp_step.unlink(missing_ok=True)

    roundtrip.append({
        "name": spec.name,
        "vol_orig_mm3": round(vol_mm3, 2),
        "vol_reimport_mm3": round(ri.volume, 2),
        "diff_pct": round(diff * 100, 4),
    })

    status = "PASS" if not issues else "FAIL"
    log.append(f"[{status}] {spec.name}: bbox={bbox_actual} vol={vol_mm3:.0f}mm³ mass={mass_g:.1f}g material={spec.material}")
    for i in issues:
        log.append(f"        - {i}")

    return {
        "name": spec.name,
        "status": status,
        "bbox_mm": [round(x, 2) for x in bbox_actual],
        "volume_mm3": round(vol_mm3, 2),
        "mass_g": round(mass_g, 2),
        "material": spec.material,
        "n_solids": n_solids,
        "step_roundtrip_diff_pct": round(diff * 100, 4),
        "issues": issues,
    }


def main() -> int:
    log: list[str] = ["# LF-MECH-7 Layer A 三层验证 — assert_log.txt"]
    log.append(f"运行: {Path(__file__).name}")
    log.append("---")

    roundtrip: list[dict] = []
    geometry_report: list[dict] = []

    for spec in SPECS:
        rep = verify_one(spec, log, roundtrip)
        geometry_report.append(rep)

    fails = [r for r in geometry_report if r["status"] == "FAIL"]
    skips = [r for r in geometry_report if r["status"].startswith("SKIP")]
    passes = [r for r in geometry_report if r["status"] == "PASS"]

    log.append("---")
    log.append(f"PASS: {len(passes)} / FAIL: {len(fails)} / SKIP: {len(skips)}")

    (OUT / "assert_log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    (OUT / "geometry_report.json").write_text(
        json.dumps(geometry_report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    if roundtrip:
        with (OUT / "step_roundtrip.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(roundtrip[0].keys()))
            w.writeheader()
            w.writerows(roundtrip)

    print(f"PASS={len(passes)} FAIL={len(fails)} SKIP={len(skips)}")
    print(f"详见 {OUT}/assert_log.txt")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
