"""编译期 calibration_hash 生成器(LF-FW-6 / SOP v0.2 对齐版)。

算法基线:`shared/leg-calibration-sop.md` v0.2 §3.3 — 二进制 canonical
(f32_le 三关节零位 + i16_le 几何主链 + i16_le 软限位 + ASCII fixture_serial,
13 字段),与 `shared/leg-calibration-sop-firmware-contract.md` §3 一致。

旧版 JSON canonical + 4 位 round + spec_version 已**作废**(SOP v0.1 方案):
SOP v0.2 §3.3 采纳 firmware contract §3 后,几何主链 (L0/L1/L2/pivot) 与
clamp 全部进 hash,改 link 长度或 clamp 自然让 hash 变 →
ECAL_HASH_MISMATCH 兜底,无需再追加 spec_version 字段。

字段集(逐字段对应 SOP §3.3.1 表格):
  joints.hip_abduction.zero_position.motor_deg              f32 LE  4 B
  joints.hip_pitch.zero_position.motor_deg                  f32 LE  4 B
  joints.knee.zero_position.motor_deg                       f32 LE  4 B
  links.hip_abductor.length_mm                              i16 LE  2 B
  links.femur.length_mm                                     i16 LE  2 B
  links.tibia.length_mm                                     i16 LE  2 B
  joints.knee.pivot_xyz_mm[0]                               i16 LE  2 B
  joint_clamps.hip_abduction.clamp_deg[0..1]                i16 LE  4 B
  joint_clamps.hip_pitch.clamp_deg_motor[0..1]              i16 LE  4 B
  joint_clamps.knee.clamp_deg[0..1]                         i16 LE  4 B
  calibration.fixture_serial                                ASCII   ≤32 B

定长部分 32 B + fixture_serial 长度 S → blob 总长 32+S → SHA256 → 64 hex。

⚠️ 本脚本采用的 zero_offsets_deg 字段路径与 firmware contract §2 略有差别:
  contract 写的是 `joints.<j>.zero_position.motor_deg`,SOP §3.3.1 也是这个路径,
  但 SOP §3.2 实际把标定结果落到 `calibration.zero_offsets_deg.<j>` 字段。
  解析顺序:优先 `calibration.zero_offsets_deg.<j>`(SOP §3.2 实测落点),
  fallback `joints.<j>.zero_position.motor_deg`(spec 字段集出处)。
  两边数值在 --commit 流程里同步刷,对哈希结果不应该有差异。

用法:
    # 基于 yaml 真值生成 cal_hash.gen.h(--commit 流程末尾调用)
    python gen_cal_hash.py \
        --yaml ../../mechanical/specs/leg-geometry.yaml \
        --out  ../src/cal_hash.gen.h

    # 跑 VEC-1/2/3 自检(byte-equal 验证,固件离线工具上线前必跑)
    python gen_cal_hash.py --selftest

强制约束(SOP §5.1):
  yaml 必须有 calibration: section 且 fixture_serial / zero_offsets_deg 完整;
  否则脚本失败退码 != 0,build 系统据此终止编译,不允许烤"裸固件"。
"""
from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path
from typing import Any


# ────────────────────────────────────────────────────────────
# 1. 极简 YAML 子集解析(PyYAML 不可用时 fallback)
# ────────────────────────────────────────────────────────────
def _parse_scalar(s: str):
    s = s.strip()
    if s.startswith('"') and s.endswith('"'):
        return s[1:-1]
    if s.startswith("'") and s.endswith("'"):
        return s[1:-1]
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        pass
    return s


def _parse_inline_list(s: str) -> list:
    inner = s.strip()
    if not (inner.startswith("[") and inner.endswith("]")):
        raise ValueError(f"not an inline list: {s!r}")
    inner = inner[1:-1].strip()
    if not inner:
        return []
    return [_parse_scalar(p) for p in inner.split(",")]


def _strip_comment(line: str) -> str:
    out = []
    in_str = None
    for ch in line:
        if in_str:
            if ch == in_str:
                in_str = None
            out.append(ch)
        else:
            if ch in ('"', "'"):
                in_str = ch
                out.append(ch)
            elif ch == "#":
                break
            else:
                out.append(ch)
    return "".join(out).rstrip()


