# LF-MECH-7 — v2 单腿 CAD 验收(三层流水线)

**Owner**: mechanical (Dave) — Layer A;testing (狐妖) — Layer B 评分;PM (芳芳) — Layer C gate
**Deadline**: 2026-05-30(打样下单 LF-MECH-5 6/02 之前)
**详细规范**: `shared/leg-mech-verify-pipeline.md`

---

## 目录

- `layer_a/verify_layer_a.py` — build123d-cad 三层验证(BRep / 体积 / STEP 重导入)。Dave 自检。
- `layer_b/contract.yaml` — cad-vision-verify 合同(从 leg-geometry.yaml v2.0 派生)
- `layer_b/screenshots/` — 7-view 模型截图(LF-MECH-7 跑时填充)
- `layer_b/references/` — 参考图(对标 Mini Cheetah / A1 / 设计草图,Dave 在 LF-MECH-7 启动前从 _inbox 转入)
- `layer_b/report.json` / `verdict.md` — cad-vision-verify 跑完 + testing 签字

## 跑法(env)

build123d / ocp_vscode / anthropic SDK 都不在 mechanical 沙箱系统 Python 里,
环境搭建归 sysadmin(已委托):

```bash
python3 -m venv .venv-cad
source .venv-cad/bin/activate
pip install build123d ocp_vscode anthropic opencv-python pillow pyyaml
```

### Layer A

```bash
python3 layer_a/verify_layer_a.py   # PASS=N FAIL=M SKIP=K
# 看 layer_a/assert_log.txt + geometry_report.json + step_roundtrip.csv
```

### Layer B

```bash
SKILL=~/.agents/skills/cad-vision-verify
# 1. 7-view 截图(STEP → PNG,需 ocp_vscode)
python3 $SKILL/scripts/screenshot.py \
  --step ../LF-MECH-asm-preview/leg_v2_assembly.step \
  --output-dir layer_b/screenshots/

# 2. 跑 verify loop(自动降级 ai_vision→opencv→manual→skip)
python3 $SKILL/scripts/verify_loop.py \
  --contract layer_b/contract.yaml \
  --ref-dir layer_b/references/ \
  --output-dir layer_b/
```

### Layer C

PM 看 layer_a/assert_log.txt 末尾 PASS + layer_b/verdict.md(testing 签的 PASS/WARN),
三方飞书 ✅ 即放行 LF-MECH-5 联系打样厂。任一 FAIL 不允许下单。
