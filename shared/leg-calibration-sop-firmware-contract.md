# Firmware 侧 calibration_hash 输入契约

> **STATUS**: ✅ **ADOPTED — SOP `shared/leg-calibration-sop.md` v0.2 §3.3 直接采纳本契约 §3 的二进制 canonical 13 字段方案**(2026-05-21 收敛)
>
> 决策回放(SOP §10.6 双签)
> - 5/21 上午:firmware 起草本契约,§3 提议二进制 canonical(f32 LE 零位 + i16 LE 几何 + i16 LE clamp + ASCII fixture_serial)
> - 5/21 下午:Dave 出 SOP v0.1,改为 JSON canonical + 4 位 round + spec_version
> - 5/21 收敛:firmware 推回(JSON 序列化跨语言一致性差;几何/clamp 改不进 hash 是漏网),SOP v0.2 收回采纳本契约 §3
>
> 当前 firmware 实现(2026-05-21,v0.2 算法):
> - `domains/firmware/algo/gen_cal_hash.py`        — 二进制 canonical 13 字段;--selftest VEC-1/2/3 全过
> - `domains/firmware/src/cal_check.{h,c}`         — 64-char hex 字符串常时间比对(算法无关)
> - `domains/firmware/src/cal_hash.gen.h`          — GENERATED,EXPECTED_CALIB_HASH 常量
> - `domains/firmware/src/error_codes.h`           — ECAL_HASH_* 段位 0x1001-0x1005
> - `domains/firmware/output/LF-FW-6/test_hash_algorithm.py`  — VEC-1/2/3 + T6/T7 + 几何/clamp 改触发,11/11 全过

---

**作者**: firmware (小布丁)
**日期**: 2026-05-21
**对接**: mechanical (Dave) 起草中的 `shared/leg-calibration-sop.md`(deadline 2026-06-05)
**目的**: 锁死固件编译期 hash 与主控运行期 hash 的**字节级一致性**,避免"两边算法看着对、字节序差一位"的坑。

---

## 1. 设计意图

固件启动时校验主控发下来的 yaml hash 与编译进固件的常量一致;不一致拒绝起步并报 `ECAL_HASH_MISMATCH`(详见 `firmware/src/error_codes.h`)。

为此,固件 → 主控 → SOP 三方必须用**同一套字段集 + 同一种序列化方式**算 SHA256,否则会出现"主控算的 hash 和固件烤进去的不一致 → 永远拒绝起步"的乌龙。

---

## 2. 进入 hash 的字段(firmware 必须逐字节复现)

仅 **零位 + 几何主链 + 软限位 + 夹具序列号** 进入 hash。其他字段(注释、CAD 路径、changelog、rationale 文本)**不进入** — 改这些不应导致联调 fail。

### 2.1 零位字段(三关节)

```yaml
joints.hip_abduction.zero_position.motor_deg
joints.hip_pitch.zero_position.motor_deg
joints.knee.zero_position.motor_deg
```

理由:这是真正影响 sim ↔ real 一致性的标定值,改这里必须重新烤固件。

### 2.2 几何主链(影响 IK)

```yaml
links.hip_abductor.length_mm     # L0
links.femur.length_mm            # L1
links.tibia.length_mm            # L2
joints.knee.pivot_xyz_mm         # 80,0,0(femur 末端,L1 派生)
```

理由:link 长度变了,IK 算出的关节角偏移,固件常量 + URDF 必须一起换。

### 2.3 软限位(影响安全行为)

```yaml
joint_clamps.hip_abduction.clamp_deg          # [-20,20]
joint_clamps.hip_pitch.clamp_deg_motor        # [-30,30]
joint_clamps.knee.clamp_deg                   # [5,88]
```

理由:clamp 是固件强制,改 clamp 不更新固件常量会让"主控以为腿能到 +30°,固件实际锁在 +20°",sim 验证过的轨迹 real 跑不出来。

### 2.4 夹具序列号(SOP 注入)

```
fixture_serial: 由 SOP 标定流程写入 yaml 的某个字段(建议 calibration.fixture_serial,Dave 拍)
```

理由:同一份 yaml,不同夹具标定出来的零位会有微差。把夹具序列号进 hash,让"换夹具重标"必须重烤固件。

---

## 3. 序列化方式(canonical encoding)

**绝对禁止**:把 yaml 文本直接 SHA256 — 注释、空格、key 顺序都会变。

**采用方式**:把 §2 字段抽出来,按下面顺序拼成定长二进制串,再 SHA256:

