/* test_cal_check.c — host-side sanity test for cal_check_verify.
 *
 * 编译:
 *   cd domains/firmware
 *   mkdir -p output/LF-FW-6/build
 *   TMPDIR=output/LF-FW-6/build cc -std=c99 -Wall -Wextra \
 *       -I src \
 *       output/LF-FW-6/test_cal_check.c src/cal_check.c \
 *       -o output/LF-FW-6/build/test_cal_check
 *   output/LF-FW-6/build/test_cal_check
 *
 * 不依赖 ESP32 / Arduino,纯标准 C99,目的是在 dev 机上证明逻辑正确。
 * 真正的板上验证 LF-FW-2/4 接 PlatformIO 后再做。
 *
 * SOP §6 测试 vector 对应:
 *   T1 (一致 hash) → check #1
 *   T6 (fixture_serial 改 → hash 变) → check #2 (1-char-flip)
 */
#include "cal_check.h"
#include "cal_hash.gen.h"

#include <stdio.h>
#include <string.h>

#define HEX_LEN 64

static int g_fail = 0;

#define CHECK(cond, msg) do {                                       \
    if (!(cond)) { printf("FAIL: %s\n", (msg)); g_fail++; }         \
    else         { printf("ok:   %s\n", (msg)); }                   \
} while (0)

int main(void) {
    char buf[HEX_LEN + 1];

    /* 1. 与编译期常量逐字符相同 → E_OK (SOP T1) */
    memcpy(buf, EXPECTED_CALIB_HASH_HEX, HEX_LEN);
    buf[HEX_LEN] = '\0';
    CHECK(cal_check_verify(buf, HEX_LEN) == E_OK,
          "T1 matching hash → E_OK");

    /* 2. 末位字符翻 → ECAL_HASH_MISMATCH */
    memcpy(buf, EXPECTED_CALIB_HASH_HEX, HEX_LEN);
    buf[HEX_LEN - 1] = (buf[HEX_LEN - 1] == '0') ? '1' : '0';
    CHECK(cal_check_verify(buf, HEX_LEN) == ECAL_HASH_MISMATCH,
          "1-char-flip last → ECAL_HASH_MISMATCH");

    /* 3. 首字符差 → ECAL_HASH_MISMATCH (SOP T6 同义:hash 内容任一字节不同) */
    memcpy(buf, EXPECTED_CALIB_HASH_HEX, HEX_LEN);
    buf[0] = (buf[0] == 'a') ? 'b' : 'a';
    CHECK(cal_check_verify(buf, HEX_LEN) == ECAL_HASH_MISMATCH,
          "T6 1-char-flip first → ECAL_HASH_MISMATCH");

    /* 4. 全零字符 → ECAL_HASH_MISMATCH (除非 EXPECTED 也全 0,概率 ≈ 0) */
    memset(buf, '0', HEX_LEN);
    CHECK(cal_check_verify(buf, HEX_LEN) == ECAL_HASH_MISMATCH,
          "all-'0' string → ECAL_HASH_MISMATCH");

    /* 5. NULL 指针 → ECAL_NULL_PTR */
    CHECK(cal_check_verify(NULL, HEX_LEN) == ECAL_NULL_PTR,
          "NULL ptr → ECAL_NULL_PTR");

    /* 6. 长度错误 → ECAL_HASH_LEN_BAD */
    CHECK(cal_check_verify(buf, 63) == ECAL_HASH_LEN_BAD,
          "len=63 → ECAL_HASH_LEN_BAD");
    CHECK(cal_check_verify(buf, 65) == ECAL_HASH_LEN_BAD,
          "len=65 → ECAL_HASH_LEN_BAD");
    CHECK(cal_check_verify(buf, 32) == ECAL_HASH_LEN_BAD,
          "len=32 (旧 binary 格式) → ECAL_HASH_LEN_BAD");

    /* 7. compiled_hash hex 指针非空且都在 [0-9a-f] */
    const char *p = cal_check_compiled_hash_hex();
    CHECK(p != NULL, "compiled_hash_hex() != NULL");
    int hex_ok = 1;
    for (int i = 0; i < HEX_LEN; ++i) {
        char c = p[i];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) {
            hex_ok = 0;
            printf("    bad hex char at %d: 0x%02x\n", i, (unsigned)c);
            break;
        }
    }
    CHECK(hex_ok, "compiled_hash_hex() all chars in [0-9a-f]");

    /* 8. EXPECTED_CALIB_HASH 完整字符串带 "sha256:" 前缀 */
    CHECK(strncmp(EXPECTED_CALIB_HASH, "sha256:", 7) == 0,
          "EXPECTED_CALIB_HASH starts with 'sha256:'");
    CHECK(strlen(EXPECTED_CALIB_HASH) == 7 + HEX_LEN,
          "EXPECTED_CALIB_HASH length == 71 (7 prefix + 64 hex)");

    /* 9. EXPECTED_CALIB_HASH 后 64 字节 == EXPECTED_CALIB_HASH_HEX */
    CHECK(memcmp(&EXPECTED_CALIB_HASH[7], EXPECTED_CALIB_HASH_HEX, HEX_LEN) == 0,
          "EXPECTED_CALIB_HASH suffix == EXPECTED_CALIB_HASH_HEX");

    if (g_fail) {
        printf("\n%d FAILURE(S)\n", g_fail);
        return 1;
    }
    printf("\nALL PASS (compiled hash hex = %s)\n", EXPECTED_CALIB_HASH_HEX);
    return 0;
}
