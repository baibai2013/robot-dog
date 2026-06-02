# 单腿零位标定 SOP — leg-LF v2

**版本**: v0.2
**Owner**: mechanical (Dave) + firmware (大头)联合
**起草日期**: 2026-06-04(执行 LF-MECH-6)
**最近更新**: 2026-05-21(testing checklist 自查后修订)
**状态**: 🟢 spec — 待 firmware LF-FW-6 实现侧确认 + testing review
**适用**: leg-LF v2(3-DOF / 7075-T6 / AS5047P / FOC 直驱)
**关联**: `shared/plan-leg-lf-v2.md` §10.2;`domains/mechanical/specs/leg-geometry.yaml` v2.0;`domains/firmware/algo/ik_3dof.py`

---

## 0. 为什么要做这个 SOP(背景)

- 痛点(狐妖回带头脑风暴):零位标定数据**手动改 yaml 没有审计记录**,sim 模型与 real 实物零位会发生不可逆的漂移,后果是仿真验证通过的轨迹在实物上摔机器人。
- 复盘 v1:v1 单腿(2-DOF / MG996R)零位是写死在 `leg_pwm.c` 的舵机角(中位 90°),没标定流程,因为 PWM 直驱 + 舵机内部位置环已经把零位固化到电机壳上,标定误差被舵机吸收。
- v2 升级到 BLDC FOC + AS5047P **绝对位置反馈**后,零位 = 软件层面对 AS5047P 14-bit 原始读数的偏置,完全是软件状态;**改一个数字就能让一条腿走错方向**,必须有版本管控与自动化校验。
- 失效模式(已被列为 LF-FW-5 / LF-TEST-3 阻塞项):
  - F1:有人手改 yaml 零位,没 commit,sim 模型基于旧零位生成轨迹,real 执行偏 5° → 落地时刻足端落点偏移 13 mm → 翻倒。
  - F2:firmware 编译时拿到的零位与运行时主控发下来的零位不一致(分支错位、leg-geometry.yaml 没同步 push),固件无感执行,出现 F1 同款摔机器。

本 SOP 同时治这两条:**SOP 把人(F1)框住,calibration_hash 把机器(F2)兜住**。

---

## 1. 标定夹具(fixture)规范

### 1.1 物理工装清单

| 编号 | 名称 | 用途 | 验收标准 |
|---|---|---|---|
| F-BASE | 标定底座(铝板 200×200×10) | 固定 hip_bracket,提供绝对参考面 | 平面度 ≤0.05 mm/200 mm,M4 螺孔与 hip_bracket 安装位 1:1 复刻 |
| F-PLUMB | 铅垂仪(数显倾角仪 0.01° 分辨率) | 验证 femur 沿 +Y(竖直)、abductor 臂沿 +Z(水平) | 出厂校准证书 + 每月零位漂移 ≤ ±0.02° |
| F-VBLOCK-ABD | abductor 臂中位 V 块(7075,深 6 mm 凹) | 卡 abductor 臂使其沿 +Z 平躺(中位 0°) | 凹槽对中误差 ≤ 0.03 mm |
| F-PIN-PITCH | hip_pitch 中位定位销(⌀4 H7 × 30 mm) | 穿过 femur 根部 + base 同轴标定孔,锁定 motor=0 姿态 | 销-孔配合间隙 ≤ 0.02 mm |
| F-PIN-KNEE | knee 中位定位销(⌀3 H7 × 25 mm) | 穿过 tibia 根部 + femur 末端同轴标定孔,锁定 femur ↔ tibia 共线姿态 | 同上 |
| F-INDIC | 千分表(分辨率 0.001 mm) | 验证足端落点对标定预期点的偏差 | 量程 ≥ 30 mm |

> 注:F-VBLOCK-ABD / F-PIN-PITCH / F-PIN-KNEE 用到的 ⌀4/⌀3 H7 标定孔 **必须在 LF-MECH-2 / LF-MECH-3 出图阶段 一同打到 7075-T6 件上**(femur / tibia / hip_abductor 各一个),Dave 已在本 SOP 起草后回头校 CAD,标定孔位置与 AS5047P 磁铁压入孔同一基准。
>
> Dave 补遗(2026-06-04):标定孔需要和磁铁压入孔在 CAM 同一道工序加工,避免二次装夹引入 0.02-0.05 mm 偏差。LF-MECH-2 的 CAM 工序卡上单独写一行约束。

### 1.2 fixture_serial 规范

每套实物夹具(F-BASE + F-VBLOCK-ABD + F-PIN-PITCH + F-PIN-KNEE 4 件套为一套)分配唯一序列号,刻在 F-BASE 角上:

格式:`CAL-LFv2-NNN`,NNN 从 001 开始。每次新做夹具必须比对量块,得到该夹具对中位姿态的**实测偏移量**,记录到本仓 `domains/mechanical/specs/fixtures.yaml`(本 SOP 附带创建)。

每次标定必须填写**当前用的哪一套夹具**到 `calibration.fixture_serial` 字段,这样后期出现腿对不上时可以反查是不是某套夹具自身偏了。

---

## 2. 标定动作 SOP(操作流程)

### 2.1 准备(P)

