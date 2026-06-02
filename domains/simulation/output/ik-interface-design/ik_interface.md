# 单腿混合 IK 接口设计 — v1.1

**Spec ID**: `ik-interface-v1`
**Date**: 2026-05-21
**Owner**: simulation (喵喵球)
**Status**: draft → 等 firmware 实现 / integration lint
**Consumers**: `domains/firmware/algo/ik_2dof.py`(替换现役实现)、上层笛卡尔规划器

## 0. 范围与非目标

**本模块只做**:单点 IK 求解 + 单步关节增量限位 — 给定足端目标 `(x,y[,z])` 与上一周期关节角,返回本周期可执行的关节角 + 状态码 + 标志位。

**本模块不做**:
- ❌ 轨迹平滑、贝塞尔/样条插值 — 由上层笛卡尔规划负责。
- ❌ 多周期前瞻规划、加加速度(三阶 jerk)整形 — 由上层规划负责。
- ❌ 多腿协调、步态状态机 — 由 gait planner 负责。
- ❌ 动力学(扭矩、惯量补偿)— 由独立 dynamics 模块。

**调用契约**:外部以 ≥ 100 Hz 周期下发独立目标点 + 上一周期关节角。本模块每次调用是无状态纯函数(状态由调用者通过入参 `q_*_prev_deg` 与 `last_solver_path` 注入),不缓存历史。

**关于 "jerk-limit" 用词**:本 spec 中所说"jerk-limit"实为单步**关节角度增量限位**(即角速度上界 ω_max·dt),而非严格的三阶 jerk。任务文档原文措辞如此,且与 firmware 现有舵机驱动层语义一致;真三阶 jerk 整形由上层规划做,见 §7.5 末尾说明。

## 1. 任务描述与 v1 几何前提

任务文档原文写"3-DOF 几何反解"。但 `domains/mechanical/specs/leg-geometry.yaml` v1.0(frozen) 中:

> `dof_per_leg: 2  # v1 = hip_pitch + knee;v2 增加 hip_abduction 时升 v2.x`

**裁定**:本 spec 的解析主路径按 **2-DOF**(矢状面 hip_pitch + knee)实现,与现役 firmware/CAD 一致。
**3-DOF 扩展占位**见 §10,等 mechanical 出 v2 spec(增加 hip_abduction)再实现。

---

## 2. 坐标系与几何参数(引自 mechanical spec)

引用源:`domains/mechanical/specs/leg-geometry.yaml` v1.0

| 项 | 值 | 来源字段 |
|---|---|---|
| 原点 | 髋关节 pitch 旋转中心 | `joints.hip.pivot_xyz_mm = [0,0,0]` |
| +X | 机器狗前进方向 | spec §坐标系约定 |
| +Y | 重力方向(向下) | 同上 |
| L1(femur) | **80 mm** | `links.femur.length_mm` |
| L2(tibia) | **70 mm** | `links.tibia.length_mm` |
| 平面 | XY 矢状面 | spec §坐标系约定 |
| hip 角度 clamp | **[60°, 120°]** | `joint_clamps.hip.clamp_deg` |
| knee 角度 clamp | **[5°, 88°]** | `joint_clamps.knee.clamp_deg` |
| 工作空间外径 | 149.4 mm | `workspace.effective_outer_radius_mm` |
| 工作空间内径 | 108.7 mm | `workspace.effective_inner_radius_mm` |
| 站立姿态参考点 | (0, 130) mm | `workspace.reachable_region_xy.typical_stand_xy_mm` |

**舵机角约定**(必须与现役 firmware 一致,否则 FK/IK 配对错):
- `hip_servo = 90°` ⇔ femur 沿 +Y(竖直向下,中位)
- `hip_servo` 增大 ⇔ femur 末端在矢状面内向后摆(x 减小)
- `knee_servo = 0°` ⇔ tibia 与 femur 共线(完全伸直,**奇异点**)
- `knee_servo` 增大 ⇔ 膝盖向前突,tibia 向 -X 反侧折叠

---

## 3. 函数签名

### 3.1 Python(firmware 主语言)

