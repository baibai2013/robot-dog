# LF-FW-6 — calibration_hash 启动校验(deadline 2026-06-05)

**Owner**: firmware (小布丁)
**联合**: mechanical (Dave) — `shared/leg-calibration-sop.md` v0.2(2026-05-21 收敛)
**Status**: ✅ firmware 侧落地完成(2026-05-21);test_hash_algorithm 11/11 + test_cal_check 13/13 全过

---

## 1. 任务定义

防止"零位标定数据手动改 yaml 没记录,sim 与 real 对不上还摔机器"(plan §10.2)。

设计:
- **mechanical**:出 SOP `shared/leg-calibration-sop.md`,在 yaml 写入
  `calibration: { calibration_timestamp / operator / fixture_serial /
  zero_offsets_deg / capture_metadata / calibration_hash / schema_version }`
- **firmware**:编译期把 `calibration_hash` 烤进固件常量;启动期收主控发的 hash
  做字符比对;不一致 → `ECAL_HASH_MISMATCH` 拒绝起步

权威算法基线:`shared/leg-calibration-sop.md` **v0.2 §3.3** — 二进制 canonical
(f32 LE 三关节零位 + i16 LE 几何主链 L0/L1/L2/knee_pivot_x + i16 LE 软限位 ×3 +
ASCII fixture_serial,共 13 字段)。SOP v0.2 已采纳 firmware contract §3,
原 v0.1 的 JSON canonical + 4 位 round + spec_version 追加方案**作废**。

## 2. 文件清单

| 文件 | 角色 |
|---|---|
| `../../algo/gen_cal_hash.py` | 编译期 hash 生成器 — 二进制 canonical(SOP v0.2 §3.3),含 VEC-1/2/3 self-test |
| `../../src/cal_hash.gen.h` | GENERATED — 当前 stub yaml hash `sha256:65fd100e01a1c180...`(VEC-1 时为 `49c0d61d...`) |
| `../../src/error_codes.h` | 全局错误码集中文件,`ECAL_*` 段 0x1001-0x1005 |
| `../../src/cal_check.h` | API 头:`cal_check_verify(const char *hex, size_t len)` |
| `../../src/cal_check.c` | 实现 — 64-char hex 字符串常时间比对(算法无关) |
| `./test_cal_check.c` | host-side 单元测试(13/13 通过) |
| `./test_hash_algorithm.py` | hash 算法对照(VEC-1/2/3 + T6/T7 + 几何/clamp 触发,11/11 通过) |
| `../../tests/test_calib_hash.py` | LF-FW-6 收尾单测 — SOP §3.3.4 VEC-1/2/3 + §6 T1/T3/T4/T6/T7(14/14 通过) |
| `../../tools/calib_console.py` | LF-FW-6 上位机 4 子命令(`--capture`/`--status`/`--abort`/`--commit`) |
| `./dev_calibration_stub.yaml` | 开发期 yaml stub(真 yaml 暂无 calibration: section,且镜像 v0.2 hash 全字段) |
| `../../../../shared/leg-calibration-sop.md` | **权威 SOP**(Dave) |
| `../../../../shared/leg-calibration-sop-firmware-contract.md` | firmware §3 起草稿,SOP v0.2 已采纳 — 不再 SUPERSEDED |

## 3. 已完成(2026-05-21)

- [x] firmware 侧契约草案 §3(SOP v0.2 §3.3 即采纳本草案)
- [x] 编译期 hash 生成脚本 gen_cal_hash.py(二进制 canonical,13 字段,无 spec_version 追加)
- [x] error_codes.h 落 ECAL_HASH_* 段(0x1001-0x1005,与 SOP §5.4 数值已 sync)
- [x] cal_check.h/c 落地(64-char hex 字符串常时间比对,算法无关)
- [x] host-side test_cal_check.c 13/13 通过
  - T1 一致 hash → E_OK
  - T6 1-char-flip(任意位) → ECAL_HASH_MISMATCH
  - 全零字符串 → ECAL_HASH_MISMATCH(防 EXPECTED 退化误判)
  - NULL 指针 → ECAL_NULL_PTR
  - len ∈ {32, 63, 65} → ECAL_HASH_LEN_BAD
  - hex 字符值域 + 前缀格式自检
- [x] hash 算法对照 11/11 通过
  - VEC-1/2/3(SOP §3.3.4 byte-equal 双签准备)
  - T6 fixture_serial 改 / T7 f32-epsilon 不触发 / L1 / knee_pivot / clamp 改触发