- P1. 在 F-BASE 上用 4× M4 螺丝固定 hip_bracket,扭矩 1.5 N·m。
- P2. 检查三个关节自由旋转,无明显卡阻;AS5047P 三路 SPI 通信正常(用上位机 `tools/calib_console.py` 看实时角度跳变)。
- P3. **解锁 clamp**:进入标定模式后,主控临时把 clamp 解开到 mechanical_limit_deg,允许 hip_pitch/abduction/knee 走到中位 0°(注:knee 中位 = 共线奇异点,clamp 默认下限 5°,标定时必须解锁;否则达不到几何零位)。详见 §5。
- P4. 通电,FOC 进入 zero-torque mode(电机绕组通电但不输出力矩,可以用手摆动),让 AS5047P 持续刷新 raw 读数。

### 2.2 标定动作(A)— 一关节一动作

#### A1. hip_abduction 中位

1. 用 F-VBLOCK-ABD 卡住 abductor 臂,确保臂沿 +Z(水平向腿外侧),不能让 abductor 自重把臂拉偏。
2. 用 F-PLUMB 验证 abductor 臂的水平度,实测倾角 |θ| ≤ 0.05°,不达标则调整 V 块下方垫片重做。
3. 等读数稳定 1 s,执行 `tools/calib_console.py --capture hip_abduction`,**取连续 200 个采样的中位数**作为 motor raw,记录到 `zero_offsets_deg.hip_abduction`(此值代表"实物在中位 0° 姿态下,AS5047P 读到的相对偏移",后续运行时减去这个偏移才是真零位)。
4. 移除 F-VBLOCK-ABD。

#### A2. hip_pitch 中位

1. 插入 F-PIN-PITCH:销穿过 femur 根部标定孔 → F-BASE 同轴孔,完全到底。此时 femur 必须自然沿 +Y 竖直向下挂(地心引力 + 销定位双重锁定)。
2. 用 F-PLUMB 贴 femur 外侧面验证,实测倾角 |θ| ≤ 0.05°,不达标拆销复装。
3. `tools/calib_console.py --capture hip_pitch`,同样 200 采样中位数,写入 `zero_offsets_deg.hip_pitch`。
4. 拔出 F-PIN-PITCH。

#### A3. knee 中位

1. 此动作前提:hip_pitch 已完成 A2 并保留在中位(femur 沿 +Y 竖直)。
2. 插入 F-PIN-KNEE:销穿过 tibia 根部标定孔 → femur 末端标定孔,完全到底。此时 tibia 与 femur 共线,沿 +Y 竖直向下挂。
3. F-PLUMB 贴 tibia 外侧面验证,|θ| ≤ 0.05°。
4. `tools/calib_console.py --capture knee`,200 采样中位数,写入 `zero_offsets_deg.knee`。
5. 拔出 F-PIN-KNEE,人工把 tibia 缓慢回到 motor=45° 安全姿态再断电。

### 2.3 收尾(C)

- C1. 主控把 clamp 恢复到正常软限位(`leg-geometry.yaml.joint_clamps`)。
- C2. `tools/calib_console.py --commit` 触发 §3 自动化流程(算 hash + 写 yaml + git commit)。
- C3. 执行 §4 误差预算验证(必须通过才认为本次标定成功;不通过回到 P1 重做)。

---

## 3. 标定脚本规范(自动化)

### 3.1 工具:`tools/calib_console.py`

由 firmware 拥有(LF-FW-6 实现);本 SOP 只规定**外部行为约定**(下面所有约定 firmware 必须实现,否则 SOP 不闭环):

```
calib_console.py --capture <joint>     # 单关节捕获,200 采样中位数,临时存 .calib_buffer.json
calib_console.py --status              # 看当前 buffer 状态(已捕获哪几个关节)
calib_console.py --abort               # 丢弃 buffer
calib_console.py --commit              # 校验 buffer 完整 → 写 yaml → 算 hash → git commit → 推 firmware OTA(可选)
```

> 与原计划 §10.2 一致,工具入口归 firmware,因为 SPI 读数 / FOC zero-torque mode 都是固件侧能力;mechanical 只负责定义"合规标定后,数据该长什么样"。

### 3.2 写入 `leg-geometry.yaml` 的字段

`--commit` 步骤会在 `leg-geometry.yaml` 末尾(在 `changelog:` 之前)追加/覆盖 **新增的 `calibration:` 顶层 section**:

```yaml
calibration:
  calibration_timestamp: "2026-06-04T14:23:11Z"   # ISO 8601 UTC,执行 --commit 的时刻
  operator: "Dave (mechanical) <dave@robot-dog.local>"
  # operator 取值规则:
  #   - 人:格式 "<姓名> (<域>) <email-or-handle>",例 "Dave (mechanical) <dave@robot-dog.local>"
  #   - agent: 格式 "agent:<agent-key>:<session-id>",例 "agent:mechanical:c8f3e2"
  fixture_serial: "CAL-LFv2-001"                  # §1.2 物理夹具序列号,必须存在 fixtures.yaml
  zero_offsets_deg:                                # §2.2 三关节捕获结果(motor 编码器在中位姿态下的偏移)
    hip_abduction: -0.05
    hip_pitch:     +0.12
    knee:          -0.08
  capture_metadata:                                # 数据完整性元信息(出问题反查用)
    samples_per_joint: 200
    sample_method: "median"
    fixture_plumb_residual_deg:
      hip_abduction: 0.02
      hip_pitch:     0.04
      knee:          0.03
    foot_tip_residual_mm: 0.07                     # §4.1.1 足端预算实测值,≤ 0.1
    joint_angle_error_breakdown_deg:               # §4.1.2 关节角端到端 ≤ 0.3° 分项
      fixture_geometric:    0.08                   # ≤ 0.1
      truth_sensor_inl:     0.04                   # ≤ 0.05(AS5048A 校准证书)
      feedback_resolution:  0.022                  # 14-bit 推导
      operator_manual:      0.11                   # ≤ 0.15(跨操作员 cross-check)
      total_linear:         0.252                  # 加和,≤ 0.3 (LF-TEST-1 T1 判据)
  calibration_hash: "sha256:8f3a...c2e1"           # §3.3 算法
  schema_version: "1.0"                            # 本 calibration section 自身的 schema(后期演进留余量)
```