```python
from dataclasses import dataclass, field
from enum import IntEnum, IntFlag

# ── 主状态码:返回 IKResult.status,严重度从低到高 ──
# 调用者决定路由:< OUT_OF_REACH 视为成功(舵机可写);≥ OUT_OF_REACH 需上层处理。
class IKStatus(IntEnum):
    OK              = 0   # 解析解收敛,无 clamp/jerk 限制
    OK_DLS          = 1   # 解析解奇异 → DLS 兜底成功(残差 < dls_tol_mm)
    OK_CLAMPED      = 2   # 关节角越 clamp,已裁剪到边界
    OK_JERK_LIMITED = 3   # 单步关节增量超 ω_max·dt,本周期推到限位以内,目标方向不变
    OUT_OF_REACH    = 4   # 目标在工作空间外,已投影到最近可达点
    DLS_DIVERGED    = 5   # DLS 迭代未收敛,返回最佳估计;上层应降级或停车
    INTERNAL_ERROR  = 6   # 数值异常(NaN/Inf),应触发 firmware fault

# ── 标志位:多约束可同时触发,bit-OR 累加 ──
# 主 status 只取最高严重度,其余靠 flags 暴露;上层用于诊断/告警/回放。
class IKFlags(IntFlag):
    NONE                = 0
    JOINT_CLAMPED       = 1 << 0   # hip 或 knee 被裁到 clamp_deg 边界
    JERK_LIMITED        = 1 << 1   # Δq 被限位到 ω_max·dt
    DLS_USED            = 1 << 2   # 本周期走 DLS 路径
    WORKSPACE_PROJECTED = 1 << 3   # target 被投影到工作空间内
    HYSTERESIS_HOLD     = 1 << 4   # 处于滞回带 (σ_enter, σ_exit) 且上轮是 DLS,继续 DLS
    SOLVER_FALLBACK     = 1 << 5   # 解析与 DLS 均未达 tol,选残差较小者返回

@dataclass
class IKResult:
    hip_deg:     float           # hip 舵机角(deg),保证 ∈ [60, 120]
    knee_deg:    float           # knee 舵机角(deg),保证 ∈ [5, 88]
    status:      IKStatus        # 主状态(取最高严重度)
    flags:       IKFlags         # 所有触发的约束标志(可 OR)
    residual_mm: float           # FK(返回角) 与 target 的距离(mm)
    solver_path: str             # "analytic" | "analytic_clamped" | "dls" | "projected"
                                 # 上层把它原样回传到下一次调用,作为 hysteresis 状态
    sigma_min:   float           # 本次解处的雅可比最小奇异值(mm/rad),用于诊断/log

def solve_ik_2dof(
    # —— 目标 + 当前关节状态(hysteresis 状态由调用者传入,模块自身无状态)——
    target_x:        float,           # 足端目标 x (mm),腿坐标系
    target_y:        float,           # 足端目标 y (mm),腿坐标系
    q_hip_now_deg:   float,           # 当前 hip 舵机角(deg);DLS 迭代起点 + jerk-limit 基准
    q_knee_now_deg:  float,           # 当前 knee 舵机角(deg)
    *,
    # —— 上一周期求解器路径(hysteresis 关键状态)——
    last_solver_path: str = "analytic",   # 来自上次返回的 IKResult.solver_path;
                                          # 仅在 σ_min ∈ [σ_enter, σ_exit] 滞回带内使用
    # —— 控制周期(jerk-limit 单位换算)——
    dt_s:            float = 0.01,        # 控制周期(秒);默认 100 Hz
    # —— 几何参数(默认值 = leg-geometry.yaml v1.0)——
    l1:              float = 80.0,
    l2:              float = 70.0,
    hip_clamp_deg:   tuple = (60.0, 120.0),
    knee_clamp_deg:  tuple = (5.0, 88.0),
    # —— 滞回阈值(见 §5.3)——
    sigma_enter:     float = 5.0,         # σ_min < sigma_enter → 进 DLS
    sigma_exit:      float = 9.0,         # σ_min > sigma_exit  → 退回解析;sigma_enter < sigma_exit
    # —— DLS 参数(见 §6)——
    dls_lambda_max:  float = 0.1,
    dls_max_iter:    int   = 20,
    dls_tol_mm:      float = 0.5,
    # —— jerk-limit / 单步关节增量上界(见 §7.5)——
    omega_hip_max_dps:  float = 200.0,    # MG996R 实测带载上界,留 1.6× 余量;deg/s
    omega_knee_max_dps: float = 200.0,
) -> IKResult:
    ...
```

### 3.2 C(firmware MCU 端等价)

```c
typedef enum {
    IK_OK = 0, IK_OK_DLS, IK_OK_CLAMPED, IK_OK_JERK_LIMITED,
    IK_OUT_OF_REACH, IK_DLS_DIVERGED, IK_INTERNAL_ERROR
} ik_status_t;

typedef enum {
    IK_FLAG_NONE                = 0,
    IK_FLAG_JOINT_CLAMPED       = 1 << 0,
    IK_FLAG_JERK_LIMITED        = 1 << 1,
    IK_FLAG_DLS_USED            = 1 << 2,
    IK_FLAG_WORKSPACE_PROJECTED = 1 << 3,
    IK_FLAG_HYSTERESIS_HOLD     = 1 << 4,
    IK_FLAG_SOLVER_FALLBACK     = 1 << 5,
} ik_flags_t;

typedef enum { IK_PATH_ANALYTIC, IK_PATH_ANALYTIC_CLAMPED, IK_PATH_DLS, IK_PATH_PROJECTED } ik_path_t;

typedef struct {
    float       hip_deg;
    float       knee_deg;
    ik_status_t status;
    uint32_t    flags;          // ik_flags_t bit-OR
    float       residual_mm;
    ik_path_t   solver_path;    // 调用者下次原样回传
    float       sigma_min;
} ik_result_t;

ik_result_t solve_ik_2dof(
    float tx, float ty,
    float q_hip_now,  float q_knee_now,
    ik_path_t last_solver_path,
    float dt_s
);  // 其他参数走编译期常量(geometry / clamp / sigma 阈值 / ω_max),省调用栈
```

### 3.3 契约保证(无论 status / flags 如何,以下不变量必须满足)

1. 返回的 `hip_deg ∈ [60, 120]`、`knee_deg ∈ [5, 88]` — clamp 由 IK 模块负责,下游直接写舵机。
2. 单步增量上界:`|hip_deg − q_hip_now_deg| ≤ omega_hip_max_dps · dt_s`(knee 同),即使本次 status = OUT_OF_REACH。
3. 不抛异常 / 不 panic — 任何异常路径都用 status 返回;NaN/Inf 入参 → status = INTERNAL_ERROR 且 hip/knee = q_*_now(原地保持)。
4. 函数纯函数无状态(除几何常量与编译期参数);hysteresis / 历史完全靠入参 `last_solver_path` 与 `q_*_now`。
5. 计算时间上界:解析路径 < 50 µs(ESP32 80 MHz),DLS 路径 < 500 µs(20 次迭代上界)。
6. **status / flags 一致性**(可机械校验):
   - `flags & DLS_USED` ⇒ status ∈ {OK_DLS, DLS_DIVERGED}
   - `flags & WORKSPACE_PROJECTED` ⇒ status = OUT_OF_REACH
   - `flags & JOINT_CLAMPED` ⇒ status ≥ OK_CLAMPED
   - `flags & JERK_LIMITED` ⇒ status ≥ OK_JERK_LIMITED
   - status = OK ⇒ flags = NONE

---

## 4. 解析解主路径(2-DOF 几何反解)

### 4.1 推导

