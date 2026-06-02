"""
腿部惯量 baseline 计算 — 沿腿长 s∈[0, L1+L2] 分布的摆动惯量 J(s)
以及峰值力矩 vs 静态自重比。

模型假设(基于 mechanical/output/e2e-test-leg/SPEC-mini.md):
  L1=80mm 大腿, L2=90mm 小腿, 单腿目标 200g
  髋舵机 MG996R 55g 固定在机身侧 (s=0, 不参与摆动惯量)
  膝舵机 MG996R 55g 集中在 s=80mm
  大腿结构 PLA 40g 沿 0..80mm 均布
  小腿结构 PLA 35g 沿 80..170mm 均布
  足端橡胶垫 15g 集中在 s=170mm
摆动绕髋轴, 矢状面 (gravity-loaded swing).
"""
import csv
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).parent

# --- 几何与质量 (SI: kg, m) ---
L1 = 0.080  # 大腿长 (髋轴→膝轴)
L2 = 0.090  # 小腿长 (膝轴→足端)
L_TOTAL = L1 + L2  # 0.170 m

M_HIP_SERVO = 0.055   # 不摆动, 仅记录
M_THIGH_PLA = 0.040
M_KNEE_SERVO = 0.055  # 集中于 s=L1
M_SHANK_PLA = 0.035
M_FOOT = 0.015        # 集中于 s=L_TOTAL
M_LEG_TOTAL = M_HIP_SERVO + M_THIGH_PLA + M_KNEE_SERVO + M_SHANK_PLA + M_FOOT  # 0.200 kg
M_SWING = M_LEG_TOTAL - M_HIP_SERVO  # 0.145 kg 参与摆动

GRAV = 9.81

# 离散采样
N = 1701  # 0.1mm 分辨率
s = np.linspace(0.0, L_TOTAL, N)
ds = s[1] - s[0]

# --- 线密度 λ(s) [kg/m] ---
lam = np.zeros_like(s)
mask_thigh = s < L1
mask_shank = (s >= L1) & (s <= L_TOTAL)
lam[mask_thigh] = M_THIGH_PLA / L1
lam[mask_shank] = M_SHANK_PLA / L2

# 集中质量(用 δ 函数等效, 通过质量数组单独处理)
point_masses = [
    ("knee_servo", L1, M_KNEE_SERVO),
    ("foot_pad", L_TOTAL, M_FOOT),
]

# --- dJ(s) / ds 单位长度对髋轴的转动惯量贡献 ---
dJ_distributed = lam * s ** 2  # [kg·m²/m]

# 集中质量贡献离散加到对应 bin
J_point_contrib = np.zeros_like(s)
for name, sp, mp in point_masses:
    idx = int(round(sp / ds))
    idx = min(idx, N - 1)
    # 把点质量贡献等效折算到该 bin (m·s² / ds 让单位与分布项一致)
    J_point_contrib[idx] += mp * sp ** 2 / ds

dJ_total = dJ_distributed + J_point_contrib  # [kg·m²/m]

# 累积惯量
J_cum = np.cumsum(dJ_total) * ds  # [kg·m²]
J_TOTAL = J_cum[-1]

# --- 静态自重力矩(腿水平外伸最坏工况) ---
# 每段质量 × g × 力臂(到髋轴的水平距离)
def static_torque():
    tau = 0.0
    # 大腿分布质量 CG = 40mm
    tau += M_THIGH_PLA * GRAV * (L1 / 2)
    tau += M_KNEE_SERVO * GRAV * L1
    tau += M_SHANK_PLA * GRAV * (L1 + L2 / 2)
    tau += M_FOOT * GRAV * L_TOTAL
    return tau

TAU_STATIC = static_torque()  # N·m

