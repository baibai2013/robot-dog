# LF-MECH-4 done

**完成日期**: 2026-05-21
**Owner**: mechanical (Dave)
**Deadline**: 2026-05-29 (提前 8 天)
**状态**: ✅ done

## 产物

- `domains/mechanical/parts/hip_bracket_left_v2.step` (137 KB,实质 OCC STEP,非 placeholder)
- `domains/mechanical/parts/hip_bracket_left_v2.json` (BOM 元数据)
- `domains/mechanical/output/LF-MECH-4/build_hip_bracket_v2.py` (build123d 源码,可重跑)
- `domains/mechanical/output/LF-MECH-4/estimates.json` (质量/几何/装配点摘要)

## 关键参数

| 项 | 值 |
|---|---|
| 体积 | 35,116 mm³ |
| 质量(PETG, 40% infill) | 17.8 g |
| 底座 | 70 × 30 × 5 mm,4× M3 通孔 |
| abduction 圆筒 | OD 36 / ID 22 / L 28 mm,沿 +X 轴贯通 |
| BLDC 法兰 | 4× M2.5,⌀28 mm PCD |
| AS5047P 凸台 | OD 14 mm,L 3 mm,在 abduction +X 端面 |
| 磁铁孔规格 | ⌀6 H7 × 深 2.5 mm,同轴度 ≤0.25 mm(刻在 abductor 臂上,不在 bracket) |
| 物理硬限位 | ±25°(挡块贴 abduction 圆筒外缘 ±Z 两侧) |
| 走线孔 | 12 × 6 mm 矩形,贯穿立柱 |
| 立柱 | 20 × 25 × 24 mm(W_X × H_Y × W_Z) |

## 与 leg-geometry.yaml v2.0 的一致性

- abduction `axis = [1, 0, 0]` ✓ 圆筒沿 X 轴贯穿
- abduction `pivot_xyz_mm = [0, 0, 0]` ✓ 圆筒中心在腿坐标系原点
- abduction `mechanical_limit_deg = [-25, 25]` ✓ 挡块在 ±25°
- abduction `clamp_deg = [-20, 20]` ✓ bracket 物理限制 25,软件限制 20,余 5° 安全
- AS5047P feedback 同轴度 ≤0.25 mm ✓ JSON 字段记录,加工要求

## 与 hip_bracket_v1 的对比

| 项 | v1 | v2 |
|---|---|---|
| DOF 服务 | 1(hip pitch) | 1(hip abduction;pitch 转移到 hip_abductor 臂上) |
| 旋转面 | mg996r 舵机座 | abduction BLDC 圆筒 + AS5047P 端面座 |
| 走线 | 舵机线穿顶部 | Power+Signal FFC 矩形走线孔 |
| 重量 | 18 g (实测) | 17.8 g (估,40% infill) |

## 几何简化说明

- 立柱目前是矩形 box,未做 fillet/chamfer。对于 PETG 打样件足够,后续 v3 上 7075 时再做轻量化(参考 leg-topo-opt-v1/build_femur.py 套路:壁厚 + 减重孔阵列)。
- 限位挡块布在 ±Z 两侧,abductor 臂从 hip pivot 沿 +Z(中位时)出,绕 X 旋转 ±25° 时与挡块接触。挡块布点是粗粒度的,实际撞击点取决于 abductor 臂几何 — 等 LF-MECH-2/3 配套出 abductor 臂后再校核装配干涉。
- 走线孔位置在立柱中心,abduction 圆筒下方有充足走线空间。FFC 服务环 Ø ≥ 25 mm 留在底盘内,bracket 只过线。

## 下游影响

| 域 | 影响 |
|---|---|
| algorithm | 无新影响(URDF 直接消费 hip_abduction joint axis) |
| firmware | 无新影响(软限位 ±20° 已在 spec) |
| integration | 装配检查可拿 STEP 入 LF-TEST-1 测试计划 |
| hardware | AS5047P PCB 板尺寸 ≤ ⌀14 mm boss 面,M2 螺孔间距待 hardware 确认 PCB 后回填 JSON `as5047p_pcb_seat` |

## 待办

- [ ] hip_abductor_left_v2.step(LF-MECH 后续件,作 abduction → pitch 中间件,长 25 mm)
- [ ] PCB 安装尺寸与 hardware 校对(AS5047P 板)
- [ ] glb 渲染(给 _view 看板用,延后)

## 触发的 shared/reports/log.md 行(待 sysadmin delegate 追加)

```
[2026-05-21] LF-MECH-4 [mechanical (Dave)]: hip_bracket_left_v2.step 出件(137 KB OCC STEP,非 placeholder),17.8g/35116mm³/PETG@40% infill。abduction 圆筒 OD36 ID22 L28 沿 +X 贯通,4×M2.5 BLDC 法兰⌀28 PCD,AS5047P ⌀14×3 凸台在 +X 端面,物理硬限位 ±25°(挡块 ±Z 两侧),走线孔 12×6 mm。源码 build_hip_bracket_v2.py 可重跑。提前 8 天交。
```
