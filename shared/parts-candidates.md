# 三关节 v2 标准件复用清单 — v0.1

**版本**: v0.1 — 2026-05-21(EOD 加急预备件)
**Owner**: mechanical (Dave)
**协签**: hardware (大法师) — LF-MECH-design-1 5/26 截止前回签 + BOM 与 LF-HW-2/3 一致性 ✅
**用途**: 落实 `leg-mech-build-process.md` C1 硬约束 — 三关节用 parts-lib 现成件,不自画。
**上游**:
- `shared/qdd-envelope.md v0.1`(QDD 模组对外接口)
- `build123d-parts-lib/parts/{actuators, fasteners, bearings, retainers, seals}/*`
- `actuators/BOM.md`(模组级 BOM)
- `mechanical/specs/leg-geometry.yaml v2.0`(三关节坐标 / 磁铁孔需求)
**下游**:
- LF-MECH-design-1 `actuators_instance.py` 直接 import 本表 part_id
- LF-MECH-2v2/3v2/4v2 link CAD 引用本表的紧固件 / 抱箍螺栓
- LF-HW-5(BOM 落 1k MOQ)需对账本表

---

## 0. 复用判定原则(三档)

| 判定 | 含义 | 占比目标 |
|---|---|---|
| ✅ **复用** | parts-lib 已有,直接 instance | ≥ 90% |
| 🟡 **改造** | parts-lib 有,需改尺寸/材料,可走 PR | ≤ 8% |
| 🆕 **新建** | parts-lib 没有,本项目新增,**必须写明理由 + 是否可贡献回 parts-lib** | ≤ 2% |

任何件标 🆕 必须在第 4 节列**新建理由 + 是否可贡献回 parts-lib + Owner**。

---

## 1. 关节模组(整模组复用)— C1 硬约束

| 序 | 关节 | parts-lib path | factory / STEP | 数量 | 判定 | 备注 |
|---|---|---|---|:---:|:---:|---|
| 1.1 | hip_abduction | `build123d_parts_lib.parts.actuators` | `assembly.py` 全模组 / `cache/qdd_module.step` | 1 | ✅ | bracket 抱箍夹 Φ45 主壳体 |
| 1.2 | hip_pitch | 同上 | 同上 | 1 | ✅ | abductor 抱箍夹 Φ45 |
| 1.3 | knee | 同上 | 同上 | 1 | ✅ | femur 抱箍夹 Φ45 |

**单腿模组合计**:3 套 QDD,**3× ≤120 g = ≤360 g**(模组总重),link 设计需把活动质量目标 70 g 严格用于 abductor + femur + tibia 主梁,模组重不进活动质量目标(模组直接挂在旋转轴上)。

> ⚠️ `qdd-envelope.md` §7.1 标记的"磁铁压入孔字段冲突",待 LF-MECH-design-1 协签时同步给 PM,可能走 ECO-002 删除 spec 中的磁铁孔字段。

---

## 2. 紧固件(全部复用 parts-lib)

### 2.1 link → QDD 输出法兰(每关节)

| 序 | 件名 | 规格 | parts-lib path | 数量/关节 | 判定 |
|---|---|---|---|:---:|:---:|
| 2.1.1 | 内六角圆柱头螺丝 | M2×6 ISO 4762,12.9 级 | `parts.fasteners.socket_head_screw.make_socket_head_screw(thread="M2", length=6)` | 6 | ✅ |
| 2.1.2 | 热压铜螺母(link 侧) | M2×3.5 | `parts.fasteners.threaded_insert.make_threaded_insert(thread="M2")` | 6 | ✅ |

> link 侧用热嵌螺母(7075-T6 件外协 CNC + 装配前热压),不直接攻螺纹(铝薄件攻 M2 易剥牙)。

### 2.2 抱箍紧固(每关节)— parent link 抱住 QDD Φ45 外圆

| 序 | 件名 | 规格 | parts-lib path | 数量/关节 | 判定 |
|---|---|---|---|:---:|:---:|
| 2.2.1 | 内六角圆柱头螺丝 | M3×16 ISO 4762,12.9 级 | `parts.fasteners.socket_head_screw.make_socket_head_screw(thread="M3", length=16)` | 2 | ✅ |
| 2.2.2 | 热压铜螺母(抱箍另一半) | M3×5(选用) **或** parent link 整体 CNC 直接攻 M3(7075 攻 M3 可行) | `parts.fasteners.threaded_insert.make_threaded_insert(thread="M3")` | 2 | ✅ / 🟡 |

> 7075-T6 攻 M3 螺纹强度足够,优先**直接攻牙**,不用热嵌(免装配工序);备选:parent link 设抱箍剖切线 + 2× M3 通孔 + M3 螺母锁紧。Dave 在 LF-MECH-design-1 阶段两案画 V1/V2 让 user 选。

