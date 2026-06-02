/* cal_check.c — 启动期 calibration_hash 校验实现(LF-FW-6)。
 *
 * 编译期 hash 来自 cal_hash.gen.h,由 domains/firmware/algo/gen_cal_hash.py
 * 在 build 前生成(PlatformIO extra_scripts 钩子,LF-FW-2 接进去)。
 * 算法:二进制 canonical blob SHA256(SOP v0.2 §3.3 / contract §3)
 * → wire 上 64-char hex(主控发 0x010 帧时 strip "sha256:" 前缀)。
 */
#include "cal_check.h"

#include "cal_hash.gen.h"

#include <stdint.h>
#include <stddef.h>

#define CAL_HASH_HEX_LEN ((size_t)EXPECTED_CALIB_HASH_LEN)

const char *cal_check_compiled_hash_hex(void) {
    return EXPECTED_CALIB_HASH_HEX;
}

fw_err_t cal_check_verify(const char *runtime_hash_hex, size_t len) {
    if (runtime_hash_hex == NULL) {
        return ECAL_NULL_PTR;
    }
    if (len != CAL_HASH_HEX_LEN) {
        return ECAL_HASH_LEN_BAD;
    }

    /* 常时间字符比较:对每字节做 XOR 累加,不做提前 return。
     * 单纯洁癖 — 本场景没攻击面,但常时间成本几乎为零。 */
    uint8_t diff = 0;
    for (size_t i = 0; i < CAL_HASH_HEX_LEN; ++i) {
        diff |= (uint8_t)(((uint8_t)runtime_hash_hex[i])
                          ^ ((uint8_t)EXPECTED_CALIB_HASH_HEX[i]));
    }
    if (diff != 0) {
        return ECAL_HASH_MISMATCH;
    }
    return E_OK;
}
