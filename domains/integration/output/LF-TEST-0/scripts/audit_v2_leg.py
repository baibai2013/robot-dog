"""LF-TEST-0 — v2 单腿 CAD 视觉评分(spec-only,无参考图模式)。

cad-vision-verify Mode 2 Classic 强依赖 ref_dir,但 LF-MECH-7 当前 references 缺位,
为了 5/31 deadline 不被 references 卡死,本脚本绕过 ref 比对,直接让 Claude 看
7-view 截图 + contract.yaml 的 feature 约束,评估:
  (1) 能否从截图识别 3-DOF 腿(对照用户 5/21 抓包"占位长方块")
  (2) contract 中每个 feature(hip_bracket/hip_abductor/femur/tibia)对应几何
      是否在截图里可见且大致符合声明的尺寸/孔位/凸台
  (3) 整体是否符合 v2 单腿 prototype 的合理形态(不是 production 精装)

输入:
  - SCREENSHOTS_DIR  domains/mechanical/output/LF-MECH-7-verify/layer_b/screenshots/
  - CONTRACT_PATH    domains/mechanical/output/LF-MECH-7-verify/layer_b/contract.yaml

输出:
  - audit_report.json  覆盖打分 + per-feature + per-view + issues
  - audit_log.txt      跑通日志

判定阈值(对照 leg-mech-verify-pipeline.md §4.4):
  ≥ 80  PASS
  60-79 WARN
  < 60  FAIL
"""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

import yaml
import anthropic

REPO_ROOT = Path("/Users/liyijiang/work/robot-dog")
SHOTS = REPO_ROOT / "domains/mechanical/output/LF-MECH-7-verify/layer_b/screenshots"
CONTRACT = REPO_ROOT / "domains/mechanical/output/LF-MECH-7-verify/layer_b/contract.yaml"
OUT_DIR = REPO_ROOT / "domains/integration/output/LF-TEST-0"

VIEWS = ["front", "back", "top", "bottom", "left", "right", "iso"]


def load_contract():
    with open(CONTRACT) as f:
        return yaml.safe_load(f)


def encode_image(p: Path) -> dict:
    b64 = base64.standard_b64encode(p.read_bytes()).decode()
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/png", "data": b64},
    }


def build_prompt(contract: dict) -> str:
    features_lines = []
    for fname, fdef in contract.get("features", {}).items():
        bbox = fdef.get("bbox_mm", [])
        role = fdef.get("role", "")
        constraints = fdef.get("constraints", [])
        cs = []
        for c in constraints:
            t = c.get("type", "?")
            if t == "bbox_axis":
                cs.append(f"  - {t}: {c.get('axis')}={c.get('value_mm')}mm")
            elif t == "hole_diameter":
                cs.append(f"  - hole {c.get('feature')}: ⌀{c.get('value_mm')}mm")
            elif t == "hole_pattern":
                cs.append(
                    f"  - hole_pattern {c.get('feature', 'group')}: "
                    f"⌀{c.get('diameter_mm')}mm × {c.get('count')}"
                    + (f" axis={c.get('axis')}" if c.get('axis') else '')
                )
            elif t == "cylindrical_boss":
                cs.append(
                    f"  - boss {c.get('feature')}: "
                    f"⌀{c.get('outer_diameter_mm')}mm L={c.get('length_mm')}mm"
                )
            elif t == "feature_present":
                cs.append(f"  - {c.get('feature')}: present")
            elif t == "thin_wall":
                cs.append(f"  - thin_wall: {c.get('wall_thickness_mm')}mm")
            else:
                cs.append(f"  - {t}: {c}")
        features_lines.append(
            f"### {fname} ({role})\n  bbox_mm = {bbox}\n" + "\n".join(cs)
        )
    feat_block = "\n\n".join(features_lines)

    asm = contract.get("assembly", {})
    return f"""You are a CAD reviewer for a quadruped robot's left-front leg v2 prototype.

Background: in May 2026 the user caught the team shipping a "two-rectangle-and-cylinder" placeholder model labeled as the v2 leg. Your job today is to confirm the new STEP files are real 3-DOF leg geometry (not a placeholder), and to score each declared feature against what is visible in the 7 attached screenshots.

The leg must show:
  - hip_bracket  (anchor plate on the body side)
  - hip_abductor (abduction joint arm with motor seat)
  - femur (upper link / thigh) with lightening holes
  - tibia (lower link / shank) ending in a foot pad interface
  - 3 revolute joints: hip_abduction, hip_pitch, knee

Contract features (from contract.yaml):
{feat_block}

Assembly: total length ≈ {asm.get('expected_total_length_mm')} mm
                 (±{asm.get('total_length_tolerance_mm')} mm tolerance — note this tolerance is wide, do NOT score harshly on length)

The 7 attached views are labeled FRONT / BACK / TOP / BOTTOM / LEFT / RIGHT / ISO. They are rendered in OCP CAD Viewer, pale gray background, 4 colors per part (gray=hip_bracket, orange=hip_abductor, blue=femur, dark-red=tibia). Coordinate gizmo shows X(forward) / Y(down) / Z(lateral).

Score each feature on a 0-100 scale, judging:
  shape (does the visible solid match the role and constraint geometry?)
  size  (proportion looks consistent with bbox_mm; do not measure pixels precisely — judge gestalt)
  position (sits at the right place along the kinematic chain)

Then give an overall_score (weighted average, you choose weights).

IMPORTANT — this is a PROTOTYPE not a production CAD:
  - missing fillets / chamfers / cable routing is NOT a defect; do NOT deduct
  - rough surfaces / lack of texture is NOT a defect
  - the hard "fail" condition is: the model looks like a placeholder rectangle/cylinder rather than a recognizable 3-DOF leg

Output ONLY valid JSON, no prose:
{{
  "is_placeholder": <true|false>,
  "overall_score": <0-100>,
  "verdict": "PASS|WARN|FAIL",
  "per_feature": [
    {{"feature": "<name>", "shape": <0-100>, "size": <0-100>, "position": <0-100>, "score": <0-100>, "note": "<one line>"}}
  ],
  "per_view": [
    {{"view": "<name>", "score": <0-100>, "note": "<one line, what's visible>"}}
  ],
  "issues": [
    {{"id": "I1", "severity": "P0|P1|P2", "feature": "<name>", "view": "<which view shows it>",
      "detail": "<concise symptom>", "fix_size": "S|M|L", "fix_action": "<file: param: old→new>"}}
  ],
  "placeholder_check": "<one paragraph: did the team replace the May-21 placeholder with real geometry? specifically address whether you see hinges/holes/seats not just primitives>"
}}

Verdict thresholds: PASS ≥ 80, WARN 60-79, FAIL < 60. is_placeholder=true forces FAIL regardless of score.
"""


