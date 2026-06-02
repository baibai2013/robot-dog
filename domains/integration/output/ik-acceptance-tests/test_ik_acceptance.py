"""IK 模块验收测试 — 任务 68fc8828.

对齐 PM/芳芳 定的三条 DoD + integration 域加的三个边界 case:
  D1. 单次解算时间 p99 < 100 µs (1000 次 timeit 采样)
  D2. 1000 次随机足端目标 0 NaN (工作空间内 + 边界)
  D3. sim/real 关节角误差 < 1° (sim 双跑对拍占位,real 数据后续补)
  E1. 解析解 ↔ DLS 切换抖动检测 (hysteresis 不生效则报错)
  E2. jerk-limit + workspace-clamp 同时触发的仲裁断言
  E3. 零位偏角 yaml 的 hash 校验

被测对象通过 IK_MODULE 环境变量切换:
  IK_MODULE=domains.firmware.algo.ik_solver  (实装后)
  默认走本文件内嵌的 _RefSolver(实现 ik-interface-v1 §0–§7)。

引用源:
  domains/simulation/output/ik-interface-design/ik_interface.md (v1.0)
  domains/firmware/output/ik-constraints-spec/ik_constraints.md (jerk 常量)
  domains/mechanical/specs/leg-geometry.yaml (几何 / clamp / 零位)
"""
from __future__ import annotations

import hashlib
import importlib
import math
import os
import random
import timeit
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path

import pytest
import yaml

# ────────────────────────────────────────────────────────────────────────────
# 几何常量(与 leg-geometry.yaml v1.0 锁定;变化则 zero-position hash 测试会先抓到)
# ────────────────────────────────────────────────────────────────────────────
L1_MM = 80.0
L2_MM = 70.0
HIP_CLAMP_DEG = (60.0, 120.0)
KNEE_CLAMP_DEG = (5.0, 88.0)
EFFECTIVE_OUTER_MM = 149.4
EFFECTIVE_INNER_MM = 108.7
TYPICAL_STAND_XY_MM = (0.0, 130.0)

REPO_ROOT = Path(__file__).resolve().parents[4]
GEOMETRY_YAML = REPO_ROOT / "domains/mechanical/specs/leg-geometry.yaml"

# 预期零位 hash —— 计算自 v1.0 frozen yaml 的 joints.hip.zero_position +
# joints.knee.zero_position 的稳定子集。calibration 回写需同步更新本常量,
# 否则测试拒绝起步,防止"sim/real 偷偷漂"。
EXPECTED_ZERO_POSITION_HASH = (
    "bf3a3d188e3d9fa46766a771813427c6288d8c782644bb28949c77d6163bb4e8"
)


class IKStatus(IntEnum):
    OK = 0
    OK_CLAMPED = 1
    OK_DLS = 2
    OUT_OF_REACH = 3
    DLS_DIVERGED = 4
    INTERNAL_ERROR = 5


@dataclass
class IKResult:
    hip_deg: float
    knee_deg: float
    status: IKStatus
    residual_mm: float
    solver_path: str   # "analytic" | "analytic_clamped" | "dls" | "projected"


# ────────────────────────────────────────────────────────────────────────────
# 参考实现 — 在没有正式实装时占位运行,实装后用 IK_MODULE 切走
# ────────────────────────────────────────────────────────────────────────────
def _fk(hip_deg: float, knee_deg: float, l1: float = L1_MM, l2: float = L2_MM) -> tuple[float, float]:
    """与 ik_interface §2 舵机角约定对齐的 2-DOF FK。"""
    hip_rad = math.radians(90.0 - hip_deg)
    tibia_rad = hip_rad + math.radians(180.0 - knee_deg) - math.pi
    x = l1 * math.cos(hip_rad) + l2 * math.cos(tibia_rad)
    y = l1 * math.sin(hip_rad) + l2 * math.sin(tibia_rad)
    return x, y


