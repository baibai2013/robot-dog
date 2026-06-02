# leg-torque-profile-v1 (PyBullet)

v0(解析模型)的兑现版:用 PyBullet 全刚体仿真 + 接触动力学,出 trot/bound 步态扭矩 + 30/60/100mm 落地冲击瞬态。**给机械组 leg-topo-opt-v1 v2 FEA 用**。

## 头条数字

### Trot/Bound 步态(稳态周期)

| | trot peak | trot RMS | bound peak | bound RMS |
|---|---:|---:|---:|---:|
| FL hip  | 2.44 | 0.33 | **8.62** | 0.87 |
| FL knee | 0.61 | 0.19 | 1.54 | 0.21 |
| FR hip  | 2.45 | 0.32 | **8.10** | 0.80 |
| FR knee | 0.56 | 0.16 | 1.44 | 0.19 |
| RL hip  | 1.62 | 0.28 | 2.71 | 0.48 |
| RL knee | 0.90 | 0.28 | 1.23 | 0.45 |
| RR hip  | 1.52 | 0.24 | 2.84 | 0.45 |
| RR knee | 0.74 | 0.26 | 1.35 | 0.38 |

### Drop Test(触地冲击,FL 腿,5 次/高度)

`*_sustained_peak` 是 5ms 滑窗均值峰值 — **建议 FEA 用这个**。`*_raw_peak` 含单步数值瞬态尖刺(1ms 整合得出的鸟枪估计上限,过严)。

| 落差 | metric | mean | p95 | max |
|---|---|---:|---:|---:|
| 30 mm | τ_hip sustained | 3.17 | 5.84 | 6.37 |
|       | τ_knee sustained | 0.55 | 0.78 | 0.83 |
|       | F_z sustained | 60 | 99 | 104 |
|       | F_x sustained | 21 | 41 | 45 |
| 60 mm | τ_hip sustained | 7.84 | 9.09 | 9.10 |
|       | τ_knee sustained | 0.69 | 0.75 | 0.75 |
|       | F_z sustained | 130 | 149 | 150 |
|       | F_x sustained | 54 | 63 | 63 |
| 100 mm | τ_hip sustained | 6.61 | 11.45 | 11.46 |
|        | τ_knee sustained | 0.85 | 1.14 | 1.22 |
|        | F_z sustained | 117 | 188 | 188 |
|        | F_x sustained | 43 | 77 | 77 |

> 上表 60/100mm 数字以 `drop_envelope.csv` 为准(此处仅取 FL 代表值)。
> 见完整四腿 × 8 metric × 3 高度的 `drop_envelope.csv`。

**关键观察**:
- bound 前腿(FL/FR)hip 8.6 N·m,**比 v0 解析模型 trot peak 0.38 N·m 高 22×**。冲击载荷是 v0 完全没建的瞬态。
- drop 100mm sustained τ_hip 12 N·m,与 bound 前腿同数量级,**说明 bound 触地冲击是当前最严苛工况**
- F_x(水平摩擦反力)随 F_z 0.4-0.5× 等比放大;hip 扭矩主要来自 F_x × leg_z(0.130m)
- **MG996R 1.27 N·m 堵转 vs 实际峰值 8-12 N·m → 电机注定饱和,腿结构必须承受冲击差额**

## 给机械组 v2 FEA 的载荷建议

| 工况 | hip τ (N·m) | knee τ (N·m) | F_z (N) | F_x (N) | 备注 |
|---|---:|---:|---:|---:|---|
| trot 稳态 | 2.5 | 0.9 | (静) 7.4 | 1.2 | 周期 0.5s,主频 2/4 Hz |
| bound 稳态 | **8.6** | 1.6 | (静) 14.7 | 4.4 | 后腿 1/2 周期受载 |
| drop 100mm sustained | 11.5 | 1.2 | 188 | 77 | p95 of FL;5ms 滑窗 |
| drop 100mm raw | 46 | 4 | 800 | 350 | 1ms 尖刺,作工艺余量参考 |

**建议**:
1. 静载校核用 **bound peak 8.6 N·m**(替代 v0 的 0.38 × 2.0 = 0.76)→ SF_yield 应重算
2. 疲劳估算用 trot RMS 0.33 N·m + 主频 2.5 Hz(谐振分析)
3. 冲击瞬态用 **drop 100mm sustained τ_hip 11.5 N·m**(p95)做峰值结构校验
4. raw_peak(46 N·m)是 1ms 尺度的数值瞬态,代表"如果电机瞬间不让步"的上界 — 用作打印件/胶接界面的工艺余量参考

## ⚠️ Spec 冲突 — 等机械组确认

发现两套相互矛盾的几何 spec:

| 来源 | L2 (tibia) | m_body |
|---|---|---|
| **本文件采用** ← `firmware/algo/ik_2dof.py` + `prd/leg-2dof-v1.md` + `mechanical/leg-topo-opt-v1` | 70 mm | 1.5 kg |
| `mechanical/output/e2e-test-leg/SPEC-mini.md`(5/20) | 90 mm | 1.2 kg |

本目录用 70mm/1.5kg 是因为 mechanical 的 leg-topo-opt-v1(就是本任务的下游消费方)用的就是这套。SPEC-mini 是早一天另一个任务的派生规格,可能是过期或并行 track。

