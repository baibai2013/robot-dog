/* cal_check.h — 启动期 calibration_hash 校验(LF-FW-6)。
 *
 * 实现规范:`shared/leg-calibration-sop.md` v0.2 §3.3 / §5(二进制 canonical
 * blob → SHA256 → 64-char hex,wire 上 strip "sha256:" 前缀只发 hex)
 * + `shared/leg-calibration-sop-firmware-contract.md` §3 双签算法。
 *
 * 时序:
 *   1. firmware boot → 进入 WAIT_CAL_HASH 状态(FOC disabled,LED 黄)
 *   2. 主控通过 CAN-FD frame_id=0x010 (CALIB_HASH_BCAST) 广播 yaml hash
 *      payload:64 字节 ASCII hex(strip 掉 yaml 里 "sha256:" 前缀)
 *   3. firmware 调 cal_check_verify(runtime_hex, len) 与编译期 EXPECTED_CALIB_HASH_HEX 比对
 *   4. 一致 → RUN(LED 绿);不一致 → LATCH(拒绝任何关节命令,周期上报错误码)
 *   5. 4 秒(SOP §5.2)未收到广播 → ECAL_HASH_TIMEOUT,同 LATCH
 *
 * 安全不变量:函数返回 E_OK 之外的任何值,主调用方必须把整机切到 LATCH 状态,
 * 不允许下发任何关节命令。LATCH 解除只能靠重启(标定/重烤后)。
 */
#ifndef CAL_CHECK_H_
#define CAL_CHECK_H_

#include <stdint.h>
#include <stddef.h>

#include "error_codes.h"

#ifdef __cplusplus
extern "C" {
#endif

/* 校验主控下发的 hash hex 与编译期常量是否一致。
 *
 * @param runtime_hash_hex   主控发来的 64-char ASCII hex(无 "sha256:" 前缀)
 * @param len                字节数,必须 == 64
 * @return  E_OK                  hash 一致,允许 LATCH → RUN
 *          ECAL_NULL_PTR         runtime_hash_hex == NULL
 *          ECAL_HASH_LEN_BAD     len != 64
 *          ECAL_HASH_MISMATCH    hex 字符不一致 — 必须拒绝起步
 *
 * 注:CAN-FD 收到的 payload 若带 "sha256:" 前缀,由调用层 strip 后传入本函数。
 *     大小写敏感(SOP §3.3 规定小写 hex);若主控发大写,调用层做 tolower 后传入。
 */
fw_err_t cal_check_verify(const char *runtime_hash_hex, size_t len);

/* 取编译期 hash hex 字符串(64 字符,只读)— 供日志/上报使用 */
const char *cal_check_compiled_hash_hex(void);

#ifdef __cplusplus
}
#endif

#endif /* CAL_CHECK_H_ */