设腿坐标系下足端目标 P=(x, y),原点在 hip pivot。令:
- d² = x² + y²,d = √(x² + y²) — 足端到 hip 距离
- α = atan2(y, x) — 目标相对 +X 轴的极角
- L1, L2 — femur / tibia 长度
- 内角 θ_knee_inner = ∠(femur, tibia) 在膝关节处(180° = 完全伸直)
- β = ∠(femur, hip→foot 矢量) 在 hip 处

由三角形 hip-knee-foot 应用余弦定理:

```
余弦定理(对角 θ_knee_inner 即对边 d):
  d² = L1² + L2² − 2·L1·L2·cos(θ_knee_inner)
⇒ cos(θ_knee_inner) = (L1² + L2² − d²) / (2·L1·L2)        ────(1)
⇒ θ_knee_inner = acos(...)                                 ────(2)

余弦定理(对角 β 即对边 L2):
  L2² = L1² + d² − 2·L1·d·cos(β)
⇒ cos(β) = (L1² + d² − L2²) / (2·L1·d)                     ────(3)
⇒ β = acos(...)                                            ────(4)
```

### 4.2 转换到舵机角(必须与现役 firmware 一致)

```
knee_servo = 180° − θ_knee_inner                           ────(5)
hip_servo  = 90° − (α − β)·(180/π)                         ────(6)
```

公式 (6) 的两项含义:
- `90°` 是中位偏置(hip_servo=90 ⇔ femur 沿 +Y)
- `(α − β)` 选择"膝盖向前突"分支(knee 向 -X 反侧折叠);若选 `α + β` 即另一分支(膝盖反向),不符合机械约束。

### 4.3 主路径状态判定

```
if d > L1 + L2:                  # 超外径
    → 走 §7 工作空间投影
if d < |L1 − L2| (= 10mm):       # 数学死区(实际不可达,极少发生)
    → 走 §7 工作空间投影
if cos(θ_knee_inner) ∉ [−1, 1]:  # 浮点裕度
    → clamp 到 [−1, 1] 后继续
求得 (hip_servo, knee_servo)
检查雅可比条件数(§5):
    if 接近奇异: → 走 §6 DLS
    else:        → 仅 clamp 后返回
```

---

## 5. 奇异点判据(雅可比条件数)

### 5.1 雅可比

记 q = (q_hip, q_knee) 为关节角(rad),p = (x, y) 为足端坐标。FK:

```
x = L1·cos(φ1) + L2·cos(φ1 + φ2_rel)
y = L1·sin(φ1) + L2·sin(φ1 + φ2_rel)
```
(φ1, φ2_rel 是从舵机角线性变换到的"数学连杆角",符号变换详见 fk_2dof.py)

```
J = [ ∂x/∂q_hip   ∂x/∂q_knee ]
    [ ∂y/∂q_hip   ∂y/∂q_knee ]
```

### 5.2 奇异条件

**几何角度**:`det(J) = L1·L2·sin(θ_knee_inner)`
当 θ_knee_inner → 180°(膝盖完全伸直)或 → 0°(膝盖完全折叠),`sin(θ_knee_inner) → 0`,J 退化为 1 维。

**v1 实际触发场景**:
| 条件 | 何时发生 | 已被防御? |
|---|---|---|
| θ_knee_inner ≥ 175°(knee_servo ≤ 5°) | 目标接近外径边界 | clamp_deg.knee 下限=5°(见 spec §4 singularity_cutoff) |
| θ_knee_inner ≤ 92°(knee_servo ≥ 88°) | 目标接近内径 | clamp_deg.knee 上限=88°,且属物理硬限位非雅可比奇异 |
| d < |L1−L2| | 目标进入 10mm 数学死区 | 工作空间投影截断 |

### 5.3 数值判据 + 滞回切换(hysteresis)

不直接算 det(J),而用 **最小奇异值 σ_min**(2×2 闭式):

```
σ_min² = 0.5·(trace − √(trace² − 4·det²))
其中:
  trace = J11² + J12² + J21² + J22²
  det   = J11·J22 − J12·J21
```

#### 为什么要滞回?

如果用单一阈值,`σ_min` 在阈值附近抖动会导致解析↔DLS 路径在相邻周期间反复切换。两条路径的解空间不完全一致(DLS 收敛点取决于起点 + 阻尼),输出的关节角会跳变,直接表现为**关节抖动**和**控制回路振铃**。100 Hz 周期下,这种切换抖动很容易把 PID 内环激出 30-50 Hz 的可闻噪声。

#### 双阈值定义

```
σ_enter < σ_exit              (本 spec 必要前提条件)

判据:
  状态机变量:last_solver_path ∈ {analytic, dls, ...}  (调用者注入)

  if last_solver_path != "dls" and σ_min < σ_enter:
      → 切到 DLS  (新进入;flags |= DLS_USED)
  elif last_solver_path == "dls" and σ_min > σ_exit:
      → 退回解析  (退出;flags 不带 DLS_USED)
  elif last_solver_path == "dls" and σ_enter ≤ σ_min ≤ σ_exit:
      → 继续 DLS  (滞回带内保持;flags |= DLS_USED | HYSTERESIS_HOLD)
  else (σ_min ≥ σ_exit 且上轮 analytic):
      → 解析  (远离奇异,正常路径)
```

#### 默认数值与依据(基于 v1 几何)

```
sigma_enter = 5.0  mm/rad
sigma_exit  = 9.0  mm/rad
gap         = 4.0  mm/rad
```

**推导**:对 2-link 平面臂,`σ_min ≈ L1·L2·|sin(θ_knee_inner)| / σ_max`,σ_max ≈ L1+L2 = 150 mm/rad(全伸直时上奇异值)。代入 v1 (L1=80, L2=70):