# --- 动态峰值力矩 ---
# MG996R 空载 0.17 s/60° → ω_max ≈ 6.16 rad/s
# 设计点 α = 100 rad/s² (~50ms 内从静止加速到 ω_max 的一半,
#                       对应 trot 步频 2-3 Hz 时大腿摆动需求)
ALPHA_DESIGN = 100.0  # rad/s²
TAU_DYNAMIC = J_TOTAL * ALPHA_DESIGN
TAU_PEAK = TAU_STATIC + TAU_DYNAMIC

PEAK_VS_STATIC = TAU_PEAK / TAU_STATIC

# 舵机额定 (用于 headroom 评估)
TAU_RATED_KGFCM = 9.4
TAU_RATED_NM = TAU_RATED_KGFCM * 0.0980665  # ≈ 0.922 N·m

# --- 减重敏感度 (假设在位置 s 减 100g) ---
DM = 0.100  # kg
# 在距离 s 减 100g 等效收益
delta_J_per_100g = DM * s ** 2                       # kg·m²
delta_tau_dyn_per_100g = delta_J_per_100g * ALPHA_DESIGN  # N·m
delta_tau_static_per_100g = DM * GRAV * s                  # N·m
delta_tau_peak_per_100g = delta_tau_dyn_per_100g + delta_tau_static_per_100g

# 关键采样点
KEY_POINTS = {
    "hip_axis":   0.000,
    "thigh_mid":  0.040,
    "knee_axis":  0.080,
    "shank_mid":  0.125,
    "foot_end":   0.170,
}

# ---------- 写 CSV: J 分布 ----------
csv_dist = OUT / "inertia_distribution.csv"
with csv_dist.open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["s_mm", "lambda_g_per_mm", "dJ_per_dl_kgmm2_per_mm",
                "J_cumulative_kgmm2", "J_cumulative_pct"])
    for i in range(N):
        s_mm = s[i] * 1000.0
        lam_gmm = lam[i] / 1000.0 * 1000.0  # kg/m -> g/mm 同值
        dJ_kgmm2_mm = dJ_total[i] * 1e6 / 1000.0  # kg·m²/m -> kg·mm²/mm
        Jc = J_cum[i] * 1e6  # kg·m² -> kg·mm²
        pct = 100.0 * J_cum[i] / J_TOTAL
        # 仅每 5mm 写一行避免文件膨胀
        if i % 50 == 0 or i == N - 1:
            w.writerow([f"{s_mm:.1f}", f"{lam_gmm:.4f}",
                        f"{dJ_kgmm2_mm:.2f}", f"{Jc:.1f}", f"{pct:.2f}"])

# ---------- 写 CSV: 减重敏感度 ----------
csv_sens = OUT / "weight_reduction_benefit.csv"
with csv_sens.open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["segment", "s_mm",
                "delta_J_kgmm2_per_100g",
                "delta_tau_static_Nm_per_100g",
                "delta_tau_dyn_Nm_per_100g",
                "delta_tau_peak_Nm_per_100g",
                "delta_tau_peak_pct_of_baseline"])
    for name, sp in KEY_POINTS.items():
        idx = int(round(sp / ds))
        idx = min(idx, N - 1)
        dJ = delta_J_per_100g[idx] * 1e6
        d_static = delta_tau_static_per_100g[idx]
        d_dyn = delta_tau_dyn_per_100g[idx]
        d_peak = delta_tau_peak_per_100g[idx]
        pct = 100.0 * d_peak / TAU_PEAK
        w.writerow([name, f"{sp*1000:.0f}",
                    f"{dJ:.2f}", f"{d_static:.4f}",
                    f"{d_dyn:.4f}", f"{d_peak:.4f}",
                    f"{pct:.2f}"])

# ---------- 图 1: 惯量分布 ----------
fig, ax1 = plt.subplots(figsize=(9, 5.5))
ax1.plot(s * 1000, dJ_total * 1e3, color="#2E86AB", lw=1.6,
         label="dJ/ds (per-mm contribution)")