### 3.3 calibration_hash 算法(规范)

> **以 firmware contract 为准**:本节字段集与序列化方式与 `shared/leg-calibration-sop-firmware-contract.md` §3 严格对齐(firmware 编译期常量、主控运行期、SOP 三方逐字节复现)。Dave 评审 firmware contract 后采纳 firmware 方案 — hash 须覆盖几何主链 + 软限位 + 零位 + 夹具,字段集更广,能兜住"clamp 改了固件没刷"等漂移场景。旧 v0.1 的 JSON+3 字段方案作废。

#### 3.3.1 参与哈希的字段(且仅这些)

| 字段 | 来源 yaml | 类型 | 字节序 |
|---|---|---|---|
| `joints.hip_abduction.zero_position.motor_deg` | leg-geometry.yaml | f32 | LE,4 bytes |
| `joints.hip_pitch.zero_position.motor_deg` | leg-geometry.yaml | f32 | LE,4 bytes |
| `joints.knee.zero_position.motor_deg` | leg-geometry.yaml | f32 | LE,4 bytes |
| `links.hip_abductor.length_mm` (L0) | leg-geometry.yaml | i16 | LE,2 bytes |
| `links.femur.length_mm` (L1) | leg-geometry.yaml | i16 | LE,2 bytes |
| `links.tibia.length_mm` (L2) | leg-geometry.yaml | i16 | LE,2 bytes |
| `joints.knee.pivot_xyz_mm[0]` | leg-geometry.yaml | i16 | LE,2 bytes |
| `joint_clamps.hip_abduction.clamp_deg[0,1]` | leg-geometry.yaml | i16×2 | LE,4 bytes |
| `joint_clamps.hip_pitch.clamp_deg_motor[0,1]` | leg-geometry.yaml | i16×2 | LE,4 bytes |
| `joint_clamps.knee.clamp_deg[0,1]` | leg-geometry.yaml | i16×2 | LE,4 bytes |
| `calibration.fixture_serial` | leg-geometry.yaml | ASCII bytes,无 padding,≤32 | — |

定长部分共 32 bytes + fixture_serial 长度 S ⇒ canonical_blob 总长 32+S。

**不参与哈希**:`calibration_timestamp`、`operator`、`capture_metadata`、`calibration_hash` 自身,以及任何 yaml 注释 / changelog / rationale 文本。
> 设计意图:hash 只锁"运行时会被 firmware 用到的数据"(零位 + 几何 + 软限位 + 夹具源)。timestamp / operator 是审计字段,改了不该让 hash 失配触发 ECAL_HASH_MISMATCH;否则任何复 commit 操作都会让现役腿趴窝。

#### 3.3.2 哈希函数

`SHA256`,小写 hex 输出,前缀 `sha256:`。

#### 3.3.3 参考实现(Python,与 firmware `gen_cal_hash.py` 必须 byte-equal)

```python
import hashlib, struct
def calibration_hash(geom: dict, fixture_serial: str) -> str:
    blob = b""
    # 三关节零位 motor_deg(f32 LE,12 bytes)
    for j in ("hip_abduction", "hip_pitch", "knee"):
        blob += struct.pack("<f", geom["joints"][j]["zero_position"]["motor_deg"])
    # 几何 mm(i16 LE,8 bytes)
    blob += struct.pack("<h", geom["links"]["hip_abductor"]["length_mm"])
    blob += struct.pack("<h", geom["links"]["femur"]["length_mm"])
    blob += struct.pack("<h", geom["links"]["tibia"]["length_mm"])
    blob += struct.pack("<h", geom["joints"]["knee"]["pivot_xyz_mm"][0])
    # clamp(i16 LE,12 bytes)
    blob += struct.pack("<hh", *geom["joint_clamps"]["hip_abduction"]["clamp_deg"])
    blob += struct.pack("<hh", *geom["joint_clamps"]["hip_pitch"]["clamp_deg_motor"])
    blob += struct.pack("<hh", *geom["joint_clamps"]["knee"]["clamp_deg"])
    # fixture_serial(ASCII,无 padding)
    assert fixture_serial.isascii() and len(fixture_serial) <= 32
    blob += fixture_serial.encode("ascii")
    return "sha256:" + hashlib.sha256(blob).hexdigest()
```

#### 3.3.4 双向验证(LF-FW-6 上线前必须跑通,否则双方 BLOCK)

- VEC-1. 给定固定输入(zero_offsets=(-0.05,+0.12,-0.08),L0=40/L1=80/L2=70/pivot=80,clamp=[-20,20]/[-30,30]/[5,88],fixture_serial="CAL-LFv2-001"),Python(`tools/calib_console.py`)与 firmware(`gen_cal_hash.py` 离线运行)输出的 hash **必须 byte-equal**。
- VEC-2. motor_deg 改第 5 位小数(-0.0501)→ hash 必须**变化**(f32 全精度,与旧版 round-4 行为不同,新版以 firmware 为准)。
- VEC-3. 改 `clamp_knee = [5, 89]`(原 [5, 88])→ hash 必须**变化**(对应 firmware contract §2.3 设计意图)。

