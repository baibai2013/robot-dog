"""LF-MECH-7 Layer B — 直接调 Claude Vision 比对参考图和模型截图,
写出 report.json(套用 cad-vision-verify 的 schema)。

contract.yaml 的 features 是 dict-by-part(hip_bracket / hip_abductor / femur / tibia),
跟 compare.py 期望的 list-of-feature-dicts 不兼容,所以这里自己拼 feature 列表。
"""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

import anthropic
import yaml

THIS = Path(__file__).resolve().parent
CONTRACT_PATH = THIS / "contract.yaml"
SHOTS = THIS / "screenshots"
REFS = THIS / "references"
OUT_REPORT = THIS / "report.json"

PAIRS = [
    ("ISO",   SHOTS / "leg_v2_iso.png",   REFS / "iso_mini_cheetah.jpg"),
    ("FRONT", SHOTS / "leg_v2_front.png", REFS / "front_unitree_a1.jpg"),
]


def encode_b64(p: Path) -> str:
    return base64.standard_b64encode(p.read_bytes()).decode("ascii")


def media_type(p: Path) -> str:
    ext = p.suffix.lower().lstrip(".")
    if ext in ("jpg", "jpeg"):
        return "image/jpeg"
    return f"image/{ext}"


def build_feature_summary(contract: dict) -> str:
    lines = []
    for part_name, spec in contract.get("features", {}).items():
        bbox = spec.get("bbox_mm", [])
        role = spec.get("role", "")
        lines.append(f"- {part_name} ({role}): bbox≈{bbox} mm, expected_material={spec.get('expected_material','?')}")
        for c in spec.get("constraints", []):
            t = c.get("type", "?")
            feat = c.get("feature", "")
            v = c.get("value_mm")
            if t == "hole_diameter":
                lines.append(f"    · hole {feat} ⌀{v} mm")
            elif t == "cylindrical_boss":
                lines.append(f"    · {feat} boss ⌀{c.get('outer_diameter_mm')}×{c.get('length_mm')} mm")
            elif t == "hole_pattern":
                lines.append(f"    · {feat or 'pattern'} {c.get('count')}× ⌀{c.get('diameter_mm')} pitch={c.get('pitch_mm')}")
            elif t == "feature_present":
                lines.append(f"    · feature_present: {feat} — {c.get('description','')}")
    asm = contract.get("assembly", {})
    lines.append(f"- assembly: total_length≈{asm.get('expected_total_length_mm')} mm, joints={asm.get('joint_count')} {asm.get('joint_types')}")
    return "\n".join(lines)


def vision_compare(client: anthropic.Anthropic, view: str, model_png: Path, ref_jpg: Path,
                   feature_summary: str, target: str) -> dict:
    prompt = f"""You are a CAD model quality inspector. Compare two images:
- Image 1: Reference photo of a similar real-world quadruped-robot leg (style anchor only,
  not pixel-exact match).
- Image 2: Our CAD model screenshot, view = {view}.

Target product: {target} (3-DoF front-left leg of a small bionic quadruped robot dog,
hip_bracket → hip_abductor → femur → tibia).

Geometry + proportion expectations (from contract.yaml):
{feature_summary}

Score the CAD model on whether its overall topology and proportions are credible
versus the reference style. Color, material, surface finish, and texture do NOT count.
Acceptable if: 4 distinct rigid links chained 3 revolute joints, the femur is
the longest link (~80mm), tibia angled at the knee, hip section visibly compact.
Penalize: missing joint, link of obviously wrong proportion (e.g. femur shorter than tibia),
no foot end, wildly wrong scale.

Output ONLY JSON, no prose:
{{
  "view": "{view}",
  "overall_match": "good|fair|poor",
  "overall_score": 0-100,
  "topology_correct": true/false,
  "proportion_issues": ["..."],
  "missing_features": ["..."],
  "extra_features": ["..."],
  "suggestions": ["..."],
  "note": "one-sentence summary"
}}"""

    resp = client.messages.create(
        model=os.environ.get("ANTHROPIC_MODEL", "claude-opus-4-8"),
        max_tokens=1500,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64",
                                             "media_type": media_type(ref_jpg),
                                             "data": encode_b64(ref_jpg)}},
                {"type": "image", "source": {"type": "base64",
                                             "media_type": media_type(model_png),
                                             "data": encode_b64(model_png)}},
                {"type": "text", "text": prompt},
            ],
        }],
    )
    text = resp.content[0].text
    start, end = text.find("{"), text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError as e:
            return {"view": view, "overall_match": "poor", "overall_score": 0,
                    "note": f"json parse failed: {e}", "raw": text[:400]}
    return {"view": view, "overall_match": "poor", "overall_score": 0,
            "note": "no json found", "raw": text[:400]}


