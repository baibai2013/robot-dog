# algo-urdf-v1 — 四足整机 URDF 自检

**结论:PASS** — `domains/simulation/output/leg-torque-profile/quadruped_2dof.urdf` 通过 7 类静态/动态合法性检查。

## 检查矩阵

| 类别 | 内容 |
| --- | --- |
| XML | 解析合法、根标签 `<robot>`、name 存在 |
| 拓扑 | 唯一根 `base_link`、所有 link 可达、无环、parent/child 引用闭合 |
| 惯性 | 9 个 link 质量 > 0、惯性矩阵正定、主轴三角不等式成立 |
| 关节 | 8 个 revolute,limit lower<upper、effort/velocity > 0、axis 非零 |
| 对称 | 4 腿 hip 关于 XZ/YZ 平面镜像、knee origin 一致、thigh/shank 四腿同质量 |
| 几何 | thigh visual 长度 与 knee 关节 z 偏移一致 |
| 装载 | pybullet `loadURDF` 成功,8 关节全部可查询 |

## 关键统计

- 总质量 **1.10 kg** (base 0.7 + 4×(thigh 0.07 + shank 0.03))
- 8 个 revolute 关节,行程 hip ±45°、knee -5.7°…+97.4°
- effort 1.5 N·m,velocity 6 rad/s

## 复现

```bash
~/work/robot-dog/domains/simulation/output/leg-torque-profile/.venv/bin/python \
    ~/work/robot-dog/domains/simulation/output/algo-urdf-v1/urdf_selfcheck.py
```

可选:传第二参数指定其他 URDF。脚本会落盘:

- `selfcheck_report.json` — 机器可读结果
- `selfcheck_report.md` — 人读结果

退出码 0 = PASS,1 = 有 error。

## 旁路验证

`leg-torque-profile-v1/quadruped_2dof.urdf`(更早一版,base 1.0 kg、shank 短 2 cm)同样 PASS,
说明检查脚本对参数变更鲁棒,不是只对当前一组数值"巧合通过"。