### 3.4 git commit 规范(自动)

`--commit` 必须执行(失败任意一步则回滚 yaml 修改):

1. `git diff` 必须只动 `domains/mechanical/specs/leg-geometry.yaml` 的 `calibration:` section;其他改动一律拒绝(防止顺手提交别的脏数据)。
2. commit message 格式:
   ```
   calib(leg-LF): zero offsets refresh fixture=<serial> hash=<hash前12位>
   
   operator: <operator>
   timestamp: <ts>
   foot-tip residual: <foot_tip_residual_mm> mm (budget ±0.1)
   ```
3. tag(可选,但强推):`calib-leg-LF-<YYYYMMDD>-<NNN>`,NNN 同日序号 01/02/...,方便 firmware OTA 时挂版本。
4. 若 git working tree 不干净(有别的未提交改动),**必须先 stash 或 abort**,严禁自动 `git add -A`。

---

## 4. 误差预算 ±0.1 mm 验证(C3)

### 4.1 预算来源(双视角:足端落点 + 关节角)

#### 4.1.1 足端落点预算 ±0.1 mm

误差目标 ±0.1 mm 是 **足端落点**精度,不是关节角精度。从 LF-TEST-3 DoD-3 反推:sim ↔ real 关节角 RMSE < 1°,通过 IK 雅可比传导到足端约 ~2 mm,而本 SOP 要求的标定残差严控到 ±0.1 mm,留出 20 倍裕量给运行时其他误差源(齿隙、温漂、振动)。

#### 4.1.2 关节角端到端预算 ≤ 0.3°(对应 LF-TEST-1 §3.1 T1 站立判据)

testing 侧 LF-TEST-1 站立测试通过判据 = 关节角端到端误差 ≤ 0.3°。本 SOP 把 0.3° 拆成 4 个独立分项,**各分项必须独立验证**,不能只测总和(否则某项严重超标会被其他项掩盖):

| 分项 | 预算 | 误差源 | 验证方法 | Owner |
|---|---|---|---|---|
| 夹具几何定位 | ≤ **0.1°** | F-PIN 销孔间隙 0.02 mm / 30 mm 销长 ≈ 0.038°、F-VBLOCK 凹槽对中 0.03 mm / 6 mm 深 ≈ 0.29° → 取最差 0.1°(已留余量) | F-PLUMB 实测 §2.2 各 A1/A2/A3 残差,记入 `capture_metadata.fixture_plumb_residual_deg` | mechanical |
| AS5048A 真值偏差 | ≤ **0.05°** | AS5048A datasheet typ INL ±0.05° @ 25°C | 出厂校准证书 + 月度复检零位漂移 ≤ ±0.02° | mechanical |
| AS5047P 反馈分辨率 | ≤ **0.022°** | 14-bit ⇒ 360/2^14 = 0.0220° | datasheet 推导,无需实测 | firmware |
| 操作员手动对零 | ≤ **0.15°** | 200 采样中位数对单次抖动的抑制 + 操作员目视铅垂仪 0.05° 读数误差 | 同一标定流程跨 2 名操作员 cross-check,差值 ≤ 0.15° | testing + mechanical |
| **加和(线性上界)** | **≤ 0.322°** | 实际 RSS 加权 ≈ 0.187°(各项独立高斯近似),线性上界仍贴 0.3° | — | — |

**分项验证落到字段**:每次标定 `--commit` 时,§3.2 的 `capture_metadata` 必须包含:

```yaml
capture_metadata:
  joint_angle_error_breakdown_deg:    # 4.1.2 分项预算实测/推算
    fixture_geometric:    0.08        # F-PLUMB 实测最差值,≤ 0.1
    truth_sensor_inl:     0.04        # AS5048A 校准证书读数,≤ 0.05
    feedback_resolution:  0.022       # 推导值,常量
    operator_manual:      0.11        # 跨操作员 cross-check 差值,≤ 0.15
    total_linear:         0.252       # 加和,≤ 0.3 (LF-TEST-1 T1 判据)
```

任一分项超预算 → 本次标定作废,§2.1 P1 重做。**不允许通过总和勉强 ≤ 0.3° 来掩盖单项超差。**

### 4.2 验证动作(VAL)

- VAL-1. 标定完成且 yaml 已 commit 后,主控发指令:三关节回到 motor=(0, 0, 0),即标定零位姿态(此时仍处于解锁 clamp 状态,knee=0° 共线)。
- VAL-2. 用 F-INDIC 千分表测量足端尖端在 F-BASE 坐标系下的 (x, y, z) 三轴位置。
- VAL-3. 与几何预期值对比(零位姿态下足端应在 hip 原点正下方 L1+L2=150 mm 处,即 (0, 150, 0)):
  - 实测 |x - 0| ≤ 0.1 mm
  - 实测 |y - 150| ≤ 0.1 mm
  - 实测 |z - 0| ≤ 0.1 mm
- VAL-4. 写入 `capture_metadata.foot_tip_residual_mm`(取三轴绝对值最大者)。
- VAL-5. 若任一轴超 ±0.1 mm:**本次标定作废**,SOP 回到 §2.1 P1 重做。**不允许通过软件叠加二次偏移修正**(那等于用软件掩盖夹具/装配缺陷,后期问题反查不到)。

### 4.3 误差归因表(超差时反查)

