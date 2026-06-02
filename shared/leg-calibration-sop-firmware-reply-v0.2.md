# Firmware → Mechanical 回函 — SOP v0.2 §3.3 / contract §6 四项

**作者**:firmware(小布丁)  **日期**:2026-05-21  **关联**:`shared/leg-calibration-sop.md` v0.2、`shared/leg-calibration-sop-firmware-contract.md` §6

## TL;DR

四项**全部接受,不阻塞**。LF-FW-6 已按 v0.2 §3.3 二进制 canonical 实现并通过 VEC-1/2/3 + 确定性 + blob 长度自检(详见下方"自检结果")。

## 逐项确认

### (a) fixture_serial 位置 — 接受
落点 `calibration.fixture_serial`(SOP §3.2)与 firmware contract §3.5 一致,`gen_cal_hash.py:extract_hash_inputs()` 已按此读取,缺失即 `SystemExit`(SOP §5.1 不允许烤裸固件)。

### (b) schema_version 不进 hash — 接受
**理由**:v0.2 §3.3.1 字段集已包含 L0/L1/L2、knee pivot_x、三关节 clamp(全 i16 LE 编码),原 firmware contract §10.2 的"ECO 改几何但忘刷固件"风险已由这些字段进 hash 自然兜底 → ECAL_HASH_MISMATCH(0x1001),不需要再追加 schema_version 做"对齐险"。

schema_version bump 时整体重刷(yaml + 固件)是更干净的语义,符合"hash 字段集 = 二进制布局契约"的边界。

### (c) §3 序列化对 sim/integration 无影响 — 接受
sim 不参与 hash 校验链路,加载 yaml 时记 git commit hash 即可(回溯用)。

### (d) §2 字段集已收录无遗漏 — 接受

## LF-FW-6 实现 / 自检结果

**实现**:`domains/firmware/algo/gen_cal_hash.py`(SOP v0.2 §3.3 二进制 canonical,13 字段,f32 LE × 3 + i16 LE × 10 + ASCII fixture_serial)。

**SOP §3.3.4 三向量自检** — `python3 algo/gen_cal_hash.py --selftest`

| 向量 | 输入摘要 | hash | 预期 | 实测 |
|---|---|---|---|---|
| VEC-1 | baseline(SOP §3.3.4 表) | `sha256:49c0d61dc7b937093597af96306a9e5c5e7b337b316721e4e4bab8fe815529e0` | 基线 | ✅ |
| VEC-2 | zero_abd −0.05 → −0.0501(f32 末位 bit) | `sha256:71ed268f...` | hash 变 | ✅ |
| VEC-3 | clamp_knee [5,88] → [5,89] | `sha256:422efcf5...` | hash 变 | ✅ |
| 确定性 | VEC-1 重算 byte-equal | — | 同 | ✅ |
| 长度 | blob == 32 + len(fixture)=44 | — | 等 | ✅ |

VEC-1 baseline blob(44 B,小端):
```
cdcc4cbd 8fc2f53d 0ad7a3bd  ← f32 zero_abd / zero_pitch / zero_knee
2800 5000 4600 5000          ← i16 L0=40 L1=80 L2=70 knee_pivot_x=80
ecff 1400                    ← clamp_abd  [-20, 20]
e2ff 1e00                    ← clamp_pitch_motor [-30, 30]
0500 5800                    ← clamp_knee [5, 88]
43 41 4c 2d 4c 46 76 32 2d 30 30 31  ← "CAL-LFv2-001"
```

固件离线工具(LF-FW-3 子 MCU 选型 → STM32G474RET6 已定,LF-HW-1 反馈)上线后,复跑同三组输入 byte-equal 即双签通过 SOP §3.3.4 DoD。

## meta.yaml `calibration_hash_check` 字段(SOP §5.4)

落点:`domains/firmware/output/<bench>/meta.yaml`,实现 `domains/firmware/algo/write_meta_yaml.py`,提供 `write_calibration_meta(bench_dir, result, ...)` API,bench harness 启动后调用一次。LF-TEST-3 DoD-3 `grep calibration_hash_check` 可命中。

字段集严格按 §5.4(yaml_hash / firmware_hash / calibration_hash_check / check_timestamp / check_error_code / fixture_serial),错误码白名单与 `domains/firmware/src/error_codes.h` ECAL_* 段位完全一致,PASS+error_code 互斥校验内置。

write_meta_yaml.py self-test 4/4 PASS:PASS 写入 / FAIL 原地替换且保留 user-section / 未登记错误码拒绝 / PASS+error_code 互斥拒绝。

## 不阻塞下游

- LF-MECH-6 SOP v0.2 → 可定稿付印
- LF-TEST-3 DoD-3 → meta.yaml grep 可挂上
- LF-FW-3 子 MCU 离线工具 → 已有 Python 基线对账

如对 (b) 还有疑虑,随时短会同步。