ax1.set_xlabel("Position along leg s [mm] (0 = hip axis, 170 = foot)")
ax1.set_ylabel("dJ/ds  [g·m²/m]", color="#2E86AB")
ax1.tick_params(axis="y", labelcolor="#2E86AB")
ax1.axvline(L1 * 1000, color="grey", ls="--", lw=0.8, alpha=0.6)
ax1.text(L1 * 1000 + 1, ax1.get_ylim()[1] * 0.05,
         "knee axis", color="grey", fontsize=9)

ax2 = ax1.twinx()
ax2.plot(s * 1000, J_cum / J_TOTAL * 100, color="#E63946", lw=1.6,
         label="cumulative J %")
ax2.set_ylabel("Cumulative J [% of total]", color="#E63946")
ax2.tick_params(axis="y", labelcolor="#E63946")
ax2.set_ylim(0, 105)

# 关键标注
for name, sp in KEY_POINTS.items():
    if name == "hip_axis":
        continue
    idx = int(round(sp / ds))
    pct = 100 * J_cum[idx] / J_TOTAL
    ax2.annotate(f"{name}\nJ_cum={pct:.0f}%", xy=(sp * 1000, pct),
                 xytext=(sp * 1000 - 25, pct - 18),
                 fontsize=8, color="#444",
                 arrowprops=dict(arrowstyle="->", lw=0.5, color="#888"))

plt.title(f"Leg swing inertia distribution about hip axis\n"
          f"Total J = {J_TOTAL*1e6:.0f} g·mm² = {J_TOTAL*1e3:.3f} g·m²,  "
          f"swinging mass = {M_SWING*1000:.0f} g")
fig.tight_layout()
fig.savefig(OUT / "inertia_curve.png", dpi=140)
plt.close(fig)

# ---------- 图 2: 力矩分解 + 减重收益 ----------
fig, (axL, axR) = plt.subplots(1, 2, figsize=(12, 5))

# 左: 力矩柱状
labels = ["Static\nself-weight", "Dynamic peak\n(α=100 rad/s²)",
          "Combined peak", "MG996R rated\n@6V"]
values_Nm = [TAU_STATIC, TAU_DYNAMIC, TAU_PEAK, TAU_RATED_NM]
colors = ["#457B9D", "#F4A261", "#E63946", "#2A9D8F"]
bars = axL.bar(labels, values_Nm, color=colors)
for b, v in zip(bars, values_Nm):
    axL.text(b.get_x() + b.get_width() / 2, v + 0.015,
             f"{v:.3f} N·m\n({v/0.0980665:.2f} kgf·cm)",
             ha="center", fontsize=8.5)
axL.set_ylabel("Hip torque [N·m]")
axL.set_title(f"Hip torque budget\npeak / static = {PEAK_VS_STATIC:.2f}×,  "
              f"headroom vs rated = {(TAU_RATED_NM/TAU_PEAK):.2f}×")
axL.set_ylim(0, max(values_Nm) * 1.25)
axL.grid(axis="y", alpha=0.3)

# 右: 减重 100g 等效收益
axR.plot(s * 1000, delta_tau_peak_per_100g * 1000, lw=2, color="#9B5DE5",
         label="Δτ_peak per 100g  (mN·m)")
axR.plot(s * 1000, delta_tau_dyn_per_100g * 1000, lw=1.4, ls="--",
         color="#F4A261", label="Δτ_dyn per 100g")
axR.plot(s * 1000, delta_tau_static_per_100g * 1000, lw=1.4, ls=":",
         color="#457B9D", label="Δτ_static per 100g")
axR.set_xlabel("Position of mass removal s [mm]")
axR.set_ylabel("Torque reduction per 100g [mN·m]")
axR.set_title("Equivalent benefit of 100 g reduction vs position")
axR.legend(fontsize=9)
axR.grid(alpha=0.3)
axR.axvline(L1 * 1000, color="grey", ls="--", lw=0.7, alpha=0.6)

# 关键点标注
for name, sp in KEY_POINTS.items():
    if name == "hip_axis":
        continue
    idx = int(round(sp / ds))
    val = delta_tau_peak_per_100g[idx] * 1000
    axR.scatter([sp * 1000], [val], color="#9B5DE5", zorder=5)
    axR.annotate(f"{name}\n{val:.1f}", xy=(sp * 1000, val),
                 xytext=(sp * 1000 - 30, val + 4),
                 fontsize=8, color="#333")