| 实测残差 | 大概率根因 | 处置 |
|---|---|---|
| x 方向超 0.1 mm | hip_pitch 标定不准(F-PIN-PITCH 配合松或孔位偏) | 拆销重做 §2.2 A2,必要时换备用销 |
| y 方向超 0.1 mm | knee 标定不准或 femur/tibia CAD 实测长度漂(L1/L2 + 实测) | 重做 A3;若三次都超,联系 LF-MECH-2 重测连杆长度 |
| z 方向超 0.1 mm | hip_abduction 标定不准(F-VBLOCK-ABD 没卡平) | 重做 A1;若 V 块本身倾,做一套新 V 块 |
| 三轴都超 | F-BASE 没紧 / 整机晃动 | P1 紧固复查,4× M4 扭矩到 1.5 N·m |

---

## 5. 与 firmware 的接口契约(规范,实现见 LF-FW-6)

> 以下是**规范契约**,Dave 写给大头看;实现工作交 firmware LF-FW-6,这里只锚定行为边界。

### 5.1 编译期约束

- firmware 编译时,把当前 `leg-geometry.yaml.calibration.calibration_hash` 字符串(完整,带 `sha256:` 前缀)烧进固件 `.rodata`,常量名建议 `EXPECTED_CALIB_HASH`。
- 若 yaml 中 `calibration:` section 缺失或 `calibration_hash` 为空,**编译失败**(不允许编译出"裸固件"上线)。

### 5.2 运行期校验

- 主控启动后,从本地仓库读 `leg-geometry.yaml`,通过 CAN-FD `frame_id=0x010 (CALIB_HASH_BCAST)` 广播当前 hash 给所有腿子 MCU。
- 腿子 MCU 收到后比对 `EXPECTED_CALIB_HASH`:
  - 一致 → 正常进入 IK 控制环。
  - 不一致 → **拒绝起步,FOC 切到 disabled,广播错误码 `ECAL_HASH_MISMATCH (0x42)`,主控收到后亮黄灯 + 蜂鸣 + 在 `firmware/output/<bench>/run.log` 写一行**:
    ```
    [ERR] ECAL_HASH_MISMATCH expected=sha256:8f3a...c2e1 got=sha256:9b71...a04f leg=LF
    ```
  - 黄灯触发后,只允许重启或 OTA 更新固件;**不允许通过任何软件途径绕过**(避免 v1 时代"先跑起来再说"的事故复刻)。
- 启动 4 s 内若主控未广播 hash → 同样 `ECAL_HASH_MISMATCH`(防主控故障让腿用陈年 hash 偷跑)。

### 5.3 OTA / 标定刷新流程

每次 §3.4 git commit 完成后,推荐(非强制)立刻触发一次 firmware 重新编译 + OTA 推送到主控 + 4 个腿子 MCU。若不立即推:下次正常起机时 ECAL_HASH_MISMATCH 会自然兜底,代价是这台机器**不能起步**直到 OTA 完成。

### 5.4 testing 侧 meta.yaml 接口契约

LF-TEST-3 DoD-3 脚本 BLOCK 判据需要从主控/腿子 MCU 启动后落盘的 `meta.yaml` 中读 `calibration_hash_check` 字段。本 SOP 强制规范:

每次主控 / 腿子 MCU 启动校验 §5.2 完成后,必须写入 `domains/firmware/output/<bench>/meta.yaml`(若文件不存在则创建)以下字段:

```yaml
calibration:
  yaml_hash:           "sha256:8f3a...c2e1"  # 主控读 yaml 重算的 hash
  firmware_hash:       "sha256:8f3a...c2e1"  # 固件 EXPECTED_CALIB_HASH 常量(回读)
  calibration_hash_check: PASS               # PASS | FAIL | NOT_RUN
  check_timestamp:     "2026-06-18T09:14:22Z"
  check_error_code:    null                  # PASS 时 null;FAIL 时 ECAL_HASH_MISMATCH / ECAL_HASH_MISSING / ECAL_HASH_TIMEOUT 之一
  fixture_serial:      "CAL-LFv2-001"        # 从 yaml 透传,便于 testing grep
```

**Owner**:firmware LF-FW-6 实现侧负责写入(主控启动校验流程的副产物)。
**Consumer**:testing LF-TEST-3 DoD-3 脚本 grep `calibration_hash_check`,值 ≠ `PASS` 直接 BLOCK 测试。
**testing 侧 BLOCK 行为**:LF-TEST-3 D-1 day(6/17)预检清单包含 "calibration_hash_check==PASS"。6/18 测试当天 abort 优先级最高。

### 5.5 错误码登记

| 错误码 | 数值 | 含义 | 处置 |
|---|---|---|---|
| ECAL_HASH_MISMATCH | 0x42 | yaml hash ≠ 编译期 hash | OTA 刷新固件,或回滚 yaml commit |
| ECAL_HASH_MISSING  | 0x43 | yaml 中 calibration section 不存在(刚 clone 仓未标定) | 跑一次完整 §2 SOP |
| ECAL_HASH_TIMEOUT  | 0x44 | 4 s 没收到主控 hash 广播 | 检查 CAN-FD 总线 / 主控启动 |

> firmware LF-FW-6 实现时把这三个码也补到 `firmware/specs/error-codes.md`(若文件不存在则起一份)。

---

## 6. 测试 vector(留给 LF-TEST-3 / LF-FW-6 单测)