| θ_knee_inner | sin | σ_min (mm/rad) | knee_servo |
|---|---|---|---|
| 175° | 0.087 | **3.3** | 5°(clamp 下限) |
| 173° | 0.122 | **4.5** | 7°(贴近 σ_enter) |
| 170° | 0.174 | 6.5 | 10° |
| 165° | 0.259 | 9.7(贴近 σ_exit) | 15° |
| 160° | 0.342 | 12.8 | 20° |
| 145° | 0.574 | 21.4 | 35° |
| 90° (中位) | 1.000 | 37.3 | 90°(几何不可达,clamp 上限 88°) |

**含义**:
- σ_enter = 5.0 ≈ knee_servo 6–7°(贴近 clamp 下限 5°)→ 进入 DLS 的窗口刚好覆盖"clamp 极限附近"。
- σ_exit  = 9.0 ≈ knee_servo 14–15° → 退出 DLS 至少要离 clamp 下限 ~10° 才会回解析。
- gap = 4 mm/rad ≈ 8° 膝盖角宽度。100 Hz 下 knee 速度 200°/s ⇒ 单周期最多走 2°,需 ≥ 4 个周期才能横跨 gap → 不会因单次扰动来回翻。

**调参指引**(给 firmware 实测时):
1. 若观察到 `HYSTERESIS_HOLD` flag 占比过高(> 30%)→ gap 太大,降 σ_exit 至 7.0。
2. 若观察到 DLS↔analytic 切换频率 > 5 Hz(从 solver_path log 读)→ gap 太小,提 σ_exit 至 12.0。
3. 若 DLS 进入太早,正常区精度受影响 → σ_enter 降到 3.0(更严格才进 DLS)。

---

## 6. DLS(Damped Least Squares)数值兜底

### 6.1 算法

```
Δp_target = p_target − p_current
loop:
    J = jacobian(q_current)
    σ_min = smallest_singular_value(J)
    λ² = damping_schedule(σ_min)               # 见 §6.2
    Δq = J^T · (J·J^T + λ²·I)^(-1) · Δp_step   # Δp_step = Δp_target · step_size
    q_current += Δq
    if |Δp_target| < dls_tol_mm: return OK_DLS
    if iter > dls_max_iter:     return DLS_DIVERGED
```

step_size 默认 1.0;若残差跳增则自动减半(简单线搜索)。

### 6.2 阻尼 λ 选取策略

**目标**:正常工作区 λ=0(不影响精度),接近奇异时 λ 平滑增大(牺牲精度换稳定)。

**公式**(连续 ramp,以 σ_enter 为基准量纲):

```
if σ_min ≥ σ_enter:
    λ² = 0                                        # 正常工作区,DLS 退化为纯逆
else:
    λ² = λ_max² · (1 − σ_min / σ_enter)²          # 接近奇异,阻尼平滑增长
```

注:λ ramp 的"宽度"用 `σ_enter`(进入阈值)而非 `σ_exit`,因为只有在 σ_min < σ_enter 时才真的需要阻尼;在滞回带内(σ_enter ≤ σ_min ≤ σ_exit)虽然仍走 DLS 路径,但 λ ≈ 0,等价于普通 J⁺ 求解。

**默认参数**(可调):
- `λ_max = 0.1`(rad·mm,经验值;过大→收敛慢,过小→奇异附近振荡)
- `σ_enter = 5.0`(mm/rad)→ 即 λ ramp 起点
- `σ_exit  = 9.0`(mm/rad)→ 仅用于滞回切换,不进入 λ 公式

**调参指引**(给 firmware 实测时):
1. 先把 λ_max 设为 0.05,跑一遍工作空间扫描看残差最大值。
2. 若有 > 2 mm 残差或振荡 → λ_max 调大(0.1 → 0.2)。
3. 若正常区精度受影响 → σ_enter 调小(5 → 3),同时 σ_exit 等比例缩(9 → 6)以保持 gap。
4. 收敛失败 > 5%(`DLS_DIVERGED` 占比)→ dls_max_iter 加到 30,或减小 step_size。

### 6.3 触发条件汇总

DLS 启用条件(三选一,按 §5.3 hysteresis 状态机判定):
1. **新进入**:`last_solver_path ≠ "dls"` 且 `σ_min < σ_enter`。
2. **滞回保持**:`last_solver_path == "dls"` 且 `σ_enter ≤ σ_min ≤ σ_exit` → 继续 DLS,flags 加 `HYSTERESIS_HOLD`。
3. **强制 DLS**:工作空间投影后(§7.1)目标位置变化导致解析解越 clamp,且 σ_min < σ_exit — 用 DLS 推到投影点,避免 clamp 后 status 信息丢失。

---

## 7. 越界处理:工作空间裁剪

### 7.1 流程

```
if d > L1 + L2:                # 超外径
    p_clip = (L1 + L2 − ε) · (x/d, y/d)            # 沿径向收回到外径内
elif d < (L1 − L2):             # 进数学死区(|L1−L2|=10mm,几乎不会发生)
    p_clip = max(L1 − L2 + ε, eff_inner) · (x/d, y/d)
else:
    p_clip = (x, y)
```

ε = 0.5 mm 安全裕度,避免数值上紧贴边界再次触发奇异。

### 7.2 关节限位投影(更常触发)

直接径向裁剪只能处理外/内圆。但 clamp_deg 切出的实际可达环域**非圆形**(见 spec workspace.bbox_mm)。处理:

```
1. 算解析解(hip_servo, knee_servo)
2. 若有任一越 clamp:
     hip_servo  = clip(hip_servo,  60, 120)
     knee_servo = clip(knee_servo, 5,  88)
   → status = OK_CLAMPED
3. FK(clipped q) 得到实际可达点 p_actual
   residual = |p_target − p_actual|
4. residual 直接返回 — 不在 IK 模块再迭代逼近
   (因为 clamp 后已经是该方向上的极限,继续走 DLS 也跳不出)
```

**契约**:`OUT_OF_REACH` 与 `OK_CLAMPED` 都返回**离 target 最近的可达 (hip,knee)**,上层规划器读 `residual_mm` 决定是否报警/重规划。

