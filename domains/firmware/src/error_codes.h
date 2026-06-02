/* error_codes.h — robot-dog v2 firmware 错误码集中文件。
 *
 * 命名约定:
 *   E<DOMAIN>_<REASON>
 *   段位预留:
 *     0x0000          OK
 *     0x1000-0x1FFF   ECAL_*    标定 / 版本一致性(LF-FW-6)
 *     0x2000-0x2FFF   EIK_*     IK 解算路径(LF-FW-4)
 *     0x3000-0x3FFF   ECAN_*    CAN-FD 通讯(LF-FW-2)
 *     0x4000-0x4FFF   EFOC_*    子 MCU FOC 闭环(LF-FW-3)
 *     0x5000-0x5FFF   EBUS_*    电源 / 母线浪涌
 *     0xF000-0xFFFF   EINT_*    内部断言 / 不可达
 *
 * 数值不复用,新增请追加,不要回填空缺号位。
 */
#ifndef ERROR_CODES_H_
#define ERROR_CODES_H_

#include <stdint.h>

typedef uint16_t fw_err_t;

#define E_OK                    ((fw_err_t)0x0000)

/* —— 标定 / 版本一致性(LF-FW-6,对接 shared/leg-calibration-sop.md §5.4) —— */
#define ECAL_HASH_MISMATCH      ((fw_err_t)0x1001)  /* 主控发的 yaml hash != 编译进固件的 hash */
#define ECAL_HASH_TIMEOUT       ((fw_err_t)0x1002)  /* 启动后 4 s 主控仍未广播 hash(SOP §5.2) */
#define ECAL_HASH_MISSING       ((fw_err_t)0x1003)  /* yaml 中 calibration: section 不存在(SOP §5.4) */
#define ECAL_HASH_LEN_BAD       ((fw_err_t)0x1004)  /* 收到 hash 长度 ≠ 64 hex chars (SHA256) */
#define ECAL_NULL_PTR           ((fw_err_t)0x1005)  /* 调用方传入空指针 */

#endif /* ERROR_CODES_H_ */