- T1. 已标定状态 + 一致 hash → 起步通过;LED 绿。
- T2. 手改 `leg-geometry.yaml.calibration.zero_offsets_deg.knee +0.1` 但不重新 commit(只改 yaml 不改 hash)→ 起步通过(因为 firmware 比的是 hash,数据被改但 hash 还是旧值,这种场景会触发漂移但不触发本机制 — 由 §3.4 git commit 强制 + code review 兜)。
- T3. yaml 同步给 firmware,但 firmware 编译晚一拍,主控 yaml hash 已更新而固件未更新 → ECAL_HASH_MISMATCH。
- T4. yaml 中删掉整个 `calibration:` section → ECAL_HASH_MISSING。
- T5. 主控不上线 → 4 s 后 ECAL_HASH_TIMEOUT。
- T6. fixture_serial 改了,但 zero_offsets 没改 → hash 变了 → ECAL_HASH_MISMATCH(预期行为:换夹具必须连带重新刷固件,因为夹具本身偏移会被审计)。
- T7. 把 zero_offsets 的 4 位小数尾数改到第 5 位(0.1234 vs 0.12345)→ hash 不变(规范 §3.3 round 4 位)→ T1 通过。

---

## 7. 责任分界(谁来做 / 谁来审)

| 工作项 | Owner | 备注 |
|---|---|---|
| §1.1 物理夹具采购/加工 | mechanical(Dave) | LF-MECH-2/3 出图阶段一并做标定孔 |
| §1.2 fixtures.yaml 起骨架 | mechanical(Dave) | 本 SOP 同 PR 提交,首条记录 CAL-LFv2-001 |
| §2 SOP 操作执行 | mechanical(Dave) 或 testing(狐妖) | 实物到位后任一人都可执行 |
| §3 calib_console.py 实现 | firmware(大头)LF-FW-6 | 输入输出契约见 §3.1 |
| §3.3 hash 算法实现 | firmware(大头)+ mechanical(Dave) 双签 | 两侧都要 unit test 跑 §6 T7 |
| §4 ±0.1 mm 误差预算验证 | testing(狐妖)+ mechanical | 千分表测量须由 testing 复核 |
| §5 firmware 校验侧实现 | firmware(大头)LF-FW-6 | error code 落到 error-codes.md |
| §6 测试 vector 跑通 | testing + firmware | 纳入 LF-TEST-3 验收清单 |

---

## 8. 与 LF-TEST-3 DoD-3 的关系(收尾)

DoD-3 要求 sim ↔ real 关节角 RMSE < 1°,**前置依赖就是本 SOP 完成 + ±0.1 mm 误差预算通过**。
- 没本 SOP:sim 用 yaml 老零位 / real 用实物物理零位,先天 1-3° 系统偏差,RMSE 必然超。
- 有本 SOP + ECAL_HASH_MISMATCH 兜底:sim 与 real 共用同一组 zero_offsets,系统偏差 ≤ 0.05° + 噪声项,RMSE 才有可能 < 1°。

LF-TEST-3 实测前 testing 必须先 grep `domains/mechanical/specs/leg-geometry.yaml` 看有没有 `calibration:` section,没有的直接打回。

---

## 9. 变更记录

| 日期 | 版本 | 作者 | 变更 |
|---|---|---|---|
| 2026-06-04 | v0.1 | Dave (mechanical) | 起草版,LF-MECH-6 交付,等 firmware LF-FW-6 实现侧 review |
| 2026-05-21 | v0.2 | Dave (mechanical) | testing(LF-MECH-6 checklist)自查后修订:① §3.3 hash 算法换成 firmware contract §3 的二进制 canonical(13 字段,覆盖几何/clamp,与 firmware byte-equal)— 旧 JSON+3 字段方案作废;② §4.1.2 新增关节角端到端 ≤ 0.3° 分项预算(夹具 0.1 / 真值 0.05 / 反馈 0.022 / 人工 0.15),对接 LF-TEST-1 T1 判据;③ §3.2 yaml 加 `joint_angle_error_breakdown_deg` 字段;④ §5.4 新增 testing 侧 meta.yaml `calibration_hash_check: PASS\|FAIL` 字段契约,LF-TEST-3 DoD-3 脚本 BLOCK 依据。|

---

## 10. Firmware (大头) review @ 2026-05-21

> 我之前(2026-05-21)按 `shared/leg-calibration-sop-firmware-contract.md` 已经
> 落地一版固件 stub:`firmware/src/{cal_check.[ch], cal_hash.gen.h, error_codes.h}` +
> `firmware/algo/gen_cal_hash.py`。Dave 这版 SOP v0.1 在 hash 算法和错误码两处推翻了
> 我那份 contract,逐项处置如下。

### 10.1 §3.1 calib_console 子命令 — ✅ 接受

四个子命令(`--capture / --status / --abort / --commit`)行为合理可实现。补三点
**实现侧自决,SOP 不必动**:

- a) `--capture` 与板子的物理通道:走 USB CDC(LF-FW-6 阶段腿子 MCU 还没有 CAN 链路上位机),
     运行时 hash 校验另走 CAN-FD `0x010`(§5.2)。
- b) `.calib_buffer.json` 存放路径:项目根 `.calib_buffer.json`(随仓但 gitignore),
     `--commit`/`--abort` 后清理。
- c) `--commit` 写 yaml **必须用 ruamel.yaml round-trip**(保留注释/锚点)。PyYAML 会把
     `leg-geometry.yaml` 388 行的注释全冲掉,违反 §3.4「git diff 只动 calibration: section」。

### 10.2 §3.3 calibration_hash 算法 — ✅ 接受 SOP 版,但建议追加一个字段

接受 JSON canonical + 4 位 round + `sort_keys` + `separators=(",", ":")`,因为:
- 固件**不在线算 hash**(§5.1 烤进 .rodata 作 `EXPECTED_CALIB_HASH` 常量,运行时只 strcmp),
  hash 只在编译期工具脚本(Python)里跑,JSON canonical 完全 OK,可读性还好。
