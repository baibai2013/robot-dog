"""LF-FW-6 单测 — SOP §3.3.4 VEC-1/2/3 + §6 T1-T7。

跑法:
    cd domains/firmware
    python -m unittest tests.test_calib_hash -v
或:
    python tests/test_calib_hash.py
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

FW_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FW_ROOT))                       # 让 `algo.gen_cal_hash` 可 import
sys.path.insert(0, str(FW_ROOT / "tools"))

from algo.gen_cal_hash import (                        # noqa: E402
    build_canonical_blob, calibration_hash, extract_hash_inputs, VEC1_INPUTS,
)


def _vec1_yaml_doc() -> dict:
    """SOP §3.3.4 VEC-1 等价的 yaml dict(用 extract_hash_inputs 接口跑)。"""
    return {
        "joints": {
            "hip_abduction": {"zero_position": {"motor_deg": -0.05}},
            "hip_pitch":     {"zero_position": {"motor_deg": +0.12}},
            "knee":          {"zero_position": {"motor_deg": -0.08},
                              "pivot_xyz_mm": [80, 0, 0]},
        },
        "links": {
            "hip_abductor": {"length_mm": 40},
            "femur":        {"length_mm": 80},
            "tibia":        {"length_mm": 70},
        },
        "joint_clamps": {
            "hip_abduction": {"clamp_deg":       [-20, 20]},
            "hip_pitch":     {"clamp_deg_motor": [-30, 30]},
            "knee":          {"clamp_deg":       [5, 88]},
        },
        "calibration": {"fixture_serial": "CAL-LFv2-001"},
    }


class TestCanonicalBlobBytes(unittest.TestCase):
    """SOP §3.3.3 参考实现 byte-equal 检查。"""

    def test_blob_layout_vec1(self):
        """VEC-1 blob 字面拆开,逐字段结构核对。"""
        blob = build_canonical_blob(**VEC1_INPUTS)
        # 12 B 三关节 f32 LE
        z_abd, z_pit, z_kne = struct.unpack("<fff", blob[:12])
        self.assertAlmostEqual(z_abd, -0.05, places=6)
        self.assertAlmostEqual(z_pit, +0.12, places=6)
        self.assertAlmostEqual(z_kne, -0.08, places=6)
        # 8 B 几何 i16 LE
        l0, l1, l2, kpx = struct.unpack("<hhhh", blob[12:20])
        self.assertEqual((l0, l1, l2, kpx), (40, 80, 70, 80))
        # 12 B clamp
        c1 = struct.unpack("<hh", blob[20:24])
        c2 = struct.unpack("<hh", blob[24:28])
        c3 = struct.unpack("<hh", blob[28:32])
        self.assertEqual(c1, (-20, 20))
        self.assertEqual(c2, (-30, 30))
        self.assertEqual(c3, (5, 88))
        # ASCII fixture_serial
        self.assertEqual(blob[32:].decode("ascii"), "CAL-LFv2-001")
        self.assertEqual(len(blob), 32 + len("CAL-LFv2-001"))

    def test_fixture_too_long(self):
        bad = dict(VEC1_INPUTS, fixture_serial="X" * 33)
        with self.assertRaises(ValueError):
            build_canonical_blob(**bad)

    def test_fixture_non_ascii(self):
        bad = dict(VEC1_INPUTS, fixture_serial="夹具-001")
        with self.assertRaises(ValueError):
            build_canonical_blob(**bad)


class TestSOP_VEC(unittest.TestCase):
    """SOP §3.3.4 VEC-1 / VEC-2 / VEC-3。"""

    def test_vec1_baseline_deterministic(self):
        h1, _ = calibration_hash(**VEC1_INPUTS)
        h2, _ = calibration_hash(**VEC1_INPUTS)
        self.assertEqual(h1, h2)
        self.assertTrue(h1.startswith("sha256:"))
        self.assertEqual(len(h1) - len("sha256:"), 64)

    def test_vec2_motor_deg_5th_decimal_changes_hash(self):
        h_base, _ = calibration_hash(**VEC1_INPUTS)
        modified = dict(VEC1_INPUTS, zero_abd=-0.0501)        # 5 位尾数
        h_mod, _ = calibration_hash(**modified)
        self.assertNotEqual(h_base, h_mod,
                            "VEC-2: f32 全精度,第 5 位尾数 → hash 必变")

    def test_vec3_clamp_knee_changes_hash(self):
        h_base, _ = calibration_hash(**VEC1_INPUTS)
        modified = dict(VEC1_INPUTS, clamp_knee=(5, 89))
        h_mod, _ = calibration_hash(**modified)
        self.assertNotEqual(h_base, h_mod,
                            "VEC-3: clamp_knee[1] 88→89 → hash 必变")


class TestSOP_T_Vectors(unittest.TestCase):
    """SOP §6 T1-T7。

    T2 / T5 是 firmware 启动期运行时行为,不在本 Python 测试覆盖
    (走 host-side C 测试 / 集成测试,LF-FW-6 后续补)。
    本 file 跑 T1 / T3 / T4 / T6 / T7 的算法侧。
    """

    def test_t1_consistent_hash_passes(self):
        """T1: yaml hash 与编译期 hash 一致 → 起步通过。算法侧:
        同输入两侧重算 → byte-equal。"""
        doc = _vec1_yaml_doc()
        inputs = extract_hash_inputs(doc)
        h_yaml, _ = calibration_hash(**inputs)
        # 模拟"编译期":从同一 doc 再算一次
        h_compile, _ = calibration_hash(**extract_hash_inputs(doc))
        self.assertEqual(h_yaml, h_compile)

    def test_t3_yaml_changed_firmware_stale_mismatches(self):
        """T3: yaml 更新但固件没重烤 → ECAL_HASH_MISMATCH 路径 → 算法侧
        输出两个不同 hash。"""
        doc_a = _vec1_yaml_doc()
        doc_b = _vec1_yaml_doc()
        # yaml 变化:knee 零位 +0.10
        doc_b["joints"]["knee"]["zero_position"]["motor_deg"] = +0.02
        h_a, _ = calibration_hash(**extract_hash_inputs(doc_a))
        h_b, _ = calibration_hash(**extract_hash_inputs(doc_b))
        self.assertNotEqual(h_a, h_b)

    def test_t4_missing_calibration_section(self):
        """T4: yaml 删 calibration: section → ECAL_HASH_MISSING。算法侧:
        extract_hash_inputs 必须 raise SystemExit(SOP §5.1 编译失败语义)。"""
        doc = _vec1_yaml_doc()
        del doc["calibration"]
        with self.assertRaises(SystemExit):
            extract_hash_inputs(doc)

    def test_t6_fixture_serial_change_changes_hash(self):
        """T6: fixture_serial 改 → hash 必变(预期触发 ECAL_HASH_MISMATCH)。"""
        doc_a = _vec1_yaml_doc()
        doc_b = _vec1_yaml_doc()
        doc_b["calibration"]["fixture_serial"] = "CAL-LFv2-002"
        h_a, _ = calibration_hash(**extract_hash_inputs(doc_a))
        h_b, _ = calibration_hash(**extract_hash_inputs(doc_b))
        self.assertNotEqual(h_a, h_b)

    def test_t7_low_order_bit_difference(self):
        """T7(SOP §11.2 选 'firmware 全精度'落地 — 见 §10.5/§11.2 措辞):
        f32 在尾数位级别**任何不同 bit** 都让 hash 变,不存在 round-4 等价类。

        本测试用 SOP §10.5 / §11.2 给出的具体可计算 vector:
            -0.0800 与 -0.0800001 在 f32 不是同 bit pattern → hash 必变。
        若未来 Dave 选择回到 round-4 语义,此 case 应改成 assertEqual。"""
        h_base, _ = calibration_hash(**VEC1_INPUTS)
        modified = dict(VEC1_INPUTS, zero_knee=-0.0800001)
        h_mod, _ = calibration_hash(**modified)
        # f32(-0.0800) 与 f32(-0.0800001) 在 IEEE 754 单精度下 bit 不同
        # 所以 hash 必须不同(SOP §3.3.4 VEC-2 同语义)
        self.assertNotEqual(h_base, h_mod,
                            "T7 / VEC-2: f32 bit 不同 → hash 必变;"
                            "若需要 round-4 等价请改 SOP §3.3 算法")


class TestExtractHashInputs(unittest.TestCase):
    """yaml → canonical 字段抽取的边界 case。"""

    def test_zero_offsets_via_calibration_section(self):
        """SOP §3.2 实测落点 = calibration.zero_offsets_deg。"""
        doc = _vec1_yaml_doc()
        # 把 joints.<j>.zero_position.motor_deg 换成全 0,
        # 同时塞 calibration.zero_offsets_deg(应优先取后者)
        for j in ("hip_abduction", "hip_pitch", "knee"):
            doc["joints"][j]["zero_position"]["motor_deg"] = 0.0
        doc["calibration"]["zero_offsets_deg"] = {
            "hip_abduction": -0.05, "hip_pitch": +0.12, "knee": -0.08,
        }
        inputs = extract_hash_inputs(doc)
        self.assertAlmostEqual(inputs["zero_abd"], -0.05)
        self.assertAlmostEqual(inputs["zero_pitch"], +0.12)
        self.assertAlmostEqual(inputs["zero_knee"], -0.08)

    def test_zero_offsets_fallback_to_joints(self):
        """无 calibration.zero_offsets_deg 时 fallback joints.<j>.zero_position。"""
        doc = _vec1_yaml_doc()                            # 默认就是 fallback 路径
        inputs = extract_hash_inputs(doc)
        self.assertAlmostEqual(inputs["zero_abd"], -0.05)

    def test_no_fixture_serial_fails(self):
        doc = _vec1_yaml_doc()
        del doc["calibration"]["fixture_serial"]
        with self.assertRaises(SystemExit):
            extract_hash_inputs(doc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