def _load_yaml(path: Path) -> dict:
    """优先 PyYAML;缺失则用本子集解析(够覆盖 leg-geometry.yaml 的 dict + inline list)。"""
    try:
        import yaml  # type: ignore
        with path.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except ImportError:
        pass

    text = path.read_text(encoding="utf-8")
    root: dict = {}
    stack: list[tuple[int, dict]] = [(-1, root)]
    skip_block_until_indent: int | None = None

    for raw in text.splitlines():
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        indent = len(raw) - len(raw.lstrip(" "))

        if skip_block_until_indent is not None:
            if indent > skip_block_until_indent:
                continue
            skip_block_until_indent = None

        while stack and stack[-1][0] >= indent:
            stack.pop()
        if not stack:
            stack = [(-1, root)]
        parent = stack[-1][1]

        line = stripped.strip()
        if line.startswith("- "):
            skip_block_until_indent = indent
            continue
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip()
        val = val.strip()

        if val == "" or val == "|":
            if val == "|":
                skip_block_until_indent = indent
                continue
            new_dict: dict = {}
            parent[key] = new_dict
            stack.append((indent, new_dict))
        elif val.startswith("["):
            parent[key] = _parse_inline_list(val)
        else:
            parent[key] = _parse_scalar(val)

    return root


# ────────────────────────────────────────────────────────────
# 2. canonical blob 构造(SOP §3.3 / contract §3)
# ────────────────────────────────────────────────────────────
def build_canonical_blob(
    zero_abd: float, zero_pitch: float, zero_knee: float,
    L0_mm: int, L1_mm: int, L2_mm: int, knee_pivot_x_mm: int,
    clamp_abd: tuple[int, int],
    clamp_pitch_motor: tuple[int, int],
    clamp_knee: tuple[int, int],
    fixture_serial: str,
) -> bytes:
    if not isinstance(fixture_serial, str):
        raise TypeError(f"fixture_serial 必须 str: {type(fixture_serial)}")
    if not fixture_serial.isascii():
        raise ValueError(f"fixture_serial 必须 ASCII: {fixture_serial!r}")
    if len(fixture_serial) > 32:
        raise ValueError(f"fixture_serial 长度 ≤32: 实际 {len(fixture_serial)}")

    blob = b""
    # 三关节零位 motor_deg(f32 LE,12 B)
    blob += struct.pack("<fff",
                        float(zero_abd), float(zero_pitch), float(zero_knee))
    # 几何 mm(i16 LE,8 B)
    blob += struct.pack("<hhhh",
                        int(L0_mm), int(L1_mm), int(L2_mm),
                        int(knee_pivot_x_mm))
    # clamp deg(i16 LE,12 B)
    blob += struct.pack("<hh", int(clamp_abd[0]),         int(clamp_abd[1]))
    blob += struct.pack("<hh", int(clamp_pitch_motor[0]), int(clamp_pitch_motor[1]))
    blob += struct.pack("<hh", int(clamp_knee[0]),        int(clamp_knee[1]))
    # fixture_serial(ASCII,无 padding)
    blob += fixture_serial.encode("ascii")
    return blob


def calibration_hash(*args, **kwargs) -> tuple[str, bytes]:
    """返回 (sha256:<64hex>, canonical_blob)。参数透传 build_canonical_blob。"""
    blob = build_canonical_blob(*args, **kwargs)
    return "sha256:" + hashlib.sha256(blob).hexdigest(), blob


# ────────────────────────────────────────────────────────────
# 3. yaml → canonical 字段抽取
# ────────────────────────────────────────────────────────────
def _extract_zero_offsets(doc: dict) -> tuple[float, float, float]:
    """优先 calibration.zero_offsets_deg(SOP §3.2 实测落点);
    fallback joints.<j>.zero_position.motor_deg(spec 字段)。"""
    cal = doc.get("calibration") or {}
    zo = cal.get("zero_offsets_deg")
    if isinstance(zo, dict) and all(k in zo for k in ("hip_abduction", "hip_pitch", "knee")):
        return float(zo["hip_abduction"]), float(zo["hip_pitch"]), float(zo["knee"])

    joints = doc.get("joints") or {}
    try:
        return (
            float(joints["hip_abduction"]["zero_position"]["motor_deg"]),
            float(joints["hip_pitch"]["zero_position"]["motor_deg"]),
            float(joints["knee"]["zero_position"]["motor_deg"]),
        )
    except (KeyError, TypeError):
        raise SystemExit(
            "[gen_cal_hash] yaml 既无 calibration.zero_offsets_deg 也无 "
            "joints.<j>.zero_position.motor_deg。\n"
            "    SOP §5.1:未标定不允许出固件。请先跑 SOP §2 标定流程。"
        )


