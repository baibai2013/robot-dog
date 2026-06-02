# leg-torque-profile (v1 — PyBullet)

为机械组拓扑优化提供**动态**载荷边界条件:在 PyBullet 里跑现有 2-DOF 腿
的 trot/bound 步态,导出髋/膝关节一个完整步态周期内的力矩时序。直接当作
拓扑优化的边界载荷,而非仅以静态站立等效力矩做输入。

任务编号:`008017a5`

## 与 v0 的关系
本目录里同时还保留了一份 **v0 解析模型** 的产物(见下方"v0 残留文件"段);
v0 在 README 末尾就声明 PyBullet 仿真是 v1 计划项,本目录就是这一项的兑现。
机械组以 **v1 数据为准**;v0 仅作为对照参考保留。

主要差异:

| 项 | v0 (解析) | v1 (PyBullet) | 来源 |
|---|---|---|---|
| L2 | 70 mm | **90 mm** | 与最新 `SPEC-mini.md` 对齐 |
| m_body | 1.5 kg | **1.2 kg** | `SPEC-mini.md` §4 选型校核段 |
| 引擎 | numpy 解析力学 | PyBullet 全刚体仿真 + 接触动力学 | — |
| 步态 | trot / walk | **trot / bound** | 任务要求 |
| 主体俯仰 | 未建模 | 矢状面自由(锁侧滚/偏航) | — |
| 触地冲击 | 未建模 | 由刚体接触自然给出 | — |

## 产物

| 文件 | 内容 |
|---|---|
| `results/trot_torques.csv` | trot 步态稳态周期(0.5 s)、4 腿 × 2 关节 × 120 时间点的力矩时序 |
| `results/bound_torques.csv` | bound 步态同结构 |
| `results/torque_envelope.csv` | 每腿每关节的 \|τ\| 峰值 + RMS,16 行,可直接喂 FEA |
| `results/torque_summary.json` | 同上的 JSON 视图 |
| `quadruped_2dof.urdf` | 仿真用 URDF (脚本生成,跑一次即重写) |

### 时序 CSV 字段
```
t_s, leg, joint, joint_id, phase, target_angle_rad, actual_angle_rad,
actual_velocity_rad_s, applied_torque_Nm
```
- `t_s` — 周期内时间(0 到 1/freq);3 周期热身后已对齐到稳态
- `leg` — `FL` / `FR` / `RL` / `RR`
- `joint` — `hip` / `knee`
- `phase` — 该腿在本步态中的归一化相位 (0 是 stance 起点, 0.5 是 swing 起点)
- `applied_torque_Nm` — 关节实际施加的力矩;**已包含触地段地面反力沿
  运动学链向上传导的分量**,这正是结构需要承受的载荷,也是拓扑优化的
  关键输入

## 仿真参数

| 项 | 值 | 来源/理由 |
|---|---|---|
| 大腿 L1 | **80 mm** | `domains/mechanical/output/e2e-test-leg/SPEC-mini.md` |
| 小腿 L2 | **90 mm** | 同上 |
| 整机质量 | **1.2 kg** | SPEC-mini §4 |
| 大腿质量 | 70 g | 含舵机 + 印件 |
| 小腿质量 | 30 g | 印件 |
| 机身质量 | 700 g | 整机 1.2 - 4 × 0.1 (腿) - 100 (其他) |
| 髋关节范围 (URDF) | ±45° | 比 SPEC ±30° 略宽以留运动学余量,实际工作 ±25° 内 |
| 膝关节范围 (URDF) | -6° ~ +97° | SPEC 0–90° + 软限位 |
| 步频 | **2.0 Hz** | 周期 0.5 s,小型四足典型 |
| 步幅 | **0.04 m** | (L1+L2) 的 24%;落点在髋关节正下方附近 |
| 抬腿高度 | **0.020 m** | 平地越障安全余量 |
| 站立髋-足距 | **0.155 m** | 在 L1+L2=170 之内,留 ~9% 屈膝余量 |
| 占空比 | 0.5 | trot/bound 都用 50% stance |
| 仿真步长 | 1/240 s | PyBullet 默认 |

### 步态相位表
| | FL | FR | RL | RR |
|---|---|---|---|---|
| Trot (对角小跑)  | 0.0 | 0.5 | 0.5 | 0.0 |
| Bound (前后弹跳) | 0.0 | 0.0 | 0.5 | 0.5 |

### 摆腿轨迹
摆动相用 **cycloidal**(摆线)轨迹:落地与抬起处足端速度均为 0,避免冲击
峰值被纯几何不连续放大。支撑相为水平线性扫过,duty=0.5。