### 2.3 single 腿合计紧固件

```
M2×6:  6 × 3 关节 = 18 颗
M3×16: 2 × 3 关节 =  6 颗
M2 热嵌: 6 × 3 关节 = 18 个
M3 热嵌(若选): 2 × 3 关节 = 6 个(可选,优先攻牙)
```

---

## 3. 走线 / 服务环辅助件(线缆固定,LF-HW-4 配合)

| 序 | 件名 | 规格 | parts-lib path | 数量/腿 | 判定 |
|---|---|---|---|:---:|:---:|
| 3.1 | 3M VHB 双面胶 | 1 mm 厚 × 4 mm 宽 | (耗材,不进 parts-lib) | ≈ 200 mm | — |
| 3.2 | FFC connector | Molex 0152671424 0.5mm 10P(power) + JST-SH 8P(signal) | (electronics 件,不进 mechanical parts-lib) | 2 + 2 | — |
| 3.3 | 线槽卡扣(可选) | 印刷件,与 link 一体打印或 7075 件机加 | 🆕(若需) | — | 🆕(可选) |

> 走线槽**优先一体集成到 link 几何**(LF-MECH-2v2 阶段在 femur/abductor/tibia 内侧开 4 mm × 6 mm 槽 — 见 leg-link-surface-plan.md §6),不另开零件。

---

## 4. 新建件(🆕)清单

**v0.1 阶段无 🆕 新建件**。

抱箍结构由 link 自身几何承担,不算独立零件;线槽集成到 link;紧固件全用 parts-lib;模组整体复用 actuators。

> 若 §2.2.1 抱箍方案改成抱箍块独立件(LF-MECH-design-1 user 选 V2 方案),则新增:
>
> - 🆕 `build123d_parts_lib/parts/clamps/round_clamp_phi45.py`(Φ45 圆形抱箍块)
> - 理由:parts-lib `clamps/` 目录尚未建立,而本项目三关节都需要 Φ45 抱箍
> - 是否贡献回 parts-lib:✅ **是**,通用度高
> - Owner:mechanical (Dave) 起草 + hardware (大法师) review
> - 截止:LF-MECH-design-1 5/26 之前先标注,5/29 之前完成 PR

---

## 5. AS5047P 编码器(走 QDD 模组自带,**无独立件需求**)

| 件 | 现状 | 处理 |
|---|---|---|
| AS5047P IC | QDD `encoder_cover.py` 自带 PCB 安装位 | 由 LF-HW-5 BOM 落电子件,不进 mechanical parts-lib |
| 磁钢 Φ6×3 | QDD `rotor_shaft` 末端 + `encoder_cover.py` 让位孔自带 | 同上 |
| AS5047P PCB | 自制 Φ20 mm 2 层板(JLC ¥5) | electronics(LF-HW-5)交付 |

> `leg-geometry.yaml v2.0` 中"关节末端 ⌀6 H7 磁铁压入孔"与 QDD 自带编码器**重复**。本表按"用 QDD 自带编码器"路线,link 上**不开**磁铁压入孔。详见 `qdd-envelope.md` §7.1。

---

## 6. 单腿活动质量回填(基于本表)

> 用于回填 `prd/leg-cf-shank-decision.md` 表 6 D1 行(7075 件实际质量)+ `leg-geometry.yaml` `mass_g_by_wall`。

| 部件 | wall_2mm | wall_3mm | wall_4mm | 来源 |
|---|---:|---:|---:|---|
| hip_abductor link(L0=25) | 待 LF-MECH-2v2 出 STEP 后回填 | — | — | build123d 体积 × 7075 密度 2.81 g/cm³ |
| femur link(L1=80,主梁可用 ≈ 35) | 待回填 | — | — | 同上 |
| tibia link(L2=70,主梁可用 ≈ 47) | 待回填 | — | — | 同上 |
| **3× QDD 模组** | ≤ 360 g | — | — | actuators BOM ≤ 120 g/个 |
| 抱箍/紧固件 | ≈ 5 g(M3×6 + M2×18) | — | — | 标准件称重估 |

**关键观察**:模组 360 g + link 活动质量 70 g 目标 = 总单腿 ≈ 430 g,**远超 v1 的 88 g**。这是 v2 升级 BLDC + 谐波减速 + AS5047P 的预期代价,与 v1 不直接对比。

---

## 7. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-21 | v0.1 | 加急预备件首版。三关节 = 3× QDD 整模组复用,紧固件全 parts-lib;0 件新建;抱箍方案 link 自身几何承担 / 抱箍块独立件 V1/V2 待 user 选;磁铁压入孔字段与 QDD 自带编码器冲突,待 ECO-002。 |