---

## 7.5 单步关节增量限位(jerk-limit)

### 7.5.1 触发与公式

在解析/DLS/clamp 全部完成后,得到候选 `(hip_target, knee_target)`,与入参 `(q_hip_now, q_knee_now)` 比较:

```
Δhip  = hip_target  − q_hip_now_deg
Δknee = knee_target − q_knee_now_deg

Δhip_max  = omega_hip_max_dps  · dt_s
Δknee_max = omega_knee_max_dps · dt_s

if |Δhip| > Δhip_max or |Δknee| > Δknee_max:
    # 同比缩放(保持关节空间方向),而非各轴独立 clamp
    scale = min(1.0,
                Δhip_max  / max(|Δhip|,  ε),
                Δknee_max / max(|Δknee|, ε))
    hip_out  = q_hip_now_deg  + scale · Δhip
    knee_out = q_knee_now_deg + scale · Δknee
    flags |= JERK_LIMITED
else:
    hip_out  = hip_target
    knee_out = knee_target
```

**为什么同比缩放,而不是各轴独立 clamp**:独立 clamp 会改变关节空间运动方向 → 改变笛卡尔轨迹方向(把直线拐成折线),触发上层规划的"目标到达检测"误判。同比缩放只减速、不改方向,残差线性增长可预测。

### 7.5.2 默认数值与依据

```
omega_hip_max_dps  = 200°/s
omega_knee_max_dps = 200°/s
dt_s               = 0.01  (100 Hz)
⇒ 单周期单关节最大增量 = 2.0°
```

**依据**:MG996R 实测带载(stall-margin 50%)空载最大转速 ≈ 333°/s (60°/0.18s),实际带载约 250°/s。取 200°/s 留 1.25× 余量,避免:
- 舵机指令饱和(命令变化率超过执行能力)
- PWM 占空比单步抖动激发 50-200 Hz 机械共振

**调参口径**:
- 跌落或恢复阶段需要快速展腿 → 临时把 `omega_*_max_dps` 调到 300°/s(写代价:跟踪误差变大)。
- 缓速行走/精细 IK 调试 → 调到 100°/s(写代价:动态响应变慢)。

### 7.5.3 与上层"真 jerk 整形"的边界

本模块的 jerk-limit ≡ **角速度上界**(一阶限位),非数学意义上的 jerk(角加加速度,三阶)。
真 jerk 整形需要:
- 保留 q(t-1)、q(t-2) 两个历史点(本模块只接受 q(t-1) = `q_*_now`)
- 多周期前瞻规划

**分工**:
- IK 模块 → 单步 velocity clamp(防 servo 饱和、防共振激励)
- 上层笛卡尔规划 → 真 jerk 整形(S-curve、minimum-jerk trajectory),通过控制下发的 `target_x/y` 序列的二阶差分约束实现

---

## 7.6 仲裁优先级与冲突状态码

### 7.6.1 流水线顺序(强约束,实现必须按此排序)

```
┌─────────────────────────────────────────────────────────────┐
│  ① workspace projection         (§7.1, 改 target)            │
│        ↓                                                     │
│  ② solver selection: hysteresis (§5.3)                       │
│        ├─ analytic              (§4)                         │
│        └─ DLS                   (§6)                         │
│        ↓                                                     │
│  ③ joint clamp                  (§7.2, 改 (hip,knee))        │
│        ↓                                                     │
│  ④ jerk-limit                   (§7.5, 同比缩 (hip,knee))    │
│        ↓                                                     │
│  返回 IKResult                                                │
└─────────────────────────────────────────────────────────────┘
```

**设计依据**:
- ① 在最前:workspace 投影改的是**目标点**,后续 solver 必须用合法目标输入,否则解析公式可能进入分支错支。
- ② 解算:hysteresis 决定走哪条 solver。
- ③ joint clamp 在 jerk 之前:clamp 切割掉物理不可达的关节空间区域,jerk 只在合法区域内做单步限速;反过来 (jerk → clamp) 会出现"jerk 缩放后再被 clamp 二次截断",失去同比缩放的方向保持性。
- ④ jerk 在最后:任何上游决策(投影 / DLS / clamp)产生的目标关节角,都必须经过单步限速才发给舵机,这是硬安全门。

### 7.6.2 冲突时的主 status 仲裁

多约束同时触发,**主 status 取最高严重度**(IntEnum 数值大者),**flags 累加**全部触发的标志位。严重度顺序与 §3.1 IKStatus 枚举值一致:

```
INTERNAL_ERROR  > DLS_DIVERGED  > OUT_OF_REACH
> OK_JERK_LIMITED > OK_CLAMPED  > OK_DLS  > OK
```

**典型组合矩阵**:

| 触发的约束 | flags | 主 status | 调用者动作 |
|---|---|---|---|
| 都没触发 | NONE | OK | 直接写舵机 |
| DLS(无 clamp/jerk) | DLS_USED | OK_DLS | 直接写;监控 σ_min 趋势 |
| DLS + 滞回保持 | DLS_USED \| HYSTERESIS_HOLD | OK_DLS | 同上 |
| clamp(解析) | JOINT_CLAMPED | OK_CLAMPED | 写;上层考虑重规划 |
| clamp + jerk | JOINT_CLAMPED \| JERK_LIMITED | OK_JERK_LIMITED | 写;告警:跟踪滞后 |
| DLS + clamp + jerk | DLS_USED \| JOINT_CLAMPED \| JERK_LIMITED | OK_JERK_LIMITED | 写;3 重约束同时,**应触发上层重规划** |
| 投影(target 越外径) | WORKSPACE_PROJECTED | OUT_OF_REACH | 写投影点;上层必须重规划 |
| 投影 + jerk | WORKSPACE_PROJECTED \| JERK_LIMITED | OUT_OF_REACH | 同上;OUT_OF_REACH 严重度高于 JERK_LIMITED,主码不变 |
| 投影 + DLS + clamp + jerk | 全部 | OUT_OF_REACH | 已尽力;上层必须重规划 |
| DLS 不收敛 + jerk | DLS_USED \| JERK_LIMITED \| SOLVER_FALLBACK | DLS_DIVERGED | **降级或停车**;不应直接写 |
| 入参 NaN/Inf | NONE | INTERNAL_ERROR | hip/knee 原地保持;触发 firmware fault |