### 仿真域简化
- 2-DOF 腿没有外展自由度 → 不能抗侧滚。仿真中加了一个**只锁死侧向 y
  平移、滚转、偏航**的虚拟稳定器(机身在矢状面内自由),这是仅有 sagittal
  自由度系统的标准研究简化,不是物理修正项。
- 地面摩擦 μ=1.0,允许接触不滑。
- 关节阻尼 0.02 / 摩擦 0.02(软的);减速器/舵机内阻不在模型中。
- 力矩上限设到 10 N·m(远高于 MG996R 0.92 N·m 额定),**测得的是结构
  *需要* 承受的力矩**,而不是被电机饱和后削平的虚假平稳值。这是
  拓扑优化输入的正确语义:电机饱和时结构仍要承受冲击载荷。

## 关键输出 (峰值 / RMS, N·m)

| | trot peak | trot rms | bound peak | bound rms |
|---|---:|---:|---:|---:|
| FL hip   | 2.11 | 0.27 | 1.13 | 0.21 |
| FL knee  | 0.39 | 0.12 | 0.51 | 0.09 |
| FR hip   | 1.81 | 0.26 | 1.08 | 0.17 |
| FR knee  | 0.33 | 0.11 | 0.44 | 0.08 |
| RL hip   | 1.04 | 0.18 | **3.28** | **0.47** |
| RL knee  | 0.50 | 0.19 | **3.30** | **0.51** |
| RR hip   | 0.76 | 0.19 | **3.35** | **0.44** |
| RR knee  | 0.71 | 0.22 | **3.16** | **0.46** |

### 解读
- **Trot**:对角腿成对落地,载荷分散均匀,4 腿 RMS 0.11–0.27 N·m,
  峰值 ~2 N·m(冲击瞬间)。
- **Bound**:后腿对同步落地,撞击载荷集中,**RL/RR 髋膝峰值 ~3.3 N·m
  (是 trot 后腿的 3–4 倍)、RMS ~0.5 N·m**。
- **结论**:bound 是更严苛的载荷工况,**机械组拓扑优化建议以 bound 后腿
  为约束**(髋 ≥ 3.4 N·m、膝 ≥ 3.3 N·m,再叠加安全余量)。
- MG996R 额定 0.92 N·m → bound 工况下电机会饱和,**结构要承受冲击
  超量**,这就是为什么不能只按静态选型力矩做拓扑优化。

## 复现方法

```bash
cd /Users/liyijiang/work/robot-dog/domains/simulation/output/leg-torque-profile

# 一次性安装 (uv,arm64 Mac 需要从源码编译 pybullet)
uv venv --python 3.12 .venv
arch -arm64 env TMPDIR=/tmp ARCHFLAGS="-arch arm64" \
  uv pip install --python .venv/bin/python --no-binary pybullet \
  pybullet numpy scipy

# 跑两个步态 (headless,~10 秒)
arch -arm64 .venv/bin/python run_sim.py --gait all

# 可视化 (GUI)
arch -arm64 .venv/bin/python run_sim.py --gait trot --gui

# 调参
arch -arm64 .venv/bin/python run_sim.py --gait bound \
  --freq 2.5 --stride 0.05 --clearance 0.025 --height 0.150
```

## 文件

- `quadruped_urdf.py` — 由 SPEC 几何生成 URDF
- `gait.py` — 2-DOF 解析 IK + 步态足端轨迹生成器(trot / bound)
- `run_sim.py` — 主仿真脚本(headless / GUI 双模式)
- `results/` — 输出 CSV / JSON

### v0 残留文件(对照参考,**不要拿来做拓扑优化输入**)
- `results/hip_torque_trot.csv`, `hip_torque_walk.csv` — v0 解析髋扭矩
- `results/hip_spectrum_trot.csv`, `hip_spectrum_walk.csv` — v0 频谱
- `results/summary.json` — v0 头条数字
- `results/mass_budget_v0.md` — 整机质量估算(仍有效)

## 下游接口

**机械组**:把 `torque_envelope.csv` 直接做 FEA 边界条件,或读 `*_torques.csv`
做时频分析(疲劳寿命、共振)。

**机械组反馈通道**:若 bound 后腿载荷超出 PLA 印件容许应力,可:
(a) 后腿外加纤维加强;
(b) 改 walk(三足支撑,峰值力矩降至 ~1 N·m);
(c) 局部用尼龙/碳纤维填充料替代 PLA。

要尝试 (b),`gait.py` 里的 `PHASE_OFFSETS` 加 `walk` 条目并把 `duty`
调到 0.75 即可——目前仅实现 trot/bound 两种典型工况。

---
v1 建模与仿真:喵喵球(simulation 域),2026-05-21。
