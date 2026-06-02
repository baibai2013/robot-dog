# Firmware 错误码权威表

**Owner**: firmware (大头)
**对应实现**: `domains/firmware/src/error_codes.h`
**相关 SOP**: `shared/leg-calibration-sop.md` §5.4

## 段位约定

错误码类型为 `uint16_t (fw_err_t)`,按域划分 16 段,每段 4096 个空位:

| 段 | 域 | 用途 | 关联任务 |
|---|---|---|---|
| `0x0000`        | `E_OK` | 正常返回 | — |
| `0x1000-0x1FFF` | `ECAL_*` | 标定 / 版本一致性 | LF-FW-6 |
| `0x2000-0x2FFF` | `EIK_*`  | IK 解算路径 | LF-FW-4 |
| `0x3000-0x3FFF` | `ECAN_*` | CAN-FD 通讯 | LF-FW-2 |
| `0x4000-0x4FFF` | `EFOC_*` | 子 MCU FOC 闭环 | LF-FW-3 |
| `0x5000-0x5FFF` | `EBUS_*` | 电源 / 母线浪涌 | — |
| `0xF000-0xFFFF` | `EINT_*` | 内部断言 / 不可达 | — |

**规则**:
- 数值不复用,新增追加,不回填空缺号位
- 改动需同步 `error_codes.h` + 本表 + 相关 spec(如 SOP)
- 跨域错误码使用方靠 `EXX_*` 前缀直观识别归属

## 当前已分配

### `0x1000-0x1FFF` ECAL_* — 标定 / 版本一致性

| Code | Symbol | 含义 | SOP 引用 |
|---|---|---|---|
| `0x1001` | `ECAL_HASH_MISMATCH` | 主控广播 hash 与编译期 `EXPECTED_CALIB_HASH` 不一致 | SOP §5.2, §5.4 |
| `0x1002` | `ECAL_HASH_TIMEOUT`  | 启动后 4 s 内未收到主控 hash 广播 | SOP §5.2 |
| `0x1003` | `ECAL_HASH_MISSING`  | `leg-geometry.yaml` 中无 `calibration:` section(裸 yaml) | SOP §5.4 |
| `0x1004` | `ECAL_HASH_LEN_BAD`  | hash 字符串长度异常(应为 `sha256:` + 64 hex) | 内部一致性 |
| `0x1005` | `ECAL_NULL_PTR`      | 调用方传入空指针 | 内部一致性 |

### `0x2000-0x4FFF` — 待落

LF-FW-2/3/4 落地时各自填段位明细。

## 上报路径

错误码触发后:
1. 设置 LATCH 状态,拒绝下发关节命令
2. 通过 CAN-FD 周期性(1 Hz)上报错误码 + 上下文
3. 主控记录到 `firmware/output/<bench>/run.log`,格式见 SOP §5.2:
   ```
   [ERR] ECAL_HASH_MISMATCH expected=sha256:... got=sha256:... leg=LF
   ```
4. LATCH 解除只能靠重启(标定/重烤后),不允许软件绕过

## 变更记录

- 2026-05-21 v0.1 firmware (大头) — 起草段位约定,落 ECAL_* 5 项;LF-FW-6 review 同期