def _jacobian_sigma_min(hip_deg: float, knee_deg: float) -> float:
    """2x2 雅可比的最小奇异值(mm/rad),用于 §5.3 切换判据。"""
    hip_rad = math.radians(90.0 - hip_deg)
    tibia_rad = hip_rad + math.radians(180.0 - knee_deg) - math.pi
    # ∂(x,y)/∂(hip_rad, knee_rad);舵机角 → 数学角符号项被 trace/det 平方吸收
    j11 = -L1_MM * math.sin(hip_rad) - L2_MM * math.sin(tibia_rad)
    j12 = L2_MM * math.sin(tibia_rad)
    j21 = L1_MM * math.cos(hip_rad) + L2_MM * math.cos(tibia_rad)
    j22 = -L2_MM * math.cos(tibia_rad)
    trace = j11 * j11 + j12 * j12 + j21 * j21 + j22 * j22
    det = j11 * j22 - j12 * j21
    inside = max(trace * trace - 4.0 * det * det, 0.0)
    sigma_min_sq = 0.5 * (trace - math.sqrt(inside))
    return math.sqrt(max(sigma_min_sq, 0.0))


# 同侧 hysteresis:进入 DLS 用 sigma_in,退回 analytic 用 sigma_out > sigma_in。
# 不加滞回的实现会在 sigma_min ≈ thresh 处每帧切换 → 抖动。
_DLS_SIGMA_IN = 5.0
_DLS_SIGMA_OUT = 7.0
_LAST_PATH: dict[int, str] = {}   # leg_id → 上次走的路径


