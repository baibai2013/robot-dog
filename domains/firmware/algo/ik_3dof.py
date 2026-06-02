"""3-DOF IK 求解器:hip_abduction + hip_pitch + knee(robot-dog v2)。

扩 v1 `ik_2dof.py` 到 3-DOF。算法依据 simulation
`ik-interface-design/ik_interface.md` §10 的去耦方案:
  ① 先 hip_abduction 投影到 YZ 平面;
  ② 退化到矢状面 2-DOF;
  ③ joint clamp;
  ④ jerk-limit。

坐标系(腿坐标系):
  原点  = hip_abduction 旋转中心(髋外摆 pivot)
  +X    = 机器狗前进方向
  +Y    = 重力方向(向下)
  +Z    = 右侧(右手系)
  hip_abd  绕 +X 旋转(矢状面外旋,正向 = 腿向 +Z 外摆)
  hip_pitch / knee 在 hip_abd 旋转后的"局部矢状面"内

舵机角约定(本模块独立定义,见 §0 与 v1 spec 的差异):
  hip_pitch_servo_deg = 局部矢状面内 femur 与 +X 轴的夹角(CCW 正向)
                       0°  ⇔ femur 沿 +X(水平向前)
                       90° ⇔ femur 沿 +Y(竖直向下,中位)
                       120°⇔ femur 后摆 30°(向 -X 倾)
  knee_servo_deg     = 同矢状面内 tibia 相对 femur 旋转角(CCW 正向)
                       0°  ⇔ tibia 与 femur 共线(完全伸直,雅可比奇异)
                       60° ⇔ "knee 向前突"的站立姿态(stand)
                       180°⇔ tibia 完全反折回 femur 方向

数值常量:
  几何参数             与 mechanical/specs/leg-geometry.yaml 同源
  hip_abduction 偏移   等 mechanical leg-geometry v2.0(LF-MECH-1, 5/26)落地后回填,
                       当前默认 0.0(共轴假设)
  jerk / clamp 常量    与 firmware/src/joint_limits.h 镜像;改一处必须同步两处
  jerk 限幅 14000 / 50000 rad/s³ → DEC-07,见 firmware/output/ik-constraints-spec

调用方:firmware 主控 250 Hz 控制循环,每周期下发足端 (x, y, z) 目标。

§0  与 v1 / 既有 spec 的角度约定差异(已打开 ECO,等 mechanical 仲裁):
  v1 firmware 的 ik_2dof.py 用 `hip_deg = 90 − (α − β)·deg`,
  fk_2dof.py 用 `hip_rad = rad(90 − hip_deg)`。两者的几何含义(站立 (0,130) 时
  hip 应为多少)与 leg-geometry.yaml v1.0 §2 hip.zero_position 描述
  ("舵机 0° → femur 沿 +X;舵机 90° → femur 沿 +Y")**互相不一致**:
    - v1 代码若按字面公式跑,(0,130) 解出 hip=27.82°,而代码又被 leg_pwm.c
      clamp 在 [60,120] 内,导致 v1 实际站立姿态从未真正在 (0,130) 处稳定。
    - 本 spec 采用 leg-geometry.yaml 文字描述的约定(干净的 φ_femur=hip_servo
      在 +X CCW 体系),并验证 (0,130) 解出 (hip, knee) ≈ (62.19, 60.04),
      在 clamp [60,120]/[5,88] 内合法。
  本模块只对 v2 负责,不向后兼容 v1 fk/ik 的破公式。整改 v1 已委托给
  mechanical (Dave) 在 leg-geometry v2.0 时正式仲裁(见 shared/reports/log.md)。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum, IntFlag

# ─────────────────────────────────────────────────────────────
# 1. 几何 / 限位常量(必须与 joint_limits.h 一致)
# ─────────────────────────────────────────────────────────────

# femur / tibia(沿用 v1 数值,源自 leg-geometry.yaml v1.0)
LEN_FEMUR_MM = 80.0
LEN_TIBIA_MM = 70.0

# hip_abduction 外摆段 — 待 mechanical v2.0 spec 回填
OFFSET_ABD_TO_PITCH_MM = 0.0   # TODO(LF-MECH-1): hip_abd pivot 到 hip_pitch pivot 的 Y 距离

# 关节 clamp(deg)— 与 leg-geometry.yaml v1.0 一致;hip_abd 暂占位
HIP_PITCH_CLAMP_DEG = (60.0, 120.0)
KNEE_CLAMP_DEG      = (5.0, 88.0)
HIP_ABD_CLAMP_DEG   = (-25.0, 25.0)   # ±25° 占位,v2.0 spec 回填

# 工作空间(矢状面投影后,与 v1 一致)
WORKSPACE_OUTER_RADIUS_MM = LEN_FEMUR_MM + LEN_TIBIA_MM   # 150
WORKSPACE_INNER_RADIUS_MM = abs(LEN_FEMUR_MM - LEN_TIBIA_MM)   # 10
WORKSPACE_PROJECTION_EPSILON_MM = 0.5

# 单步关节增量上界(deg/s × dt)
OMEGA_HIP_ABD_MAX_DPS   = 200.0
OMEGA_HIP_PITCH_MAX_DPS = 200.0
OMEGA_KNEE_MAX_DPS      = 200.0

# 滞回阈值(矢状面 2-DOF 子问题用,sigma_min mm/rad)
SIGMA_ENTER = 5.0
SIGMA_EXIT  = 9.0

# DLS 兜底参数(v1 阶段不实现,LF-FW-4 接 dls_solver.c 后激活)
DLS_LAMBDA_MAX = 0.1
DLS_MAX_ITER   = 20
DLS_TOL_MM     = 0.5


# ─────────────────────────────────────────────────────────────
# 2. 状态码 / 标志位(与 sim ik_interface.md §3.1 对齐 + 3-DOF 扩展)
# ─────────────────────────────────────────────────────────────

class IKStatus(IntEnum):
    OK              = 0
    OK_DLS          = 1
    OK_CLAMPED      = 2
    OK_JERK_LIMITED = 3
    OUT_OF_REACH    = 4
    DLS_DIVERGED    = 5
    INTERNAL_ERROR  = 6


class IKFlags(IntFlag):
    NONE                = 0
    JOINT_CLAMPED       = 1 << 0
    JERK_LIMITED        = 1 << 1
    DLS_USED            = 1 << 2
    WORKSPACE_PROJECTED = 1 << 3
    HYSTERESIS_HOLD     = 1 << 4
    SOLVER_FALLBACK     = 1 << 5
    ABDUCTION_CLAMPED   = 1 << 6   # 3-DOF 新增:hip_abd 越 clamp


@dataclass
class IKResult3:
    hip_abd_deg:   float
    hip_pitch_deg: float
    knee_deg:      float
    status:        IKStatus
    flags:         IKFlags
    residual_mm:   float
    solver_path:   str       # "analytic" | "analytic_clamped" | "dls" | "projected"
    sigma_min:     float


# ─────────────────────────────────────────────────────────────
# 3. 工具函数
# ─────────────────────────────────────────────────────────────

def _clip(v: float, lo: float, hi: float) -> tuple[float, bool]:
    if v < lo:
        return lo, True
    if v > hi:
        return hi, True
    return v, False


def _isfinite_all(*vals: float) -> bool:
    return all(math.isfinite(v) for v in vals)


def _sigma_min_2dof(knee_servo_deg: float, l1: float, l2: float) -> float:
    """矢状面 2-link 雅可比最小奇异值(mm/rad)。

    几何:`σ_min ≈ L1·L2·|sin(θ_knee_inner)| / (L1+L2)`。
    knee_inner = 180° − knee_servo,所以接近 knee_servo=0(完全伸直)时 σ_min → 0。
    """
    knee_inner_rad = math.radians(180.0 - knee_servo_deg)
    return l1 * l2 * abs(math.sin(knee_inner_rad)) / (l1 + l2)


def _planar_2dof_fk(hip_pitch_deg: float, knee_deg: float,
                    l1: float, l2: float) -> tuple[float, float]:
    """矢状面 (X, L_yz) → 足端 (x, l_yz)。

    本 spec 干净约定:φ_femur = hip_pitch_servo_deg(从 +X CCW),
                     φ_tibia = φ_femur + knee_servo_deg。
    """
    phi_f = math.radians(hip_pitch_deg)
    phi_t = math.radians(hip_pitch_deg + knee_deg)
    x = l1 * math.cos(phi_f) + l2 * math.cos(phi_t)
    y = l1 * math.sin(phi_f) + l2 * math.sin(phi_t)
    return x, y


def _planar_2dof_ik(x: float, y: float, l1: float, l2: float
                    ) -> tuple[float, float, float, IKFlags]:
    """矢状面足端 (x, y) → (hip_pitch_servo, knee_servo, residual, flags)。

    front-branch(knee 向前突)解,自动做工作空间投影。不抛异常。
    """
    flags = IKFlags.NONE
    tx_orig, ty_orig = x, y

    d = math.hypot(x, y)
    eps = WORKSPACE_PROJECTION_EPSILON_MM
    outer = l1 + l2
    inner = abs(l1 - l2)

    # ── 工作空间投影 ──
    if d > outer - eps:
        s = (outer - eps) / max(d, 1e-9)
        x, y = x * s, y * s
        flags |= IKFlags.WORKSPACE_PROJECTED
        d = outer - eps
    elif d < inner + eps:
        if d < 1e-6:
            # 目标几乎在原点 — 没法定向投影,沿 +Y 方向投到内径
            x, y = 0.0, inner + eps
        else:
            s = (inner + eps) / d
            x, y = x * s, y * s
        flags |= IKFlags.WORKSPACE_PROJECTED
        d = inner + eps

    # ── 解析解(front-branch:φ_femur = α − β)──
    cos_knee_inner = (l1 * l1 + l2 * l2 - d * d) / (2 * l1 * l2)
    cos_knee_inner = max(-1.0, min(1.0, cos_knee_inner))
    knee_inner = math.acos(cos_knee_inner)
    knee_servo = 180.0 - math.degrees(knee_inner)

    alpha = math.atan2(y, x)
    cos_beta = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * max(d, 1e-9))
    cos_beta = max(-1.0, min(1.0, cos_beta))
    beta = math.acos(cos_beta)
    hip_pitch_servo = math.degrees(alpha - beta)

    fx, fy = _planar_2dof_fk(hip_pitch_servo, knee_servo, l1, l2)
    residual = math.hypot(fx - tx_orig, fy - ty_orig)

    return hip_pitch_servo, knee_servo, residual, flags


# ─────────────────────────────────────────────────────────────
# 4. 3-DOF 主入口
# ─────────────────────────────────────────────────────────────

def solve_ik_3dof(
    target_x: float,
    target_y: float,
    target_z: float,
    q_hip_abd_now_deg:   float,
    q_hip_pitch_now_deg: float,
    q_knee_now_deg:      float,
    *,
    last_solver_path: str = "analytic",
    dt_s: float = 0.004,                # v2 默认 250 Hz
    l1: float = LEN_FEMUR_MM,
    l2: float = LEN_TIBIA_MM,
    offset_abd_to_pitch_mm: float = OFFSET_ABD_TO_PITCH_MM,
    hip_abd_clamp_deg:   tuple = HIP_ABD_CLAMP_DEG,
    hip_pitch_clamp_deg: tuple = HIP_PITCH_CLAMP_DEG,
    knee_clamp_deg:      tuple = KNEE_CLAMP_DEG,
    omega_hip_abd_max_dps:   float = OMEGA_HIP_ABD_MAX_DPS,
    omega_hip_pitch_max_dps: float = OMEGA_HIP_PITCH_MAX_DPS,
    omega_knee_max_dps:      float = OMEGA_KNEE_MAX_DPS,
) -> IKResult3:
    """3-DOF IK:足端 (x,y,z) → (hip_abd, hip_pitch, knee) 舵机角。

    流水线(与 sim ik_interface §7.6.1 对齐 + 外摆去耦):
      ① hip_abduction 去耦(投影到 YZ 平面,绕 +X 旋转)
      ② 矢状面 2-DOF 解析(含工作空间投影)
      ③ joint clamp(三关节)
      ④ jerk-limit(三关节同比缩放)
    """

    # ── 入参合法性 ──
    if not _isfinite_all(target_x, target_y, target_z,
                         q_hip_abd_now_deg, q_hip_pitch_now_deg, q_knee_now_deg):
        return IKResult3(
            q_hip_abd_now_deg, q_hip_pitch_now_deg, q_knee_now_deg,
            IKStatus.INTERNAL_ERROR, IKFlags.NONE, 0.0, "analytic", 0.0,
        )

    flags = IKFlags.NONE

    # ── ① hip_abduction 去耦 ──
    # +Y 朝下、+Z 朝右。abd 正向 = 腿绕 +X 轴 CCW = 腿向 +Z 外摆。
    # 等效:足端在 YZ 平面相对 +Y 轴的极角 = q_abd。
    yz_norm = math.hypot(target_y, target_z)
    if yz_norm < 1e-6:
        # 极退化:足端正好在 X 轴上(理论上不可达,因为 femur+tibia 一定有 Y 分量)
        # 直接打 abduction=0,让 2-DOF 子问题去触发投影
        q_abd_raw_deg = 0.0
        l_yz = 0.0
    else:
        q_abd_raw_deg = math.degrees(math.atan2(target_z, target_y))
        l_yz = yz_norm - offset_abd_to_pitch_mm

    # ── ② 矢状面 2-DOF 解析(在新平面 (x, l_yz) 内)──
    hip_pitch_a, knee_a, _residual_planar, flags_planar = _planar_2dof_ik(
        target_x, l_yz, l1, l2,
    )
    flags |= flags_planar

    # 雅可比最小奇异值 — 用于 hysteresis 切换
    sigma_min = _sigma_min_2dof(knee_a, l1, l2)

    # 滞回切换(简化版:DLS 在 v1 阶段不实现,sigma_min 仅暴露给上层 log)
    use_dls = False
    if last_solver_path == "dls":
        if sigma_min <= SIGMA_EXIT:
            use_dls = True
            if sigma_min >= SIGMA_ENTER:
                flags |= IKFlags.HYSTERESIS_HOLD
    else:
        if sigma_min < SIGMA_ENTER:
            use_dls = True

    if use_dls:
        flags |= IKFlags.DLS_USED
        flags |= IKFlags.SOLVER_FALLBACK   # 标注:DLS 未实现,降级用解析
        path = "dls"
    else:
        path = "analytic"

    hip_abd_s   = q_abd_raw_deg
    hip_pitch_s = hip_pitch_a
    knee_s      = knee_a

    # ── ③ joint clamp(三关节)──
    hip_abd_c,   abd_clamped   = _clip(hip_abd_s,   *hip_abd_clamp_deg)
    hip_pitch_c, pitch_clamped = _clip(hip_pitch_s, *hip_pitch_clamp_deg)
    knee_c,      knee_clamped  = _clip(knee_s,      *knee_clamp_deg)

    if abd_clamped:
        flags |= IKFlags.ABDUCTION_CLAMPED
    if pitch_clamped or knee_clamped:
        flags |= IKFlags.JOINT_CLAMPED
    if (abd_clamped or pitch_clamped or knee_clamped) and path == "analytic":
        path = "analytic_clamped"

    # ── ④ jerk-limit(三关节同比缩放)──
    d_abd   = hip_abd_c   - q_hip_abd_now_deg
    d_pitch = hip_pitch_c - q_hip_pitch_now_deg
    d_knee  = knee_c      - q_knee_now_deg

    d_abd_max   = omega_hip_abd_max_dps   * dt_s
    d_pitch_max = omega_hip_pitch_max_dps * dt_s
    d_knee_max  = omega_knee_max_dps      * dt_s

    over = (
        abs(d_abd)   > d_abd_max   or
        abs(d_pitch) > d_pitch_max or
        abs(d_knee)  > d_knee_max
    )
    if over:
        scale = min(
            1.0,
            d_abd_max   / max(abs(d_abd),   1e-9),
            d_pitch_max / max(abs(d_pitch), 1e-9),
            d_knee_max  / max(abs(d_knee),  1e-9),
        )
        hip_abd_out   = q_hip_abd_now_deg   + scale * d_abd
        hip_pitch_out = q_hip_pitch_now_deg + scale * d_pitch
        knee_out      = q_knee_now_deg      + scale * d_knee
        flags |= IKFlags.JERK_LIMITED
    else:
        hip_abd_out   = hip_abd_c
        hip_pitch_out = hip_pitch_c
        knee_out      = knee_c

    # ── 残差(对原始 3D target,FK 反算)──
    fx_planar, l_yz_actual = _planar_2dof_fk(hip_pitch_out, knee_out, l1, l2)
    fx = fx_planar
    yz_actual = l_yz_actual + offset_abd_to_pitch_mm
    abd_rad = math.radians(hip_abd_out)
    fy = yz_actual * math.cos(abd_rad)
    fz = yz_actual * math.sin(abd_rad)
    residual = math.sqrt(
        (fx - target_x) ** 2 + (fy - target_y) ** 2 + (fz - target_z) ** 2
    )

    # ── 主 status 仲裁(按严重度从高到低)──
    if flags & IKFlags.SOLVER_FALLBACK and use_dls:
        # DLS 未实现降级:不算 DIVERGED,但保持 OK_DLS 让上层识别
        status = IKStatus.OK_DLS
    elif flags & IKFlags.WORKSPACE_PROJECTED:
        status = IKStatus.OUT_OF_REACH
    elif flags & IKFlags.JERK_LIMITED:
        status = IKStatus.OK_JERK_LIMITED
    elif flags & (IKFlags.JOINT_CLAMPED | IKFlags.ABDUCTION_CLAMPED):
        status = IKStatus.OK_CLAMPED
    elif flags & IKFlags.DLS_USED:
        status = IKStatus.OK_DLS
    else:
        status = IKStatus.OK

    return IKResult3(
        hip_abd_deg=hip_abd_out,
        hip_pitch_deg=hip_pitch_out,
        knee_deg=knee_out,
        status=status,
        flags=flags,
        residual_mm=residual,
        solver_path=path,
        sigma_min=sigma_min,
    )


# ─────────────────────────────────────────────────────────────
# 5. 自检
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # 站立中位:foot 在 hip 正下方 130mm(无外摆)
    # 期望:abd≈0, hip_pitch≈62.19, knee≈60.04(干净约定下)
    # 残差应 < 1mm
    cases = [
        ("stand",        (0.0,  130.0, 0.0)),
        ("forward",      (40.0, 100.0, 0.0)),    # 摆腿向前
        ("backward",     (-40.0, 100.0, 0.0)),   # 摆腿向后
        ("abduct_right", (0.0,  120.0, 30.0)),   # 外摆右
        ("out_of_reach", (0.0,  200.0, 0.0)),    # 超外径
        ("dead_zone",    (0.0,  5.0,   0.0)),    # 进死区
    ]
    q_now = (0.0, 90.0, 30.0)
    print("3-DOF IK 自检(dt=1.0 关闭 jerk 影响):")
    for name, (x, y, z) in cases:
        r = solve_ik_3dof(x, y, z, *q_now, dt_s=1.0)
        print(
            f"  {name:14s} target=({x:6.1f},{y:6.1f},{z:6.1f}) → "
            f"abd={r.hip_abd_deg:6.2f} pitch={r.hip_pitch_deg:6.2f} "
            f"knee={r.knee_deg:6.2f} {r.status.name:18s} "
            f"residual={r.residual_mm:5.2f}mm σ={r.sigma_min:.1f}"
        )

    # FK 往返自检:hip/knee 在 clamp 内扫描,FK→IK→FK 残差应 < 0.1mm
    print("\nFK→IK 往返自检(20 个采样,残差应 < 0.1mm):")
    max_resid = 0.0
    for i, hp in enumerate([62, 70, 80, 90, 100, 110]):
        for kn in [10, 30, 50, 70]:
            x_t, y_t = _planar_2dof_fk(hp, kn, LEN_FEMUR_MM, LEN_TIBIA_MM)
            r = solve_ik_3dof(x_t, y_t, 0.0, 0.0, hp, kn,
                              dt_s=1.0)
            err = math.hypot(r.hip_pitch_deg - hp, r.knee_deg - kn)
            max_resid = max(max_resid, r.residual_mm)
            if r.residual_mm > 0.1 or err > 0.5:
                print(f"  ✗ hp={hp} kn={kn}: residual={r.residual_mm:.3f} "
                      f"hp_err={r.hip_pitch_deg-hp:.3f} kn_err={r.knee_deg-kn:.3f}")
    print(f"  max FK 往返残差 = {max_resid:.4f} mm")