def main():
    print(f"[audit] contract: {CONTRACT}")
    print(f"[audit] shots:    {SHOTS}")
    print(f"[audit] out:      {OUT_DIR}")

    if not CONTRACT.exists():
        sys.exit(f"contract not found: {CONTRACT}")

    contract = load_contract()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    log = []

    log.append(f"contract loaded, {len(contract.get('features', {}))} features")

    content = []
    for v in VIEWS:
        p = SHOTS / f"leg_v2_{v}.png"
        if not p.exists():
            log.append(f"WARN missing screenshot: {p}")
            continue
        content.append(encode_image(p))
        content.append({"type": "text", "text": f"[{v.upper()} view]"})
    log.append(f"loaded {len(content) // 2} screenshots")

    if len(content) < 2:
        sys.exit("no screenshots loaded — aborting")

    prompt = build_prompt(contract)
    content.append({"type": "text", "text": prompt})

    client = anthropic.Anthropic()
    log.append("calling anthropic API …")
    resp = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=4096,
        messages=[{"role": "user", "content": content}],
    )
    raw = resp.content[0].text.strip()
    log.append(f"got response, {len(raw)} chars")

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        report = json.loads(raw)
    except json.JSONDecodeError as e:
        log.append(f"JSON parse error: {e}")
        log.append("raw response:")
        log.append(raw)
        (OUT_DIR / "audit_log.txt").write_text("\n".join(log))
        (OUT_DIR / "audit_raw.txt").write_text(raw)
        sys.exit("failed to parse model output, see audit_log.txt + audit_raw.txt")

    (OUT_DIR / "audit_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    log.append(f"verdict: {report.get('verdict')}")
    log.append(f"overall_score: {report.get('overall_score')}")
    log.append(f"is_placeholder: {report.get('is_placeholder')}")
    log.append(f"issues: {len(report.get('issues', []))}")

    print()
    print("=" * 52)
    print(f"  Verdict      : {report.get('verdict')}")
    print(f"  Score        : {report.get('overall_score')}")
    print(f"  Placeholder? : {report.get('is_placeholder')}")
    print(f"  Issues       : {len(report.get('issues', []))}")
    print("=" * 52)

    (OUT_DIR / "audit_log.txt").write_text("\n".join(log) + "\n")
    print(f"\nwrote {OUT_DIR / 'audit_report.json'}")


if __name__ == "__main__":
    main()