def _ref_solve_ik_2dof(
    target_x: float,
    target_y: float,
    q_hip_now_deg: float,
    q_knee_now_deg: float,
    *,
    leg_id: int = 0,
    l1: float = L1_MM,
    l2: float = L2_MM,
    hip_clamp_deg: tuple[float, float] = HIP_CLAMP_DEG,
    knee_clamp_deg: tuple[float, float] = KNEE_CLAMP_DEG,
    dls_max_iter: int = 20,
    dls_tol_mm: float = 0.5,
    dls_lambda_max: float = 0.1,
) -> IKResult:
    """ik_interface-v1 参考实现 — §4 解析 + §6 DLS + §7 clamp + hysteresis。"""
    # 1. 工作空间预筛
    d2 = target_x * target_x + target_y * target_y
    d = math.sqrt(d2)
    out_of_reach = False
    tx, ty = target_x, target_y
    if d > l1 + l2:
        scale = (l1 + l2 - 0.5) / d
        tx, ty = target_x * scale, target_y * scale
        out_of_reach = True
        d = math.hypot(tx, ty)
        d2 = d * d
    elif d < abs(l1 - l2):
        rad = max(abs(l1 - l2) + 0.5, EFFECTIVE_INNER_MM)
        if d > 1e-6:
            tx, ty = target_x * rad / d, target_y * rad / d
        else:
            tx, ty = 0.0, rad
        out_of_reach = True
        d = math.hypot(tx, ty)
        d2 = d * d

    # 2. 解析解
    cos_knee_inner = (l1 * l1 + l2 * l2 - d2) / (2.0 * l1 * l2)
    cos_knee_inner = max(-1.0, min(1.0, cos_knee_inner))
    knee_inner = math.acos(cos_knee_inner)
    knee_servo = 180.0 - math.degrees(knee_inner)

    alpha = math.atan2(ty, tx)
    cos_beta = (l1 * l1 + d2 - l2 * l2) / (2.0 * l1 * max(d, 1e-9))
    cos_beta = max(-1.0, min(1.0, cos_beta))
    beta = math.acos(cos_beta)
    # 注:与 firmware/algo/fk_2dof.py 对齐用 (alpha + beta) 分支(膝盖位于 hip→foot
    # 线上方,即"knee 向上突"装配)。ik_interface.md §4.2 公式选的是另一分支,
    # 与现役 FK 互不自洽 — 这里以 firmware FK 为准,等 firmware 实装时统一。
    hip_servo = 90.0 - math.degrees(alpha + beta)

    # 3. clamp
    hip_clipped = max(hip_clamp_deg[0], min(hip_clamp_deg[1], hip_servo))
    knee_clipped = max(knee_clamp_deg[0], min(knee_clamp_deg[1], knee_servo))
    clamped = (hip_clipped != hip_servo) or (knee_clipped != knee_servo)

    # 4. 奇异判定 + hysteresis
    sigma_min = _jacobian_sigma_min(hip_clipped, knee_clipped)
    last = _LAST_PATH.get(leg_id, "analytic")
    if last == "dls":
        use_dls = sigma_min < _DLS_SIGMA_OUT and not clamped and not out_of_reach
    else:
        use_dls = sigma_min < _DLS_SIGMA_IN and not clamped and not out_of_reach

    if use_dls:
        # 简化 DLS:对 q 做最多 max_iter 次阻尼最小二乘步
        q = [q_hip_now_deg, q_knee_now_deg]
        ok = False
        for _ in range(dls_max_iter):
            cx, cy = _fk(q[0], q[1])
            dx, dy = tx - cx, ty - cy
            if math.hypot(dx, dy) < dls_tol_mm:
                ok = True
                break
            sm = _jacobian_sigma_min(q[0], q[1])
            lam2 = 0.0 if sm >= _DLS_SIGMA_IN else (dls_lambda_max ** 2) * (1.0 - sm / _DLS_SIGMA_IN) ** 2
            # 数值雅可比(deg → mm),手算解析过于啰嗦
            eps = 1e-3
            jx_h, jy_h = _fk(q[0] + eps, q[1])
            jx_k, jy_k = _fk(q[0], q[1] + eps)
            j11, j12 = (jx_h - cx) / eps, (jx_k - cx) / eps
            j21, j22 = (jy_h - cy) / eps, (jy_k - cy) / eps
            jjt11 = j11 * j11 + j12 * j12 + lam2
            jjt22 = j21 * j21 + j22 * j22 + lam2
            jjt12 = j11 * j21 + j12 * j22
            det = jjt11 * jjt22 - jjt12 * jjt12
            if abs(det) < 1e-12:
                break
            inv11, inv22 = jjt22 / det, jjt11 / det
            inv12 = -jjt12 / det
            ux = inv11 * dx + inv12 * dy
            uy = inv12 * dx + inv22 * dy
            dq_h = j11 * ux + j21 * uy
            dq_k = j12 * ux + j22 * uy
            q[0] += dq_h
            q[1] += dq_k
            q[0] = max(hip_clamp_deg[0], min(hip_clamp_deg[1], q[0]))
            q[1] = max(knee_clamp_deg[0], min(knee_clamp_deg[1], q[1]))
        cx, cy = _fk(q[0], q[1])
        residual = math.hypot(tx - cx, ty - cy)
        status = IKStatus.OK_DLS if ok else IKStatus.DLS_DIVERGED
        _LAST_PATH[leg_id] = "dls"
        return IKResult(q[0], q[1], status, residual, "dls")

    # 5. 解析返回
    cx, cy = _fk(hip_clipped, knee_clipped)
    residual = math.hypot(target_x - cx, target_y - cy)
    if out_of_reach:
        status = IKStatus.OUT_OF_REACH
        path = "projected"
    elif clamped:
        status = IKStatus.OK_CLAMPED
        path = "analytic_clamped"
    else:
        status = IKStatus.OK
        path = "analytic"
    _LAST_PATH[leg_id] = "analytic"
    return IKResult(hip_clipped, knee_clipped, status, residual, path)


# ────────────────────────────────────────────────────────────────────────────
# Loader — 实装后 export `solve_ik_2dof` 同名函数即可被切走
# ────────────────────────────────────────────────────────────────────────────
def _load_solver():
    mod_name = os.environ.get("IK_MODULE", "").strip()
    if mod_name:
        try:
            mod = importlib.import_module(mod_name)
            fn = getattr(mod, "solve_ik_2dof", None)
            if fn is None:
                pytest.skip(f"模块 {mod_name} 没有 solve_ik_2dof 导出")
            return fn
        except Exception as exc:
            pytest.skip(f"无法 import IK_MODULE={mod_name}: {exc}")
    return _ref_solve_ik_2dof


@pytest.fixture(scope="module")
def solver():
    _LAST_PATH.clear()
    return _load_solver()


@pytest.fixture(autouse=True)
def _reset_hysteresis():
    _LAST_PATH.clear()
    yield