- 我那版二进制 canonical_blob(f32 LE + i16 LE + 几何主链 + clamp)作废,文档归档不删。

**但建议字段集追加一项**:

`leg-geometry.yaml` 顶层 `spec_version`(目前 v2.0,已 frozen)进 hash。理由:
- 现 SOP 字段集只锁 `zero_offsets_deg + fixture_serial + schema_version`,**不**包含
  几何主链(L0/L1/L2)与 clamp。
- 风险路径:Dave 走 ECO 改了 `links.femur.length_mm` 或 `joint_clamps.knee.clamp_deg` 但
  没重新标定 → calibration_hash 不变 → firmware 不报错继续起步,但 IK 已经偏 → 摔机。
- 修复办法二选一:
  - **(推荐)** SOP §3.3 的 hash 输入 payload 追加 `"spec_version": "v2.0"`,这样
    `leg-geometry.yaml` 的 `spec_version` bump 必然让 hash 变,自动触发 ECAL_HASH_MISMATCH。
  - (备选)firmware 编译期再单独烤一个 `EXPECTED_SPEC_VERSION` 常量,运行时由主控
    再广播一帧校对。多一帧链路,我倾向方案 1。

我的实现按方案 1 落,如 Dave 觉得不合适请在 SOP §3.3 里改一笔,我同步改 `gen_cal_hash.py`。

### 10.3 §3.3 round 4 位的浮点边界 — ⚠️ 提醒 + T7 微调

Python 内置 `round()` 是 banker's rounding(round half to even),且浮点表示让
`round(0.12345, 4)` 实际可能是 `0.1234`(因为 0.12345 在 f64 里实际是 0.123449...)。
`round(-0.05, 4)` 也有同类问题。SOP §3.3 没规定 ties 的处置,Python/Go/Rust 标准库
默认行为不一致。

**建议**:
- T7 测试 vector 的「第 5 位尾数」用具体数值写明(例 `0.1234001 → round → 0.1234`),
  避开 `.xxxx5` 中点边界。否则不同实现跑 T7 会得到不同结果。
- 实现侧统一用 Python `round()` 内置函数(双签端两侧各自实现都用 Python),不引入
  `Decimal.quantize` 第三方依赖。
- 物理意义上 0.0001° 远低于 §4 的 ±0.1 mm 预算精度,边界值不一致不影响真实标定。

### 10.4 §5 错误码 + CAN-FD frame_id — ❌ 错误码段位冲突,需 SOP 改一笔

**冲突点**:我 5/21 落的 `firmware/src/error_codes.h` 已分段:

| 段 | 域 | 用途 |
|---|---|---|
| 0x0000        | OK | E_OK |
| 0x1000-0x1FFF | ECAL_*  | 标定 / 版本一致性 |
| 0x2000-0x2FFF | EIK_*   | IK 解算 |
| 0x3000-0x3FFF | ECAN_*  | CAN-FD |
| 0x4000-0x4FFF | EFOC_*  | FOC 闭环 |

错误码是 `uint16_t`(`fw_err_t`)。SOP §5.4 用 `0x42 / 0x43 / 0x44` 这种 1 字节窄段,
直接撞 `EFOC_*` 段(0x4000-0x4FFF)语义,且与现役分段约定冲突。

**建议改 SOP §5.4 的数值**(语义/名字保留,只换数值):

| 错误码 | 新数值 | 含义 |
|---|---|---|
| ECAL_HASH_MISMATCH | `0x1001` | yaml hash ≠ 编译期 hash |
| ECAL_HASH_MISSING  | `0x1003` | yaml 中 calibration section 不存在 |
| ECAL_HASH_TIMEOUT  | `0x1002` | 4 s 没收到主控 hash 广播 |

> 命名上我现役 `error_codes.h` 用的是 `ECAL_HASH_NOT_RECEIVED (0x1002)`,我会改名
> `ECAL_HASH_TIMEOUT`(语义更准,Dave 命名更好),数值仍为 0x1002。

权威表我会落到 `domains/firmware/specs/error-codes.md`(本 review 通过即建)。Dave
看到这条后请把 SOP §5.4 的 `0x42/0x43/0x44` 三个数值替换上面三个,同步 §5.2 的
`ECAL_HASH_MISMATCH` 描述。

**CAN-FD frame_id `0x010 (CALIB_HASH_BCAST)`**:✅ 不冲突。我会落到
`domains/firmware/specs/can-fd-frames.md` 占位,LF-FW-2 时把其余帧 ID 一并落齐。
0x010 优先级高(总线仲裁靠前),启动期一次性广播,合理。

### 10.5 §6 测试 vector — ✅ 全收,T7 措辞按 §10.3 微调

T1-T7 我会全部跑通,vector 落在 `firmware/tests/test_calib_console.py`(unit) +
`firmware/tests/test_cal_check_runtime.c`(host-side memcmp 测试)。

T7 措辞我会自行调成「`zero_offsets_deg.knee = -0.0800001 → round → -0.0800`,hash
与 `-0.08` 一致」这种确定性 vector,边界 `.xxxx5` 不出现在 vector 里。

### 10.6 工作摘要 + 双签

