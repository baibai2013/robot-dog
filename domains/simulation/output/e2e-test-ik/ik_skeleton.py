"""IK 占位骨架 — 单腿 2-DOF 逆运动学。

仅暴露函数签名，不含实际算法。后续任务负责填充实现。
"""


def solve(x: float, y: float) -> tuple[float, float]:
    """根据足端笛卡尔坐标求解髋/膝关节角度。

    Args:
        x: 足端在腿基坐标系下的水平位置（米），向前为正。
        y: 足端在腿基坐标系下的垂直位置（米），向下为正。

    Returns:
        (hip_angle, knee_angle) — 髋关节角与膝关节角（弧度）。

    Raises:
        NotImplementedError: 占位实现，待后续任务接入解析解或数值解。
    """
    raise NotImplementedError("ik_skeleton.solve 待实现")