def extract_hash_inputs(doc: dict) -> dict[str, Any]:
    """把 yaml 拍扁成 build_canonical_blob 参数。"""
    cal = doc.get("calibration") or {}
    fixture = cal.get("fixture_serial")
    if not fixture:
        raise SystemExit(
            "[gen_cal_hash] yaml.calibration.fixture_serial 必须存在(SOP §3.2)。"
        )

    z_abd, z_pitch, z_knee = _extract_zero_offsets(doc)

    links = doc.get("links") or {}
    joints = doc.get("joints") or {}
    clamps = doc.get("joint_clamps") or {}
    try:
        L0 = links["hip_abductor"]["length_mm"]
        L1 = links["femur"]       ["length_mm"]
        L2 = links["tibia"]       ["length_mm"]
        knee_pivot = joints["knee"]["pivot_xyz_mm"][0]
        clamp_abd     = clamps["hip_abduction"]["clamp_deg"]
        clamp_pitch_m = clamps["hip_pitch"    ]["clamp_deg_motor"]
        clamp_knee    = clamps["knee"         ]["clamp_deg"]
    except (KeyError, TypeError, IndexError) as e:
        raise SystemExit(f"[gen_cal_hash] yaml 字段缺失或类型错误:{e}")

    return dict(
        zero_abd=z_abd, zero_pitch=z_pitch, zero_knee=z_knee,
        L0_mm=L0, L1_mm=L1, L2_mm=L2,
        knee_pivot_x_mm=knee_pivot,
        clamp_abd=tuple(clamp_abd),
        clamp_pitch_motor=tuple(clamp_pitch_m),
        clamp_knee=tuple(clamp_knee),
        fixture_serial=fixture,
    )


# ────────────────────────────────────────────────────────────
# 4. cal_hash.gen.h 渲染
# ────────────────────────────────────────────────────────────
def render_header(full_hash: str, hex_only: str, yaml_path: str,
                  inputs: dict) -> str:
    bytes_lit = ", ".join(f"0x{int(hex_only[i:i+2], 16):02x}"
                          for i in range(0, 64, 2))
    return f"""/* GENERATED — DO NOT EDIT.
 * 由 domains/firmware/algo/gen_cal_hash.py 在编译期生成。
 *
 * 算法见 shared/leg-calibration-sop.md v0.2 §3.3(二进制 canonical,13 字段)。
 *
 * 输入:
 *   yaml             = {yaml_path}
 *   fixture_serial   = {inputs['fixture_serial']}
 *   zero_offsets_deg = abd={inputs['zero_abd']:+.4f} pitch={inputs['zero_pitch']:+.4f} knee={inputs['zero_knee']:+.4f}
 *   geometry_mm      = L0={inputs['L0_mm']} L1={inputs['L1_mm']} L2={inputs['L2_mm']} knee_pivot_x={inputs['knee_pivot_x_mm']}
 *   clamp_deg        = abd={list(inputs['clamp_abd'])} pitch={list(inputs['clamp_pitch_motor'])} knee={list(inputs['clamp_knee'])}
 *
 * 改 yaml 任意进 hash 字段 → 必须重跑本脚本 → 必须重烤固件,
 * 否则启动期 ECAL_HASH_MISMATCH (0x1001)。
 */
#ifndef CAL_HASH_GEN_H_
#define CAL_HASH_GEN_H_

#include <stdint.h>

/* 完整字符串(与 yaml.calibration.calibration_hash 同格式,带 sha256: 前缀) */
#define EXPECTED_CALIB_HASH      "{full_hash}"

/* 仅 hex(64 字符,运行时收 CAN-FD 0x010 帧后 strip prefix 再比对) */
#define EXPECTED_CALIB_HASH_HEX  "{hex_only}"
#define EXPECTED_CALIB_HASH_LEN  64

/* 字节展开,32 B,主控 / 子 MCU 用 memcmp 即可 */
#define CAL_HASH_LEN 32
static const uint8_t CAL_HASH_BYTES[CAL_HASH_LEN] = {{
    {bytes_lit}
}};

#endif /* CAL_HASH_GEN_H_ */
"""


# ────────────────────────────────────────────────────────────
# 5. VEC-1/2/3 自检(SOP §3.3.4)
# ────────────────────────────────────────────────────────────
VEC1_INPUTS = dict(
    zero_abd=-0.05, zero_pitch=+0.12, zero_knee=-0.08,
    L0_mm=40, L1_mm=80, L2_mm=70, knee_pivot_x_mm=80,
    clamp_abd=(-20, 20),
    clamp_pitch_motor=(-30, 30),
    clamp_knee=(5, 88),
    fixture_serial="CAL-LFv2-001",
)