- [x] dev stub yaml 跑通端到端(yaml → gen_cal_hash → cal_hash.gen.h → cal_check)
- [x] gen_cal_hash.py --selftest 三向量全过(VEC-1/2/3 blob hex 已落)
- [x] **calib_console.py 4 子命令(SOP §3.1)** — capture/status/abort 烟测过;
       commit 走 ruamel round-trip 写 yaml + shell out gen_cal_hash 重算 + git commit
       (真机 bench 上跑;sandbox 内只能跑 capture/status/abort,因 yaml 在 mechanical/)
- [x] **tests/test_calib_hash.py 14/14 通过** — VEC-1/2/3 + §6 T1/T3/T4/T6/T7
       + extract_hash_inputs 边界 case(zero_offsets fallback、fixture 缺失/超长/非 ASCII)

## 4. 还差什么才能在台架上工作(等 LF-FW-2 / LF-FW-3 时一并)

- [ ] CAN-FD frame_id=0x010 (CALIB_HASH_BCAST) 帧解析逻辑(`firmware/specs/can-fd-frames.md` §3 已占位)
- [ ] WAIT_CAL_HASH → RUN 状态机(主控 4 s 超时 → ECAL_HASH_TIMEOUT)
- [ ] PlatformIO `extra_scripts` 钩 `gen_cal_hash.py` 进 build
- [ ] yaml.calibration: section 真值(等 mechanical 跑 SOP §2 完整流程)
- [ ] 子 MCU 离线 hash 工具(LF-FW-3 选型后,跑 VEC-1/2/3 byte-equal 双签)
- [x] error-codes.md 集中文档 — `domains/firmware/specs/error-codes.md`(LF-FW-6 收尾时建)
- [ ] calib_console.py `--device` 路径 — 等 LF-FW-3 子 MCU 选型 + USB-CDC 调试帧格式冻结后实测

## 5. 编译验证(host)

```bash
cd domains/firmware

# 1) 跑 gen_cal_hash 自检(VEC-1/2/3,blob hex byte-equal 准备)
python algo/gen_cal_hash.py --selftest

# 2) 重新生成 hash header(开发期用 stub yaml,生产期换成真 yaml 路径)
python algo/gen_cal_hash.py \
    --yaml output/LF-FW-6/dev_calibration_stub.yaml \
    --out src/cal_hash.gen.h

# 3) 跑 hash 算法对照(11/11)
python output/LF-FW-6/test_hash_algorithm.py

# 4) 编译 + 跑 host-side cal_check 单测(13/13)
mkdir -p output/LF-FW-6/build
TMPDIR=output/LF-FW-6/build cc -std=c99 -Wall -Wextra \
    -I src \
    output/LF-FW-6/test_cal_check.c src/cal_check.c \
    -o output/LF-FW-6/build/test_cal_check
output/LF-FW-6/build/test_cal_check
```

> 沙箱限制:必须把 `TMPDIR` 设到 firmware 工作目录内(默认 `/tmp` 在 firmware 沙箱外不能写)。

## 6. 与 Dave SOP v0.2 的对齐

| SOP §10 review | 我这边怎么落 |
|---|---|
| §3.3 二进制 canonical 13 字段 | ✅ gen_cal_hash.py::build_canonical_blob;blob 长度 = 32 + len(fixture_serial) |
| §3.3.4 VEC-1/2/3 双签准备 | ✅ --selftest 全过,blob hex 已写入 README,等子 MCU 离线工具 byte-equal 复跑 |
| §10.1 calib_console 子命令 | LF-FW-6 后续工作(USB-CDC),本次只交付编译期 + 启动期校验 |
| §10.4 错误码段位 | ✅ 0x1001-0x1005,error_codes.h 已落 |
| §10.5 测试 vector T1-T7 | T1/T6/T7 已自动化(VEC-1/2/3 + 几何/clamp/fixture 改);T2-T5 涉及主控/CAN/yaml 交互,放 LF-TEST-3 |
| §10.6 contract 处置 | contract §3 即 SOP v0.2 §3.3 算法,标记从 SUPERSEDED 改 ADOPTED |
| 几何/clamp 进 hash | ✅ link 长度 / clamp 改 → 自然触发 ECAL_HASH_MISMATCH,无需追加 spec_version |

## 7. 变更记录

- 2026-05-21 v0.1 firmware 起草契约(JSON canonical 时期)
- 2026-05-21 v0.2 SOP 收敛到二进制 canonical 13 字段;test_hash_algorithm 重写;README 同步
