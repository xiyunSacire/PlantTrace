# 空压机点检标准（Demo）

适用设备：COMPRESSOR-03，空压机 03，型号 AC-160；下次审核/保养：2027-01-15。

| failure_mode_id | 故障模式 | 子系统 | 关键度 | 点检要求 |
|---|---|---|---:|---|
| compressor.exhaust_temperature | 排气温度 | 排气系统 | 0.16 | 按点检项清单执行并通过传感器/人工复核 |
| compressor.oil_pressure | 油压 | 润滑系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| compressor.motor_current | 电机电流 | 电气驱动 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| compressor.vibration | 振动 | 机械系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| compressor.filter_pressure_diff | 滤芯压差 | 过滤系统 | 0.12 | 按点检项清单执行并通过传感器/人工复核 |
| compressor.leakage | 泄漏 | 密封系统 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| compressor.cooling_water | 冷却水 | 冷却系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| compressor.air_tank_pressure | 储气压力 | 储气系统 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |

说明：保养覆盖以 maintenance_history.csv 的 performed_date 为准；未覆盖故障模式按维护窗口规则识别。