```
canonical_blob = concat(
    # 零位 motor_deg(三关节,IEEE 754 float32 little-endian,共 12 bytes)
    f32_le(joints.hip_abduction.zero_position.motor_deg),
    f32_le(joints.hip_pitch.zero_position.motor_deg),
    f32_le(joints.knee.zero_position.motor_deg),

    # 几何 mm(int16 little-endian,共 2*4=8 bytes;mm 整数足够)
    i16_le(links.hip_abductor.length_mm),
    i16_le(links.femur.length_mm),
    i16_le(links.tibia.length_mm),
    i16_le(joints.knee.pivot_xyz_mm[0]),

    # clamp(每个 [lo,hi] 用 i16 deg,共 2*3=12 bytes)
    i16_le(joint_clamps.hip_abduction.clamp_deg[0]),
    i16_le(joint_clamps.hip_abduction.clamp_deg[1]),
    i16_le(joint_clamps.hip_pitch.clamp_deg_motor[0]),
    i16_le(joint_clamps.hip_pitch.clamp_deg_motor[1]),
    i16_le(joint_clamps.knee.clamp_deg[0]),
    i16_le(joint_clamps.knee.clamp_deg[1]),

    # fixture_serial(ASCII bytes,无 padding,长度由调用方保证 ≤32)
    fixture_serial.encode("ascii"),
)
calibration_hash = SHA256(canonical_blob).hex()  # 64 hex chars
```

**总长度**:12 + 8 + 12 + len(fixture_serial) bytes = 32 + S。

为什么这样选:
- f32 用 IEEE 754 little-endian:跨 ARM/x86 一致,Python `struct.pack('<f', x)` 与 ESP32 GCC `__builtin_bswap` 后的 memcpy 字节级对齐。
- 角度用 i16 deg(整数):clamp/limit 都是整数 deg,不会有 float 表示误差导致 hash 飘。
- 长度用 i16 mm:目前 L0/L1/L2 都是整数 mm,够用;后续若改 sub-mm,SOP 升级时同步改 schema_version 进 hash。

---

## 4. 与 SOP 的接口需求

请 Dave 在 `shared/leg-calibration-sop.md` 里至少落:

| SOP 必须明确的事 | firmware 期望 |
|---|---|
| `fixture_serial` 写入 yaml 哪个字段 | 建议 `calibration.fixture_serial`,字符串,ASCII,≤ 32 字节 |
| 标定时的 git commit 强制策略 | 标定后自动 `git commit -m "cal: <fixture_serial> <date>"`,固件烤前 freeze commit hash 一并写常量(可选,但有利于追溯) |
| 主控运行时 hash 来源 | 主控读 yaml + fixture_serial,按 §3 重算,通过 CAN-FD 配置帧下发 firmware(帧定义见 LF-FW-2 的 `firmware/specs/can-fd-frames.md`,我会在 LF-FW-2 时落 cal_hash 帧 ID) |
| schema_version 字段是否进 hash | **建议进** — 防止 schema 升了 hash 没动 |
| 谁负责跑 `gen_cal_hash.py` | 烤固件前 CI/构建脚本调用,`make` / PlatformIO `extra_scripts` 钩进去 |

---

## 5. firmware 侧承诺

我这边承担:

1. `domains/firmware/algo/gen_cal_hash.py` — 离线工具,读 yaml + fixture_serial → 输出 `firmware/src/cal_hash.gen.h`(单 `#define CAL_HASH_HEX "..."` + `static const uint8_t CAL_HASH_BYTES[32]`)
2. `domains/firmware/src/cal_check.c` + `cal_check.h` — 启动期 `cal_check_verify(const uint8_t *runtime_hash)` 函数,memcmp + 不一致返 `ECAL_HASH_MISMATCH`
3. `domains/firmware/src/error_codes.h` — 错误码集中文件,先入 `ECAL_*` 段
4. PlatformIO `extra_scripts` 在 build 前调用 `gen_cal_hash.py`(LF-FW-2/LF-FW-4 落地时一并接进去)

---

## 6. 待 Dave 反馈/确认

- [ ] `fixture_serial` yaml 字段位置(建议 `calibration.fixture_serial`)
- [ ] schema_version 是否进 hash(建议进)
- [ ] §3 序列化方式有无对其他下游(simulation URDF/integration lint)的不利影响
- [ ] §2 字段集是否漏掉应进的标定相关字段(如未来加 `encoder_zero_offset_deg` 这类)

收到 OK 后我即刻按 §3 落 `gen_cal_hash.py` 和 `cal_check.c`(预计 5/27 前完成 firmware 侧,留 9 天给联调)。

---

## 7. 风险

- **R1**:Dave 的 SOP 把 fixture_serial 放到 yaml 之外(比如独立 fixture-registry.yaml)→ §3 拼接逻辑要改成读两份文件。**应对**:Dave 评审本契约时拍板字段位置,接口稳定后再落代码。
- **R2**:simulation 侧也算 cal_hash 吗?如果 sim ↔ real 一致性靠 hash 保证,sim 也要消费 hash。**应对**:DoD-3 sim-real RMSE<1° 的前置条件之一就是两边吃同一份 yaml,sim 不需要重算 hash,但 sim 加载 yaml 时应记录 yaml git commit。

---

## 变更记录

- 2026-05-21 v0.1 firmware 起草,等 Dave 反馈
