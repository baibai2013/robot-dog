"""LF-FW-6 hash 算法对照测试(SOP v0.2 §3.3 二进制 canonical 版)。

目的:
  1. 覆盖 SOP §3.3.4 测试向量 VEC-1/2/3(byte-equal 双签准备)
  2. 跑 SOP §6 现场测试 vector(T1 一致 / T6 fixture 改 / T7 round 边界 + clamp/几何 改)
  3. 端到端校验:dev_calibration_stub.yaml → gen_cal_hash → cal_hash.gen.h 一致

跑法(domains/firmware/ 目录下):
  python output/LF-FW-6/test_hash_algorithm.py

注:旧版 SOP v0.1 JSON canonical + spec_version 追加方案已**作废**,
本文件不再保留 reference 函数对照(SOP v0.2 算法即唯一真值,gen_cal_hash.py
本身的 build_canonical_blob 就是 reference;固件离线工具按 SOP §3.3 复现即可)。
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve()
FIRMWARE_ROOT = HERE.parent.parent.parent
sys.path.insert(0, str(FIRMWARE_ROOT))

from algo.gen_cal_hash import (  # noqa: E402
    VEC1_INPUTS,
    _load_yaml,
    calibration_hash,
    extract_hash_inputs,
)


def main() -> int:
    fail = 0

    def check(cond: bool, name: str):
        nonlocal fail
        if cond:
            print(f"ok:   {name}")
        else:
            print(f"FAIL: {name}")
            fail += 1

    # === VEC-1: baseline 输入 deterministic ===
    h1, blob1 = calibration_hash(**VEC1_INPUTS)
    h1b, blob1b = calibration_hash(**VEC1_INPUTS)
    check(h1 == h1b and blob1 == blob1b,
          f"VEC-1 deterministic: {h1[:24]}...")
    check(len(blob1) == 32 + len(VEC1_INPUTS["fixture_serial"]),
          f"VEC-1 blob 长度 == 32+{len(VEC1_INPUTS['fixture_serial'])}")

    # === VEC-2: zero_abd 改第 4 位有效数字(f32 全精度,bit 必变) ===
    inp2 = dict(VEC1_INPUTS); inp2["zero_abd"] = -0.0501
    h2, _ = calibration_hash(**inp2)
    check(h2 != h1, "VEC-2 zero_abd -0.05 → -0.0501 → hash 变")

    # === VEC-3: clamp_knee 上限 88 → 89 ===
    inp3 = dict(VEC1_INPUTS); inp3["clamp_knee"] = (5, 89)
    h3, _ = calibration_hash(**inp3)
    check(h3 != h1, "VEC-3 clamp_knee [5,88] → [5,89] → hash 变")

    # === SOP §6 T1: 同一份输入算两次 = byte-equal(已被 VEC-1 deterministic 覆盖)
    # === SOP §6 T6: fixture_serial 改 → hash 变 ===
    inp_fix = dict(VEC1_INPUTS); inp_fix["fixture_serial"] = "CAL-LFv2-002"
    h_fix, _ = calibration_hash(**inp_fix)
    check(h_fix != h1, "T6 fixture_serial CAL-LFv2-001 → 002 → hash 变")

    # === SOP §6 T7 边界:零位浮点远超 f32 精度 → 同一 f32 表示 ===
    # f32 精度约 1e-7 量级;-0.08 与 -0.08 + 1e-9 在 f32 下 round 到同一 bit 模式
    import struct
    f32_eps = lambda x: struct.unpack("<f", struct.pack("<f", x))[0]
    inp_t7a = dict(VEC1_INPUTS); inp_t7a["zero_knee"] = -0.08
    inp_t7b = dict(VEC1_INPUTS); inp_t7b["zero_knee"] = -0.08 + 1e-9
    # 验证 f32 截断后两值相等
    check(f32_eps(-0.08) == f32_eps(-0.08 + 1e-9),
          "T7 pre-cond: -0.08 与 -0.08+1e-9 在 f32 截断后等同")
    h_t7a, _ = calibration_hash(**inp_t7a)
    h_t7b, _ = calibration_hash(**inp_t7b)
    check(h_t7a == h_t7b,
          "T7 零位扰动 < f32 epsilon → hash 不变(避免标定噪声触发误报)")

    # === 几何主链改触发 hash 变(SOP §10.2 review 的核心保证)===
    inp_geom = dict(VEC1_INPUTS); inp_geom["L1_mm"] = 81
    h_geom, _ = calibration_hash(**inp_geom)
    check(h_geom != h1,
          "L1 80 → 81 mm → hash 变(改 link 长度必须重烤固件)")

    inp_pivot = dict(VEC1_INPUTS); inp_pivot["knee_pivot_x_mm"] = 81
    h_pivot, _ = calibration_hash(**inp_pivot)
    check(h_pivot != h1,
          "knee_pivot_x 80 → 81 mm → hash 变")

    # === clamp 改触发 hash 变 ===
    inp_cabd = dict(VEC1_INPUTS); inp_cabd["clamp_abd"] = (-25, 20)
    h_cabd, _ = calibration_hash(**inp_cabd)
    check(h_cabd != h1, "clamp_abd 下限改 → hash 变(防 clamp 偷改)")

    # === 端到端:dev_calibration_stub.yaml → gen_cal_hash 输出 ⊆ cal_hash.gen.h ===
    stub = HERE.parent / "dev_calibration_stub.yaml"
    if stub.exists():
        doc = _load_yaml(stub)
        inputs = extract_hash_inputs(doc)
        h_e2e, _ = calibration_hash(**inputs)
        gen_h_path = FIRMWARE_ROOT / "src" / "cal_hash.gen.h"
        if gen_h_path.exists():
            gen_text = gen_h_path.read_text()
            check(h_e2e in gen_text,
                  f"e2e: stub yaml hash 出现在 cal_hash.gen.h: {h_e2e[:24]}...")
        else:
            print("note: cal_hash.gen.h 尚未生成,跳过 e2e 检查")
    else:
        print("note: dev_calibration_stub.yaml 不存在,跳过 e2e 检查")

    if fail:
        print(f"\n{fail} FAILURE(S)")
        return 1
    print("\nALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