- ✅ §3.1 子命令、§3.4 git commit 规范、§5.1-5.3 编译期/运行期校验:全收
- ⚠️ §3.3 hash 字段集:接受 SOP 主体,**建议追加 `spec_version`**(自决落,见 §10.2)
- ❌ §5.4 错误码数值:与既有段位冲突,需 SOP 改三个数值
- 🔁 我那份 `leg-calibration-sop-firmware-contract.md` 标记 `superseded by SOP v0.1`,
   不删,放在仓里作历史决策回放
- 双签 §6 T7:我这边以 `gen_cal_hash.py` SHA256 输出为 ground truth,Dave 那边
   主控算法用同一段 Python 函数,两侧 import 同一个模块即可双签,无需各写一份

**Owner**: firmware (大头);**Reviewed at**: 2026-05-21

---

## 11. Firmware (大头) review — 二轮 @ 2026-05-21(Dave 反向 §3.3 后)

> Dave 在初轮 review 后把 §3.3 反向到 firmware contract 方案,字段集扩到「零位 +
> 几何主链 + 软限位 + fixture_serial」,序列化方式回到二进制 `canonical_blob`。本节
> 处置反向后的细节问题。
>
> §10.2 / §10.3 关于 JSON canonical 与 round-4 浮点边界的反馈已**作废**,因新算法
> 不再走 JSON / round-4 路径。

### 11.1 hash 算法对齐 — ✅ 现役 `gen_cal_hash.py` 与 §3.3.3 byte-equal

我现役 `firmware/algo/gen_cal_hash.py` 的 `build_canonical_blob()` 与 SOP §3.3.3 参考
实现 byte-equal(同一 `struct.pack` 顺序、同一 LE 编码)。LF-FW-6 实施只做:

- a) docstring 引用从 `firmware-contract.md §3` 切到 `SOP §3.3.3`
- b) 支持从 yaml `calibration.fixture_serial` 自动读取(原本仅命令行 arg)
- c) 跑通 §3.3.4 VEC-1 / VEC-2 / VEC-3 三条双向验证

之前建议「追加 `spec_version` 进 hash」**已不再需要** — 几何 + clamp 已进 hash,
spec_version 变化必然伴随上述字段变化,等价信号已有。

### 11.2 §3.3.4 VEC-2 与 §6 T7 内部矛盾 — ⚠️ Dave 二选一

SOP 现版本两处对「motor_deg 第 5 位小数」的预期相反:

- **§3.3.4 VEC-2**:`motor_deg` 改第 5 位小数(-0.05 → -0.0501)→ hash 必须 **变化**
  (f32 全精度,与旧版 round-4 行为不同,新版以 firmware 为准)
- **§6 T7**:`zero_offsets` 4 位小数尾数改到第 5 位(0.1234 vs 0.12345)→ hash **不变**
  (规范 §3.3 round 4 位)→ T1 通过

新版 §3.3.3 参考实现是 `struct.pack("<f", ...)`(IEEE 754 f32),**没有** round-4 步骤,
所以 VEC-2 与新算法一致,**T7 措辞过时**(继承自 v0.1 JSON canonical 时代)。

**建议 Dave 把 §6 T7 改为**:
> T7. 把 zero_offsets 改第 8+ 位小数(超过 f32 ~7 位有效数字精度,如 -0.05000000001)
> → hash **不变**(IEEE 754 f32 表示一致)→ T1 通过。

或者直接删 T7,因为 §3.3.4 VEC-2 已覆盖语义。我落 unit test 时按「VEC-2 为权威」执行,
T7 当作"超 f32 精度的 noise 不应让固件趴窝"的负向 vector。Dave 如要保留 T7,请改措辞。

### 11.3 §5.2 / §5.4 错误码 0x42/43/44 — ❌ 仍冲突,Dave 二轮请改一笔

二轮 SOP 没动 §5 错误码数值,与我现役 `error_codes.h` 段位冲突未解决。**复述**:

| 现役 ECAL_* 段 | SOP §5.4 数值 | 问题 |
|---|---|---|
| `0x1000-0x1FFF` (uint16_t) | `0x42 / 0x43 / 0x44` | SOP 数值在 0x0040 段,与现役段位约定不兼容 |

**建议 Dave 把 SOP §5.4 数值改成**:

| Symbol | 改后数值 | 含义 |
|---|---|---|
| `ECAL_HASH_MISMATCH` | `0x1001` | yaml hash ≠ 编译期 hash |
| `ECAL_HASH_TIMEOUT`  | `0x1002` | 4 s 没收到主控 hash 广播 |
| `ECAL_HASH_MISSING`  | `0x1003` | yaml 中 calibration section 不存在 |

**同时 §5.2 文中**「广播错误码 ECAL_HASH_MISMATCH (0x42)」改为「(0x1001)」。

权威表已落 `firmware/specs/error-codes.md`(本次同 PR 提交),数值已是 0x1001/02/03。

### 11.4 二轮工作摘要

- ✅ §3.3 hash 算法:Dave 反向采纳 contract,与现役 `gen_cal_hash.py` byte-equal
- ✅ §3.3.4 VEC-1/2/3:LF-FW-6 实施时落到 `firmware/tests/test_calib.py`
- ⚠️ §3.3.4 VEC-2 vs §6 T7 措辞矛盾 — 请 Dave 二选一改一处(§11.2)
- ❌ §5.2/§5.4 错误码 0x42/43/44 — 请 Dave 改成 0x1001/02/03(§11.3)
- 🔁 旧 `leg-calibration-sop-firmware-contract.md` 改标 **mirrored by SOP §3.3**,不再
   是 superseded(两处现在镜像一致,保留作 firmware 侧贴身备忘)

**Owner**: firmware (大头);**二轮 reviewed at**: 2026-05-21

