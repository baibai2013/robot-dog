# LF-MECH-load-analysis — 左前腿受力分析

## 产物
- `leg_load_analysis.py` — 计算脚本(可参数化重跑)
- `leg_load_analysis.json` — 机器可读结果
- 完整报告:`domains/mechanical/specs/leg-load-analysis.md`

## 重跑
```bash
cd domains/mechanical
python3 output/LF-MECH-load-analysis/leg_load_analysis.py
```

## 参数想改
直接改脚本顶部 `# 1. 工况输入` 块的常量(`ROBOT_MASS_KG` / `DYNAMIC_FACTOR` / 姿态等)。