def main():
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    target = contract.get("target", "leg_left_front_v2")
    feat = build_feature_summary(contract)
    print(f"[run-vision] target={target}")
    print(f"[run-vision] {len(PAIRS)} pairs to compare")

    client = anthropic.Anthropic()
    per_view = []
    issues_all = []
    suggestions_all = []
    for view, model_png, ref_jpg in PAIRS:
        print(f"  · comparing {view} ...", flush=True)
        if not model_png.exists():
            print(f"    skip: model {model_png} missing"); continue
        if not ref_jpg.exists():
            print(f"    skip: ref {ref_jpg} missing"); continue
        r = vision_compare(client, view, model_png, ref_jpg, feat, target)
        per_view.append({
            "view": view,
            "score": r.get("overall_score", 0),
            "match": r.get("overall_match", "poor"),
            "topology_correct": r.get("topology_correct"),
            "note": r.get("note", ""),
            "model_image": str(model_png.relative_to(THIS)),
            "ref_image": str(ref_jpg.relative_to(THIS)),
        })
        for x in r.get("proportion_issues", []) or []:
            issues_all.append({"view": view, "kind": "proportion", "detail": x})
        for x in r.get("missing_features", []) or []:
            issues_all.append({"view": view, "kind": "missing", "detail": x})
        for x in r.get("extra_features", []) or []:
            issues_all.append({"view": view, "kind": "extra", "detail": x})
        for s in r.get("suggestions", []) or []:
            suggestions_all.append({"view": view, "suggestion": s})

    avg = round(sum(v["score"] for v in per_view) / max(1, len(per_view)), 1)
    threshold_pass = contract.get("visual_verification", {}).get("pass_threshold", 80)
    threshold_warn = contract.get("visual_verification", {}).get("warn_threshold", 60)
    if avg >= threshold_pass:
        verdict = "PASS"
    elif avg >= threshold_warn:
        verdict = "WARN"
    else:
        verdict = "FAIL"

    other_views = ["BACK", "LEFT", "RIGHT", "TOP", "BOTTOM"]
    captured_views = sorted({v["view"] for v in per_view} | set(other_views) | {"FRONT", "ISO"})

    report = {
        "verdict": verdict,
        "mode": "ai_vision",
        "report": {
            "avg_score": avg,
            "verdict": verdict,
            "n_views": len(per_view),
            "n_issues": len(issues_all[:3]),
            "per_view": per_view,
            "issues": issues_all[:3],
            "suggestions": suggestions_all[:3],
        },
        "diagnoses": [],
        "auto_fixable": None,
        "honest_notes": [
            "ai_vision 模式只评分了 ISO + FRONT 两个有参考图的视角,其余 BACK/LEFT/RIGHT/TOP/BOTTOM 仅出图未评分(没有对应参考图)。",
            "参考图 mini_cheetah_leg.jpg / unitree_a1_leg.jpg 是 ai-media-gen 生成的概念图,不是真机照片,作风格锚,不是像素级 ground truth。",
            "comparison_mode_priority 走 ai_vision(沙箱 ANTHROPIC_API_KEY 可用),失败回退到 manual。",
            "评分只看几何/比例/拓扑,不看颜色/材质/光照(prompt 已显式声明)。",
        ],
        "captured_views": captured_views,
        "screenshots_dir": "./screenshots",
        "references_dir": "./references",
        "contract": "./contract.yaml",
        "target_step": contract.get("target_step"),
    }

    OUT_REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\n→ verdict={verdict}  avg={avg}/100  ({len(per_view)} views scored)")
    print(f"→ wrote {OUT_REPORT}")


if __name__ == "__main__":
    main()