### 7.6.3 调用者解读规则

```python
# 给 firmware 主循环用的标准检查模式
result = solve_ik_2dof(...)

if result.status >= IKStatus.DLS_DIVERGED:
    enter_safe_mode()                  # 不写舵机,降级或停
    return

write_servo(result.hip_deg, result.knee_deg)   # 永远可以写,契约保证

if result.status >= IKStatus.OUT_OF_REACH:
    request_replan(result.residual_mm) # 上层重规划

if result.flags & IKFlags.JERK_LIMITED and consecutive_jerk_count > 5:
    # 连续多周期被限速 → 上层规划器轨迹太激进,提示降速
    notify_planner_too_aggressive()

# 滞回带保持本身不是异常,不触发额外动作,但应 log
log_diagnostic(result.solver_path, result.sigma_min, result.flags)
```

---

## 8. 完整算法伪码

```
solve_ik_2dof(tx, ty, q_hip_now, q_knee_now,
              last_solver_path, dt_s, ...):

    flags = NONE
    if isnan(tx) or isnan(ty) or isnan(q_hip_now) or isnan(q_knee_now):
        return IKResult(q_hip_now, q_knee_now, INTERNAL_ERROR, NONE, 0, "analytic", 0)

    # ──────── ① 工作空间投影(改 target)──────────
    d = sqrt(tx² + ty²)
    if d > L1+L2 - ε:
        s = (L1+L2 - ε) / d
        tx, ty = tx·s, ty·s
        flags |= WORKSPACE_PROJECTED
    elif d < |L1−L2| + ε:
        s = (|L1−L2| + ε) / max(d, ε)
        tx, ty = tx·s, ty·s
        flags |= WORKSPACE_PROJECTED

    # ──────── ② solver 选择(hysteresis)──────────
    # 先试解析,以其结果处的 σ_min 决定是否切到 DLS
    (hip_a, knee_a) = analytic_solve(tx, ty)        # 公式 (1)–(6)
    σ_min = sigma_min(jacobian_at(hip_a, knee_a))

    use_dls = False
    if last_solver_path == "dls":
        if σ_min ≤ σ_exit:
            use_dls = True
            if σ_min ≥ σ_enter:
                flags |= HYSTERESIS_HOLD
    else:  # 上轮非 DLS
        if σ_min < σ_enter:
            use_dls = True

    if use_dls:
        (hip_s, knee_s, dls_ok, residual_dls) = dls_iterate(
            start=(q_hip_now, q_knee_now), target=(tx,ty),
            λ_max, σ_enter, dls_max_iter, dls_tol_mm)
        flags |= DLS_USED
        if not dls_ok:
            # 选解析与 DLS 中残差较小者作为 fallback
            residual_a = fk_residual(hip_a, knee_a, tx, ty)
            if residual_a < residual_dls:
                (hip_s, knee_s) = (hip_a, knee_a)
                flags |= SOLVER_FALLBACK
        path = "dls"
    else:
        (hip_s, knee_s) = (hip_a, knee_a)
        path = "analytic"

    # ──────── ③ joint clamp ─────────────────────
    hip_c  = clip(hip_s,  60, 120)
    knee_c = clip(knee_s, 5,  88)
    if (hip_c ≠ hip_s) or (knee_c ≠ knee_s):
        flags |= JOINT_CLAMPED
        if path == "analytic": path = "analytic_clamped"

    # ──────── ④ jerk-limit(同比缩放)──────────
    Δhip,  Δhip_max  = hip_c  - q_hip_now,  ω_hip_max  · dt_s
    Δknee, Δknee_max = knee_c - q_knee_now, ω_knee_max · dt_s
    if |Δhip| > Δhip_max or |Δknee| > Δknee_max:
        scale = min(1.0,
                    Δhip_max  / max(|Δhip|,  1e-9),
                    Δknee_max / max(|Δknee|, 1e-9))
        hip_out  = q_hip_now  + scale · Δhip
        knee_out = q_knee_now + scale · Δknee
        flags |= JERK_LIMITED
    else:
        hip_out  = hip_c
        knee_out = knee_c

    # ──────── 主 status 仲裁(取最高严重度)──────
    p_actual = fk(hip_out, knee_out)
    residual = norm(p_actual − (tx_orig, ty_orig))   # 注:对原始未投影 target 算残差

    if   flags & SOLVER_FALLBACK and not dls_ok:  status = DLS_DIVERGED
    elif flags & WORKSPACE_PROJECTED:             status = OUT_OF_REACH
    elif flags & JERK_LIMITED:                    status = OK_JERK_LIMITED
    elif flags & JOINT_CLAMPED:                   status = OK_CLAMPED
    elif flags & DLS_USED:                        status = OK_DLS
    else:                                         status = OK

    return IKResult(hip_out, knee_out, status, flags,
                    residual, path, σ_min)
```

**实现要点**:
- ε = 0.5 mm(投影安全裕度)
- `tx_orig, ty_orig` 是入参原值,用于残差度量;`tx, ty` 是投影后的内部目标
- 解析路径不重算 σ_min(在解析候选处算一次即可,因为 σ_min 是关节角的函数)
- DLS 失败时仍返回最佳估计(`SOLVER_FALLBACK` flag),由上层根据 status 决定停车
- flags 的累加顺序严格按流水线;contract §3.3 的 6 条一致性是单元测试可机械验证的不变量

---

## 9. 测试向量(firmware 实现自检用)

