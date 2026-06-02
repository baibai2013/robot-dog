# motor_pwm.cpp 接口设计要点

任务 ID：`cdb98b46`
目标：为四足机器狗单腿提供 PWM 舵机驱动接口，封装关节级 `set_angle` 与底层 `set_pwm` 两层 API。

## 接口签名

```cpp
// 关节级接口：按关节 ID 设置目标角度
//   joint_id: 0 = 髋 (hip), 1 = 膝 (knee)
//   angle_deg: 目标角度，单位 °，建议范围 0-180
// 返回: true 成功，false 越界或未初始化
bool set_angle(uint8_t joint_id, float angle_deg);

// 底层接口：直接对指定 GPIO 输出 PWM 占空比
//   pin: ESP32 GPIO 编号
//   duty: 占空比 0.0 - 1.0(也可改为 us 脉宽，见下)
void set_pwm(uint8_t pin, float duty);
```

调用关系：`set_angle` 内部调用 `set_pwm`，根据 `joint_id` 查表得到 GPIO，并把 `angle_deg` 线性映射到 500–2500 µs 脉宽。

## GPIO 引脚分配

| 关节 | joint_id | GPIO  |
|------|----------|-------|
| 髋   | 0        | GPIO18 |
| 膝   | 1        | GPIO19 |

> 与 `firmware/wiring.json` 中的 GPIO13/14 不一致，本任务以本 README 为准；后续需在 wiring.json 与 specs 中同步更新。

## PWM 时序参数（MG996R）

- 载波频率：**50 Hz**（周期 20 ms）
- 脉宽范围：**500 µs – 2500 µs**
  - 500 µs  → 0°
  - 1500 µs → 90°（中位）
  - 2500 µs → 180°
- 角度→脉宽：`pulse_us = 500 + angle_deg * (2000 / 180)`

## ESP32 实现建议

- 使用 LEDC 外设，分辨率 16-bit（65535）。
- 在 50 Hz 下，1 个 LEDC tick ≈ 20000 µs / 65535 ≈ 0.305 µs，足以覆盖 500–2500 µs 精度。
- duty 计算：`duty = pulse_us / 20000.0 * 65535`。
- 每个关节独占 1 个 LEDC channel，髋=channel 0、膝=channel 1。

## 安全约束

- `set_angle` 必须做范围 clamp（0°–180°），越界返回 false 并记录日志。
- 上电默认输出 1500 µs（中位），避免舵机抽搐。
- 若 `joint_id` 未知，立即 return false，不调用 `set_pwm`。