def run_selftest() -> int:
    """跑 VEC-1/2/3,打印每步 hash + canonical_blob hex,失败返非零。"""
    print("=" * 68)
    print("LF-FW-6 / SOP §3.3.4 双向验证 self-test")
    print("=" * 68)

    h1, blob1 = calibration_hash(**VEC1_INPUTS)
    print(f"\n[VEC-1] baseline 输入(SOP §3.3.4):")
    for k, v in VEC1_INPUTS.items():
        print(f"          {k:20s} = {v}")
    print(f"  blob   ({len(blob1)} B) = {blob1.hex()}")
    print(f"  hash             = {h1}")

    # VEC-2: zero_abd 改第 5 位小数 → hash 必变
    inp2 = dict(VEC1_INPUTS); inp2["zero_abd"] = -0.0501
    h2, blob2 = calibration_hash(**inp2)
    print(f"\n[VEC-2] zero_abd: -0.05 → -0.0501(f32 全精度,bit 不同)")
    print(f"  blob   ({len(blob2)} B) = {blob2.hex()}")
    print(f"  hash             = {h2}")
    vec2_ok = h2 != h1
    print(f"  → hash 变化: {'PASS' if vec2_ok else 'FAIL'}")

    # VEC-3: clamp_knee 上限 88 → 89 → hash 必变
    inp3 = dict(VEC1_INPUTS); inp3["clamp_knee"] = (5, 89)
    h3, blob3 = calibration_hash(**inp3)
    print(f"\n[VEC-3] clamp_knee: [5,88] → [5,89]")
    print(f"  blob   ({len(blob3)} B) = {blob3.hex()}")
    print(f"  hash             = {h3}")
    vec3_ok = h3 != h1
    print(f"  → hash 变化: {'PASS' if vec3_ok else 'FAIL'}")

    # 额外健全性:VEC-1 重算两次必须 byte-equal(确定性)
    h1b, _ = calibration_hash(**VEC1_INPUTS)
    determ_ok = h1 == h1b
    print(f"\n[确定性] VEC-1 重算 byte-equal: {'PASS' if determ_ok else 'FAIL'}")

    # blob 总长 = 32 + len(fixture_serial)
    expected_len = 32 + len(VEC1_INPUTS["fixture_serial"])
    blob_len_ok = len(blob1) == expected_len
    print(f"[长度]   blob 长度 == 32 + len(fixture)={expected_len}: "
          f"{'PASS' if blob_len_ok else 'FAIL'}")

    all_ok = vec2_ok and vec3_ok and determ_ok and blob_len_ok
    print("\n" + "=" * 68)
    print(f"总结果: {'PASS — 三向量全过' if all_ok else 'FAIL — 见上方'}")
    print("=" * 68)
    print("\n备注:Python 端基线已建立。固件离线工具(LF-FW-3 子 MCU 选型后)")
    print("      复跑同三组输入,blob/hash byte-equal 即双签通过。")
    return 0 if all_ok else 1


# ────────────────────────────────────────────────────────────
# 6. CLI
# ────────────────────────────────────────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(
        description="编译期 calibration_hash 生成器(SOP v0.2 §3.3 二进制 canonical)"
    )
    ap.add_argument("--yaml", type=Path, help="leg-geometry.yaml 路径")
    ap.add_argument("--out",  type=Path, help="输出 cal_hash.gen.h 路径")
    ap.add_argument("--selftest", action="store_true",
                    help="跑 VEC-1/2/3(SOP §3.3.4),不读 yaml")
    args = ap.parse_args()

    if args.selftest:
        return run_selftest()

    if not args.yaml or not args.out:
        ap.error("除 --selftest 外,--yaml 与 --out 都必填")

    if not args.yaml.exists():
        sys.stderr.write(f"yaml 不存在: {args.yaml}\n")
        return 2

    doc = _load_yaml(args.yaml)
    if not isinstance(doc, dict) or "calibration" not in doc:
        sys.stderr.write(
            "[gen_cal_hash] yaml 缺 calibration: section。\n"
            "    SOP §5.1 要求未标定不允许出固件。\n"
            "    请先跑 SOP §2 标定流程,或开发期手填 calibration: stub。\n"
        )
        return 3

    inputs = extract_hash_inputs(doc)
    full_hash, _blob = calibration_hash(**inputs)
    hex_only = full_hash[len("sha256:"):]

    yaml_hash = (doc.get("calibration") or {}).get("calibration_hash")
    if yaml_hash and yaml_hash != full_hash:
        sys.stderr.write(
            "[gen_cal_hash] WARNING: yaml.calibration.calibration_hash 与本脚本算的不一致。\n"
            f"    yaml: {yaml_hash}\n"
            f"    calc: {full_hash}\n"
            "    可能 yaml 字段被手改未重 commit。继续生成 header,但启动期\n"
            "    会触发 ECAL_HASH_MISMATCH(主控按 yaml 字面值广播)。\n"
        )

    header = render_header(full_hash, hex_only, str(args.yaml), inputs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(header, encoding="utf-8")

    sys.stderr.write(
        f"[gen_cal_hash] yaml={args.yaml} fixture={inputs['fixture_serial']} "
        f"hash={full_hash[:24]}... → {args.out}\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