由 simulation 用 v1 spec 计算给出。固件实现后必须全部通过(角度 ±0.5°,残差 ±0.5 mm)。

格式:`(tx, ty, q_hip_now, q_knee_now, last_solver_path)`,所有 dt_s = 0.01。

| # | 入参 | 期望 status | 期望 flags | 备注 |
|---|---|---|---|---|
| 1 | (0, 130, 90, 46, "analytic") | OK | NONE | 站立中位,hip≈90, knee≈46.6 |
| 2 | (40, 80, 90, 46, "analytic") | OK_JERK_LIMITED | JOINT_CLAMPED \| JERK_LIMITED | knee 解析≈107° → clamp 到 88;Δknee=42° > 2° 触发 jerk;严重度仲裁选 OK_JERK_LIMITED |
| 3 | (-40, 120, 108, 58, "analytic") | OK | NONE | 后摆姿态,角度变化在 jerk 内 |
| 4 | (0, 149, 90, 6.5, "analytic") | OK_DLS | DLS_USED | knee≈6.5° → σ_min≈4 < σ_enter,新进入 DLS |
| 5 | (0, 149, 90, 6.5, "dls") | OK_DLS | DLS_USED | 上轮已 DLS,σ_min 仍 < σ_enter,继续 DLS(无 HYSTERESIS_HOLD) |
| 6 | (0, 145, 90, 10, "dls") | OK_DLS | DLS_USED \| HYSTERESIS_HOLD | knee≈10° → σ_min≈6.5 在 [5,9] 滞回带,上轮 DLS → 继续 DLS |
| 7 | (0, 145, 90, 10, "analytic") | OK | NONE | 同位置,上轮解析,σ_min≈6.5 > σ_enter → 不切 DLS |
| 8 | (0, 140, 90, 14, "dls") | OK | NONE | knee≈14° → σ_min≈9.5 > σ_exit → 退回解析 |
| 9 | (0, 200, 90, 46, "analytic") | OUT_OF_REACH | WORKSPACE_PROJECTED \| JERK_LIMITED | 超外径投影到 (0,149.4);knee 增量 ≈40° > 2° |
| 10 | (130, 60, 60, 12, "analytic") | OK_CLAMPED | JOINT_CLAMPED | 前向极限,hip 贴 60°,knee Δ=0 |
| 11 | (0, 5, 90, 46, "analytic") | OUT_OF_REACH | WORKSPACE_PROJECTED \| JERK_LIMITED | 进死区(d=5 < 10),投影到内径 |
| 12 | (0, 130, 90, 46, "analytic") + 入参带 NaN | INTERNAL_ERROR | NONE | hip/knee 原地保持 |
| 13 | (0, 131, 90, 46, "analytic") | OK | NONE | 单步小目标变化,Δhip=0 Δknee≈0.7° < 2° → 无 jerk |
| 14 | (0, 130, 90, 30, "analytic") | OK_JERK_LIMITED | JERK_LIMITED | 目标解 knee≈46 但 Δknee=16°>2° → 缩放,本周期 knee 走到 32° |
| 15 | 滞回振荡测试:连续 100 周期 (tx,ty) 在 σ_min ≈ σ_enter ± 0.5 抖动 | n/a | n/a | DLS↔analytic 切换次数应 ≤ 2(无滞回则会 > 50) |

**生成脚本**:simulation 在交付时附 `test_vectors.py`(本目录,后续补)。脚本必须使用与本 spec 一致的常量(否则验收失败)。

---

## 10. v2 3-DOF 扩展占位(暂不实现)

mechanical 升 v2 增加 hip_abduction 后,3-DOF 解析解走"先去耦再 2-DOF"的标准方案:

```
输入 P = (x, y, z)(腿坐标系,原点在 hip_abduction 旋转中心)

step 1. hip_abduction:
    q_abd = atan2(z, y)            # 投影到 YZ 平面解
    L_yz  = sqrt(y² + z²) − offset_abd_to_pitch

step 2. 退化到矢状面 2-DOF:
    在新坐标 (x, L_yz) 上跑本 spec §4 的解析解
    得 (q_hip_pitch, q_knee)

step 3. 三角形可达性 + clamp 同 §7
```

**唯一需要 mechanical v2 spec 提供**:hip_abduction 关节轴方向、pivot 偏移、clamp。
**DLS 部分不变**:换成 3×3 雅可比即可,公式(λ schedule)完全复用。

**触发条件**:`mechanical/specs/leg-geometry.yaml.dof_per_leg ≥ 3` 时本 spec 升 v2,函数名改 `solve_ik_3dof`,新增 `target_z` 入参。

---

## 11. 与现役 firmware 的差异 (firmware 实现需更新点)

对照 `domains/firmware/algo/ik_2dof.py`(现役):

| 项 | 现役 | 本 spec | 变更原因 |
|---|---|---|---|
| 越界处理 | `raise ValueError` | 投影 + status | firmware 不能在主循环抛异常 |
| knee clamp | 无(返回值未裁) | [5, 88] | 同步 leg-geometry.yaml v1.0 |
| hip clamp | 无(返回值未裁) | [60, 120] | 同上 |
| 奇异点 | 无防御 | DLS + σ_enter/σ_exit 滞回 | 接近全伸直时 IK 数值不稳;单阈值会抖动 |
| 单步关节增量 | 无限位(直接写 servo) | 同比缩放至 ω_max·dt | 防 servo 命令饱和 + 共振激励 |
| 返回类型 | `tuple[float, float]` | `IKResult` 含 status / flags / residual / σ_min / solver_path | 上层需诊断与 hysteresis 状态回传 |
| hysteresis 状态 | 无概念 | 由调用者注入 `last_solver_path` | 保持模块纯函数,状态在调用方 |
| 接口语言 | 仅 Python | Python + C 等价签名 | MCU 端 C 实现需要 |