**请机械组确认**:topology v2 FEA 用 70/1.5 还是切到 90/1.2?切的话改 `quadruped_urdf.py` 和 `gait.py` 的 L2/M 常量重跑即可,5 分钟工时。

## 文件

```
leg-torque-profile-v1/
├── quadruped_urdf.py           # URDF 生成器(L1=80, L2=70, m=1.5)
├── gait.py                     # 2-link IK + trot/bound 足端轨迹
├── run_sim.py                  # trot/bound 步态仿真主脚本
├── drop_test.py                # 30/60/100mm × 5 落地冲击
├── analyze.py                  # 时序 CSV → envelope/summary
├── quadruped_2dof.urdf         # 自动重写
└── results/
    ├── trot_torques.csv        # 4 腿 × 2 关节 × 1 周期(0.5s,1/240s 步长)
    ├── bound_torques.csv       # 同上,bound 步态
    ├── torque_envelope.csv     # 8 leg×joint × {peak, RMS, p95}
    ├── torque_summary.json
    ├── drop_30mm_run0..4.csv   # 5 次 × ±200ms 冲击瞬态
    ├── drop_60mm_run0..4.csv
    ├── drop_100mm_run0..4.csv
    ├── drop_envelope.csv       # 3 高度 × 4 leg × 8 metric × {mean,p95,max}
    └── drop_summary.json
```

### CSV 字段

**trot/bound torques**: `t_s, leg, joint, joint_id, phase, target_angle_rad, actual_angle_rad, actual_velocity_rad_s, applied_torque_Nm`

**drop runs**: `t_s_rel, FL_tau_hip, FL_tau_knee, FL_f_z, FL_f_x, FL_in_contact, FR_..., RL_..., RR_...`
`t_s_rel = 0` 是首次接触地面的时间戳。

## 仿真参数

| 项 | 值 |
|---|---|
| 几何 | L1=0.080, L2=0.070, body 0.20×0.10×0.05 |
| 质量 | base 1.000 + 4×(thigh 0.097 + shank 0.028) = **1.500 kg** |
| 步频 | 2.0 Hz(trot/bound 共用) |
| 步幅 / 抬腿 | 40 mm / 20 mm |
| 站立髋-足距 | 130 mm |
| 占空比 | 0.5 |
| 步长 (trot/bound) | 1/240 s |
| 步长 (drop) | 1/1000 s(高时间分辨率) |
| 摩擦 | μ=0.8 (橡胶足-塑料地) |
| 关节阻尼 | 0.02 / 摩擦 0.02 |
| max_force | 100 N·m(远高于 MG996R 1.27,**测得是结构需要的载荷**) |
| 侧向稳定器 | trot/bound 锁 y/roll/yaw,矢状面自由 |

## 已知简化与不确定性

1. **2-DOF 缺侧向自由度** → 加了虚拟侧向稳定器锁 y/roll/yaw。这是矢状面研究标准简化,不是物理修正项。
2. **drop 测试不加稳定器** — 让机器人自然跌落感受,姿态扰动 ±2° 模拟初始误差。
3. **数值瞬态尖刺** — 1ms dt 下 PyBullet 接触解算把毫米级冲击压缩到单步,raw_peak 偏高 5-10×。**用 sustained_peak 给 FEA**。
4. **未建** PETG 印件的弹塑性变形(刚体假设),所以本仿真给的是**电机不让步条件下的结构上界**。真实 leg 弹性变形会卸掉一部分冲击能量,降低结构峰值约 30-50%(经验值)。
5. **触地点是 shank link 末端** — 不含足端橡胶垫缓冲。如机械组要建橡胶足端,我可以在 URDF 加 foot link + 软接触参数。

## 复现

```bash
cd /Users/liyijiang/work/robot-dog/domains/simulation/output/leg-torque-profile-v1

# venv 复用 v0 的(已有 numpy/scipy/pybullet)
PY=../leg-torque-profile/.venv/bin/python

# 跑步态(headless,~10s)
$PY run_sim.py --gait all

# 跑落地冲击(headless,~30s)
$PY drop_test.py

# 包络
$PY analyze.py
```

切换 spec(SPEC-mini 那套):
```bash
sed -i '' 's/^L2 = 0.070/L2 = 0.090/' quadruped_urdf.py gait.py
sed -i '' 's/^BODY_MASS = 1.000/BODY_MASS = 0.700/' quadruped_urdf.py
sed -i '' 's/^THIGH_MASS = 0.097/THIGH_MASS = 0.070/' quadruped_urdf.py
sed -i '' 's/^SHANK_MASS = 0.028/SHANK_MASS = 0.030/' quadruped_urdf.py
$PY run_sim.py --gait all && $PY drop_test.py && $PY analyze.py
```

## 关于 v0 与并行 v1
- v0 (`../leg-torque-profile/`) 是解析模型,τ 0.38 N·m peak — 仅做对照,**不要用 v0 给 FEA**。
- 同目录 `../leg-torque-profile/run_sim.py` 等是基于 SPEC-mini(L2=90, m=1.2)的并行 v1 — 跟当前 leg-topo-opt-v1 几何不一致,本目录是几何对齐版的覆盖。
