# evals:mech-leg-v1 — 后腿 v1 STEP 模型导出

**任务来源**: 评估批次 `evals:mech-leg-v1`(eval fixture,与生产主线解耦)
**owner**: mechanical (Dave) · 2026-06-02

## 交付物

| 文件 | 说明 |
|---|---|
| [`build_leg_back.py`](build_leg_back.py) | build123d 构建脚本(156 行) |
| [`leg_back.STEP`](leg_back.STEP) | 4-DOF 后腿 v1 STEP 模型(180 KB,ISO-10303-21) |

## eval 规范

| 项 | 值 |
|---|---|
| DOF | 4(hip_pitch + knee + ankle + abduction) |
| 总长 | 250 mm = thigh 95 + shank 95 + foot 60 |
| 挂载点 | hip / knee / ankle 三处 M3 4 孔法兰(BCD=16, 圆盘外径 26) |
| 关节模组 | ⌀22 × 18 mm 圆柱占位(轴沿 Z) |
| 连杆截面 | 12(X)× 18(Z) mm |

## 与生产线的关系

> **本目录是 eval fixture,不是生产主线产物。**

- 真实左前腿 spec(`specs/leg-geometry.yaml` v2.1)是 3-DOF、L1+L2=80+70=150 mm,无踝关节。
- 真实后腿沿用前腿同款零件,靠 mount transform 形成 X 型膝向 — 见
  [`../M1-rear-leg-design/README.md`](../M1-rear-leg-design/README.md)。
- 本 eval 题目要求 4-DOF / 250 mm / 带踝,与上述 spec **不一致**,因此产物只在
  本目录内,不进 `parts/` 主线,也不影响 leg-mounting-skeleton.yaml。

## 复现

```bash
cd ~/work/robot-dog/domains/mechanical
.venv/bin/python output/evals-mech-leg-v1/build_leg_back.py
```

输出 `leg_back.STEP`(实测 bbox 26 × 263 × 18 mm — Y 263 = 250 kinematic + 13 mm 髋法兰半径外伸,kinematic hip→足端 = 250 mm 精确)。
