/* GENERATED — DO NOT EDIT.
 * 由 domains/firmware/algo/gen_cal_hash.py 在编译期生成。
 *
 * 算法见 shared/leg-calibration-sop.md v0.2 §3.3(二进制 canonical,13 字段)。
 *
 * 输入:
 *   yaml             = output/LF-FW-6/dev_calibration_stub.yaml
 *   fixture_serial   = CAL-LFv2-DEV
 *   zero_offsets_deg = abd=-0.0500 pitch=+0.1200 knee=-0.0800
 *   geometry_mm      = L0=25 L1=80 L2=70 knee_pivot_x=80
 *   clamp_deg        = abd=[-20, 20] pitch=[-30, 30] knee=[5, 88]
 *
 * 改 yaml 任意进 hash 字段 → 必须重跑本脚本 → 必须重烤固件,
 * 否则启动期 ECAL_HASH_MISMATCH (0x1001)。
 */
#ifndef CAL_HASH_GEN_H_
#define CAL_HASH_GEN_H_

#include <stdint.h>

/* 完整字符串(与 yaml.calibration.calibration_hash 同格式,带 sha256: 前缀) */
#define EXPECTED_CALIB_HASH      "sha256:65fd100e01a1c1809049cf5df78bce1efc97f64fdb6aad6cdf1f897a5231c90f"

/* 仅 hex(64 字符,运行时收 CAN-FD 0x010 帧后 strip prefix 再比对) */
#define EXPECTED_CALIB_HASH_HEX  "65fd100e01a1c1809049cf5df78bce1efc97f64fdb6aad6cdf1f897a5231c90f"
#define EXPECTED_CALIB_HASH_LEN  64

/* 字节展开,32 B,主控 / 子 MCU 用 memcmp 即可 */
#define CAL_HASH_LEN 32
static const uint8_t CAL_HASH_BYTES[CAL_HASH_LEN] = {
    0x65, 0xfd, 0x10, 0x0e, 0x01, 0xa1, 0xc1, 0x80, 0x90, 0x49, 0xcf, 0x5d, 0xf7, 0x8b, 0xce, 0x1e, 0xfc, 0x97, 0xf6, 0x4f, 0xdb, 0x6a, 0xad, 0x6c, 0xdf, 0x1f, 0x89, 0x7a, 0x52, 0x31, 0xc9, 0x0f
};

#endif /* CAL_HASH_GEN_H_ */