**迁移指引**(给 firmware):
1. 保留 `ik_2dof.py` 内部公式 (1)–(6),它们是对的。
2. 把 `raise ValueError` 改成走 §7.1 投影 + flags |= WORKSPACE_PROJECTED。
3. 加 clamp 调用,产生 JOINT_CLAMPED flag;在最后加 jerk-limit 同比缩放,产生 JERK_LIMITED flag。
4. DLS 单独写 `dls_solver.py`(纯函数,易测);上层主循环要保存上一周期 `result.solver_path` 作为下次 `last_solver_path` 入参。
5. 同步 `firmware/src/leg_pwm.c:21-24` 的 KNEE 限位 [0,90] → [5,88]。
6. 主循环 dispatcher 按 §7.6.3 的 4 段检查模式写:status ≥ DLS_DIVERGED 进 safe mode、写 servo、≥ OUT_OF_REACH 请求重规划、连续 JERK_LIMITED 提示规划器降速。

---

## 12. 验证清单(integration 域 lint)

**几何 / 参数一致性**
- [ ] L1, L2 与 `mechanical/specs/leg-geometry.yaml` 一致(80, 70)
- [ ] hip/knee clamp 与 spec `joint_clamps.*.clamp_deg` 一致
- [ ] σ_enter < σ_exit(契约前提)
- [ ] omega_*_max_dps · dt_s ≤ (clamp_max - clamp_min)(单步增量上界 < 整个关节行程,防一步冲过限位)

**功能正确性**
- [ ] 测试向量 §9 全通过(角度 ±0.5°,残差 ±0.5 mm)
- [ ] 工作空间扫描:hip ∈ [60,120] × knee ∈ [5,88] 步长 1°,FK→IK 往返误差 < 0.1 mm(99 分位)
- [ ] 边界扫描:目标在 effective_outer_radius_mm ± 1 mm 外侧 50 个采样,全部返回 OUT_OF_REACH 且 flags 含 WORKSPACE_PROJECTED
- [ ] 奇异扫描:knee_servo ∈ [5°, 6°] 区域 100 个采样,DLS_USED flag 命中率 > 80%,DLS_DIVERGED < 1%

**滞回正确性**
- [ ] 进入条件:从 σ_min > σ_exit 区域单步逼近至 σ_min < σ_enter,首次穿越 σ_enter 时 flags 应有 DLS_USED 且不带 HYSTERESIS_HOLD
- [ ] 滞回保持:在 σ_min ∈ (σ_enter, σ_exit) 滞回带内连续 10 周期(`last_solver_path="dls"`),flags 应每次都带 HYSTERESIS_HOLD
- [ ] 退出条件:从 σ_min < σ_enter 区域单步推到 σ_min > σ_exit,首次穿越 σ_exit 时 flags 不带 DLS_USED(返回解析)
- [ ] **抖动测试**(关键):σ_min 在 σ_enter 附近 ±0.5 mm/rad 来回扰动 100 周期,solver_path 切换次数 ≤ 5(无滞回会 > 50)

**仲裁优先级正确性**
- [ ] flags / status 一致性:所有 §3.3 列出的 6 条蕴含关系,在 1000 个随机入参下 100% 成立
- [ ] 流水线顺序:joint clamp 后的 jerk-limit 不应再被 clamp 二次截断(写一个 hip_now=60, target → 200° 的极端单测,验证最终 hip_out = 60 + ω·dt 而不是被 clamp 又拉回)
- [ ] 严重度仲裁:同时触发 OUT_OF_REACH + JERK_LIMITED + JOINT_CLAMPED 时主 status = OUT_OF_REACH

**契约保证**
- [ ] 关节 clamp 不变量:1000 随机入参,返回的 hip_deg 始终 ∈ [60,120],knee_deg ∈ [5,88]
- [ ] jerk 不变量:1000 随机入参,|hip_out − q_hip_now| ≤ ω_hip_max · dt_s,即使 status 是 OUT_OF_REACH 或 DLS_DIVERGED
- [ ] NaN/Inf 入参:返回 INTERNAL_ERROR,hip/knee = q_*_now(原地保持),不抛异常

**性能**
- [ ] 单点求解时间:Python (RPi/PC) < 200 µs,C (ESP32 80MHz) < 50 µs(解析路径)/ < 500 µs(DLS 路径)

---

## 13. 引用

- `domains/mechanical/specs/leg-geometry.yaml` v1.0(几何参数 / clamp / 工作空间)
- `domains/firmware/algo/ik_2dof.py`(现役解析公式参考)
- `domains/firmware/algo/fk_2dof.py`(配套 FK,DLS 内部使用)
- Buss & Kim, *Selectively Damped Least Squares for Inverse Kinematics*, 2005(DLS 算法源)
- `prd/leg-2dof-v1.md`(v1 leg PRD,验收对齐)

## 14. 变更记录

| 日期 | 版本 | 作者 | 变更 |
|---|---|---|---|
| 2026-05-21 | v1.0 | simulation (喵喵球) | 首版。按 mechanical leg-geometry v1.0 (2-DOF) 设计;3-DOF 留 §10 占位等 v2 spec |
| 2026-05-21 | v1.1 | simulation (喵喵球) | 解析↔DLS 滞回切换:σ_thresh(单一阈值)拆为 σ_enter=5 / σ_exit=9 mm/rad,新增 HYSTERESIS_HOLD flag。新增 jerk-limit(单步 ω·dt 同比缩放)与流水线仲裁 §7.5/§7.6:workspace→solver→clamp→jerk 强制顺序,主 status 取最高严重度,IKFlags 累加暴露所有触发的约束。函数签名重写:加 `last_solver_path` / `dt_s` / `omega_*_max_dps` / `sigma_enter` / `sigma_exit` 入参,IKResult 加 `flags` / `sigma_min` 字段,扩 IKStatus 加 OK_JERK_LIMITED。§3.3 加 6 条 status/flags 一致性契约,可机械单测。|