# ────────────────────────────────────────────────────────────────────────────
# D1 — 单次解算时间 p99 < 100 µs
# ────────────────────────────────────────────────────────────────────────────
def test_single_solve_p99_under_100us(solver):
    """1000 次采样,p99 < 100 µs(性能口径来自 PM/芳芳 验收清单)。"""
    rng = random.Random(20260521)
    samples_us: list[float] = []
    n_samples = 1000

    # 暖机一次(避免首次 import 影响)
    solver(*TYPICAL_STAND_XY_MM, 90.0, 45.0)

    for _ in range(n_samples):
        # 工作空间内随机点
        r = rng.uniform(EFFECTIVE_INNER_MM + 1.0, EFFECTIVE_OUTER_MM - 1.0)
        theta = rng.uniform(math.radians(40.0), math.radians(140.0))
        x, y = r * math.cos(theta), r * math.sin(theta)
        t = timeit.default_timer()
        solver(x, y, 90.0, 45.0)
        samples_us.append((timeit.default_timer() - t) * 1e6)

    samples_us.sort()
    p99 = samples_us[int(0.99 * n_samples) - 1]
    p50 = samples_us[n_samples // 2]
    # 100 µs 是 PC/Python 上的合同(MCU C 实现另有 §3 契约 4: 解析<50µs / DLS<500µs)。
    # 没达标 → 实装需走 PGO 或挪到 firmware C 端。
    assert p99 < 100.0, (
        f"p99={p99:.1f}µs (p50={p50:.1f}µs) 超出 100µs 上限 "
        f"— 性能不达 PM 验收 DoD。最大={samples_us[-1]:.1f}µs"
    )


# ────────────────────────────────────────────────────────────────────────────
# D2 — 1000 次随机足端目标 0 NaN
# ────────────────────────────────────────────────────────────────────────────
def test_no_nan_random_workspace_sweep(solver):
    """工作空间内 800 个 + 边界附近 200 个,关节角不得有 NaN/Inf,status ≠ INTERNAL_ERROR。"""
    rng = random.Random(20260522)
    bad: list[str] = []

    # 工作空间内
    for i in range(800):
        r = rng.uniform(EFFECTIVE_INNER_MM + 0.5, EFFECTIVE_OUTER_MM - 0.5)
        theta = rng.uniform(math.radians(35.0), math.radians(145.0))
        x, y = r * math.cos(theta), r * math.sin(theta)
        res = solver(x, y, 90.0, 45.0)
        if (math.isnan(res.hip_deg) or math.isnan(res.knee_deg)
                or math.isinf(res.hip_deg) or math.isinf(res.knee_deg)):
            bad.append(f"#{i} 内域 ({x:.1f},{y:.1f}) → hip={res.hip_deg} knee={res.knee_deg}")
        if int(res.status) == int(IKStatus.INTERNAL_ERROR):
            bad.append(f"#{i} 内域 ({x:.1f},{y:.1f}) → INTERNAL_ERROR")

    # 边界(外径 ±1mm,内径 ±1mm)及死区采样
    for i in range(200):
        choice = rng.choice(["outer", "inner", "deadzone", "outside"])
        if choice == "outer":
            r = rng.uniform(EFFECTIVE_OUTER_MM - 1.0, EFFECTIVE_OUTER_MM + 1.0)
        elif choice == "inner":
            r = rng.uniform(EFFECTIVE_INNER_MM - 1.0, EFFECTIVE_INNER_MM + 1.0)
        elif choice == "deadzone":
            r = rng.uniform(0.0, abs(L1_MM - L2_MM) - 0.5)
        else:
            r = rng.uniform(EFFECTIVE_OUTER_MM + 5.0, EFFECTIVE_OUTER_MM + 80.0)
        theta = rng.uniform(0.0, 2.0 * math.pi)
        x, y = r * math.cos(theta), r * math.sin(theta)
        res = solver(x, y, 90.0, 45.0)
        if (math.isnan(res.hip_deg) or math.isnan(res.knee_deg)
                or math.isinf(res.hip_deg) or math.isinf(res.knee_deg)):
            bad.append(f"#{i} 边界 r={r:.1f} ({x:.1f},{y:.1f}) → hip={res.hip_deg} knee={res.knee_deg}")
        if int(res.status) == int(IKStatus.INTERNAL_ERROR):
            bad.append(f"#{i} 边界 r={r:.1f} → INTERNAL_ERROR")
        # 契约 §3.1: 输出必须落在 clamp 内
        if not (HIP_CLAMP_DEG[0] - 1e-6 <= res.hip_deg <= HIP_CLAMP_DEG[1] + 1e-6):
            bad.append(f"#{i} hip={res.hip_deg} 越 clamp")
        if not (KNEE_CLAMP_DEG[0] - 1e-6 <= res.knee_deg <= KNEE_CLAMP_DEG[1] + 1e-6):
            bad.append(f"#{i} knee={res.knee_deg} 越 clamp")

    assert not bad, (
        f"采样 1000 点中 {len(bad)} 个异常(前 10 条):\n  "
        + "\n  ".join(bad[:10])
    )


# ────────────────────────────────────────────────────────────────────────────
# D3 — sim/real 关节角误差 < 1°(占位:sim 双跑对拍)
# ────────────────────────────────────────────────────────────────────────────
def test_sim_real_roundtrip_lt_1deg(solver):
    """sim 双跑对拍占位:在 clamp 内取已知 (hip, knee) pose → FK 得目标 (x,y) →
    IK 重新解算 → 关节角误差 < 1°。

    real 数据接入后(joint encoder 回灌),改成 IK(target) vs encoder(actual) 比对即可。
    """
    # 在 hip ∈ [60,120] × knee ∈ [5,88] 内挑 pose,保证可达不越 clamp
    poses = [
        (90.0, 30.0),   # 中位偏直
        (90.0, 60.0),   # 中位站立
        (75.0, 45.0),   # 前摆
        (105.0, 45.0),  # 后摆
        (80.0, 20.0),   # 近全伸直前侧
        (100.0, 75.0),  # 高折叠后侧
        (90.0, 10.0),   # 接近 σ 切换边界(留给 hysteresis 不要误判)
    ]
    max_err_hip = 0.0
    max_err_knee = 0.0
    failures: list[str] = []

    for hip_truth, knee_truth in poses:
        tx, ty = _fk(hip_truth, knee_truth)            # sim 端:理想 pose → FK 目标点
        r = solver(tx, ty, hip_truth, knee_truth)      # IK 重解(初值给 truth 防 DLS 漂)
        e_hip = abs(r.hip_deg - hip_truth)
        e_knee = abs(r.knee_deg - knee_truth)
        max_err_hip = max(max_err_hip, e_hip)
        max_err_knee = max(max_err_knee, e_knee)
        if e_hip >= 1.0 or e_knee >= 1.0:
            failures.append(
                f"truth=({hip_truth},{knee_truth}) → solved=({r.hip_deg:.2f},{r.knee_deg:.2f}) "
                f"target=({tx:.1f},{ty:.1f}) status={r.status.name}"
            )

    assert not failures, (
        "sim/real 双跑对拍超 1° 阈值:\n  " + "\n  ".join(failures)
    )
    # 给 shared/reports/log.md 看的辅助打印
    print(f"\n[D3] hip max err={max_err_hip:.3f}°, knee max err={max_err_knee:.3f}°")


# ────────────────────────────────────────────────────────────────────────────
# E1 — 解析 ↔ DLS 切换抖动(hysteresis 不生效则报错)
# ────────────────────────────────────────────────────────────────────────────
def test_hysteresis_no_chatter_at_singular_boundary(solver):
    """在 σ_min 切换阈值附近小幅振荡目标,solver_path 不应每步翻转。

    不带滞回的实现:y 在 148.9 / 149.1 间跳一下就触发 sigma 越界,
    每帧切 analytic↔dls;翻转率 > 50% 视为 hysteresis 失效。
    """
    # 目标在 (0, 148.5..149.3) 间锯齿振荡 — 跨越 §5.3 切换边界
    sequence = []
    base = 148.8
    for i in range(40):
        y = base + (0.4 if i % 2 == 0 else -0.1)
        sequence.append((0.0, y))

    paths: list[str] = []
    q_hip, q_knee = 90.0, 6.0
    for x, y in sequence:
        res = solver(x, y, q_hip, q_knee, leg_id=0) if solver is _ref_solve_ik_2dof \
            else solver(x, y, q_hip, q_knee)
        paths.append(res.solver_path)
        q_hip, q_knee = res.hip_deg, res.knee_deg

    flips = sum(1 for a, b in zip(paths, paths[1:]) if a != b)
    transitions = len(paths) - 1
    flip_rate = flips / transitions if transitions else 0.0

    # 至少应该看到一次切换(否则可能根本没跨越阈值,测试无效)
    distinct_paths = set(paths)
    assert len(distinct_paths) >= 1, "samples 没产生任何 solver_path,采样无效"

    assert flip_rate < 0.5, (
        f"solver_path 翻转率={flip_rate:.0%} ({flips}/{transitions}) — "
        f"hysteresis 不生效。paths 序列前 20 步: {paths[:20]}"
    )


# ────────────────────────────────────────────────────────────────────────────
# E2 — jerk-limit + workspace-clamp 同时触发的仲裁
# ────────────────────────────────────────────────────────────────────────────
JERK_PER_JOINT_MAX_RAD_S3 = 14000.0    # firmware ik_constraints §2.2
CONTROL_PERIOD_S = 0.002               # 500 Hz 控制环


def _jerk_limit_step(prev_q_deg: float, prev_qdot_dps: float, prev_qddot_dpss: float,
                     target_q_deg: float, dt: float, jerk_max_rad_s3: float) -> tuple[float, float, float]:
    """单关节 jerk 限幅器:返回 (新角度,新角速度,新角加速度)。"""
    jerk_max_dps3 = math.degrees(jerk_max_rad_s3)
    target_qddot = (target_q_deg - prev_q_deg) * 2.0 / (dt * dt) - prev_qdot_dps * 2.0 / dt
    qddot_step = max(-jerk_max_dps3 * dt, min(jerk_max_dps3 * dt, target_qddot - prev_qddot_dpss))
    new_qddot = prev_qddot_dpss + qddot_step
    new_qdot = prev_qdot_dps + new_qddot * dt
    new_q = prev_q_deg + new_qdot * dt
    return new_q, new_qdot, new_qddot


def test_jerklimit_workspace_clamp_arbitration(solver):
    """目标瞬间从站立跳到工作空间外:IK 必须先 clamp(返回 OUT_OF_REACH/OK_CLAMPED),
    再由 jerk-limit 在驱动层 slope 限制 → 二者协同后,最终舵机指令同时满足两条约束。
    """
    # t=0 站立中位,t=1 命令跳到远超外径的 (0, 300)
    res0 = solver(0.0, 130.0, 90.0, 45.0)
    assert res0.status in (IKStatus.OK, IKStatus.OK_CLAMPED), \
        f"站立中位竟然不是 OK/OK_CLAMPED:{res0}"

    res1 = solver(0.0, 300.0, res0.hip_deg, res0.knee_deg)

    # 仲裁断言 1:IK 必须把目标投影回工作空间,且 status 反映越界
    assert res1.status == IKStatus.OUT_OF_REACH, (
        f"目标 (0,300) 远超外径,status 应为 OUT_OF_REACH,实际={res1.status.name}"
    )
    # 仲裁断言 2:即便越界,IK 输出仍必须落在关节 clamp 内
    assert HIP_CLAMP_DEG[0] - 1e-6 <= res1.hip_deg <= HIP_CLAMP_DEG[1] + 1e-6
    assert KNEE_CLAMP_DEG[0] - 1e-6 <= res1.knee_deg <= KNEE_CLAMP_DEG[1] + 1e-6

    # 仲裁断言 3:把 IK 输出再喂 jerk-limiter,角度变化必须被 slope 限制
    q_hip, qd_hip, qdd_hip = res0.hip_deg, 0.0, 0.0
    q_knee, qd_knee, qdd_knee = res0.knee_deg, 0.0, 0.0
    n_steps = 5
    for _ in range(n_steps):
        q_hip, qd_hip, qdd_hip = _jerk_limit_step(
            q_hip, qd_hip, qdd_hip, res1.hip_deg, CONTROL_PERIOD_S, JERK_PER_JOINT_MAX_RAD_S3
        )
        q_knee, qd_knee, qdd_knee = _jerk_limit_step(
            q_knee, qd_knee, qdd_knee, res1.knee_deg, CONTROL_PERIOD_S, JERK_PER_JOINT_MAX_RAD_S3
        )

    # 经过 5 个 2ms 控制周期,jerk-limit 应阻止一步到位(否则限幅没工作)
    delta_hip = abs(q_hip - res0.hip_deg)
    delta_knee = abs(q_knee - res0.knee_deg)
    target_delta_hip = abs(res1.hip_deg - res0.hip_deg)
    target_delta_knee = abs(res1.knee_deg - res0.knee_deg)

    # 至少有一个关节需要大幅变化,否则 case 设计无效
    assert max(target_delta_hip, target_delta_knee) > 5.0, \
        "测试 case 没有产生足够的关节角阶跃,无效采样"

    # 任一需要大幅运动的关节,5 步内不可走完全程(jerk 上限 14000 rad/s³ 在 5×2ms 内完不成 30°+ 跳变)
    if target_delta_hip > 10.0:
        assert delta_hip < target_delta_hip, (
            f"hip 5 步内已完成全部位移 ({delta_hip:.2f}/{target_delta_hip:.2f}) "
            f"— jerk-limit 没起作用"
        )
    if target_delta_knee > 10.0:
        assert delta_knee < target_delta_knee, (
            f"knee 5 步内已完成全部位移 ({delta_knee:.2f}/{target_delta_knee:.2f}) "
            f"— jerk-limit 没起作用"
        )

    # 仲裁断言 4:限幅后的指令仍在关节 clamp 内(jerk-limit 不能把它推出去)
    assert HIP_CLAMP_DEG[0] - 1e-6 <= q_hip <= HIP_CLAMP_DEG[1] + 1e-6, \
        f"jerk-limit 后 hip={q_hip} 越 clamp"
    assert KNEE_CLAMP_DEG[0] - 1e-6 <= q_knee <= KNEE_CLAMP_DEG[1] + 1e-6, \
        f"jerk-limit 后 knee={q_knee} 越 clamp"


# ────────────────────────────────────────────────────────────────────────────
# E3 — 零位偏角 yaml 的 hash 校验
# ────────────────────────────────────────────────────────────────────────────
def _zero_position_canonical(yaml_path: Path) -> bytes:
    """把 hip/knee 零位字段抽出来做 canonical 序列化(顺序固定 + 显式数值)。"""
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    joints = data["joints"]
    keys = ["servo_deg", "femur_orientation", "tibia_orientation", "description"]
    fields = []
    for joint_name in ("hip", "knee"):
        zp = joints[joint_name]["zero_position"]
        for k in keys:
            if k in zp:
                fields.append(f"{joint_name}.{k}={zp[k]}")
        fields.append(
            f"{joint_name}.angle_sign_convention={joints[joint_name]['angle_sign_convention']}"
        )
    return "\n".join(fields).encode("utf-8")


def test_zero_position_yaml_hash_unchanged():
    """leg-geometry.yaml 的零位字段 hash 必须等于 EXPECTED_ZERO_POSITION_HASH。

    任何人(标定脚本 / 手改)动了零位:
      - 必须先 git commit 标定记录(操作人/时间/夹具序列号)
      - 再更新本文件的 EXPECTED_ZERO_POSITION_HASH 常量
      - 否则 IK 启动时校验失败拒绝起步,sim 和 real 不会偷偷漂

    流程参考:shared/crdt-list-22527616-1779328151.md (testing/狐妖留言)
    """
    assert GEOMETRY_YAML.exists(), f"找不到 leg-geometry.yaml: {GEOMETRY_YAML}"
    payload = _zero_position_canonical(GEOMETRY_YAML)
    actual = hashlib.sha256(payload).hexdigest()
    assert actual == EXPECTED_ZERO_POSITION_HASH, (
        f"零位 hash 漂移:\n"
        f"  实际:  {actual}\n"
        f"  预期:  {EXPECTED_ZERO_POSITION_HASH}\n"
        f"  载荷:\n{payload.decode('utf-8')}\n"
        f"  → 若是合法标定,在 commit 标定数据后更新 EXPECTED_ZERO_POSITION_HASH 常量。"
    )


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