fig.tight_layout()
fig.savefig(OUT / "torque_breakdown.png", dpi=140)
plt.close(fig)

# ---------- 控制台简报 ----------
print("=" * 60)
print("Leg inertia baseline — summary")
print("=" * 60)
print(f"L1 (thigh) = {L1*1000:.0f} mm,  L2 (shank) = {L2*1000:.0f} mm")
print(f"Total leg mass     = {M_LEG_TOTAL*1000:.0f} g")
print(f"Swinging mass      = {M_SWING*1000:.0f} g (excludes hip servo)")
print(f"Total J about hip  = {J_TOTAL*1e6:.1f} g·mm² = {J_TOTAL:.6f} kg·m²")
print()
print(f"Static self-weight torque (leg horizontal) = "
      f"{TAU_STATIC*1000:.1f} mN·m  ({TAU_STATIC/0.0980665:.2f} kgf·cm)")
print(f"Dynamic peak torque (α={ALPHA_DESIGN:.0f} rad/s²)   = "
      f"{TAU_DYNAMIC*1000:.1f} mN·m  ({TAU_DYNAMIC/0.0980665:.2f} kgf·cm)")
print(f"Combined peak torque                       = "
      f"{TAU_PEAK*1000:.1f} mN·m  ({TAU_PEAK/0.0980665:.2f} kgf·cm)")
print(f"Peak / static ratio                        = {PEAK_VS_STATIC:.2f}×")
print(f"Headroom vs MG996R rated 9.4 kgf·cm        = "
      f"{TAU_RATED_NM/TAU_PEAK:.2f}×")
print()
print("Cumulative J at key points:")
for name, sp in KEY_POINTS.items():
    idx = int(round(sp / ds))
    pct = 100 * J_cum[idx] / J_TOTAL
    print(f"  {name:12s} s={sp*1000:5.1f} mm  "
          f"J_cum = {J_cum[idx]*1e6:7.1f} g·mm²  ({pct:5.1f}% of total)")
print()
print("Δτ_peak per 100g removed at:")
for name, sp in KEY_POINTS.items():
    idx = int(round(sp / ds))
    print(f"  {name:12s} s={sp*1000:5.1f} mm  "
          f"Δτ = {delta_tau_peak_per_100g[idx]*1000:6.2f} mN·m  "
          f"({100*delta_tau_peak_per_100g[idx]/TAU_PEAK:5.1f}% of baseline peak)")

# 把核心数值导出供 README 引用
import json
summary = {
    "L1_mm": L1 * 1000, "L2_mm": L2 * 1000,
    "leg_mass_g": M_LEG_TOTAL * 1000,
    "swing_mass_g": M_SWING * 1000,
    "J_total_g_mm2": J_TOTAL * 1e6,
    "tau_static_Nm": TAU_STATIC,
    "tau_dynamic_Nm": TAU_DYNAMIC,
    "tau_peak_Nm": TAU_PEAK,
    "peak_over_static": PEAK_VS_STATIC,
    "headroom_vs_rated": TAU_RATED_NM / TAU_PEAK,
    "alpha_design_rad_s2": ALPHA_DESIGN,
    "dtau_peak_per_100g_Nm": {
        name: float(delta_tau_peak_per_100g[int(round(sp / ds))])
        for name, sp in KEY_POINTS.items()
    },
    "J_cum_pct": {
        name: float(100 * J_cum[int(round(sp / ds))] / J_TOTAL)
        for name, sp in KEY_POINTS.items()
    },
}
(OUT / "summary.json").write_text(json.dumps(summary, indent=2))
print("\nWrote: inertia_curve.png, torque_breakdown.png,")
print("       inertia_distribution.csv, weight_reduction_benefit.csv,")
print("       summary.json")
