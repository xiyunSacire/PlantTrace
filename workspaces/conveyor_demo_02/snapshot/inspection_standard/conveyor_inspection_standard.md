# 自动化输送线点检标准（Demo）

适用设备：CONVEYOR-02，自动化输送线 02，型号 CV-1200；下次审核/保养：2027-01-15。

| failure_mode_id | 故障模式 | 子系统 | 关键度 | 点检要求 |
|---|---|---|---:|---|
| conveyor.belt_deviation | 皮带跑偏 | 皮带系统 | 0.16 | 按点检项清单执行并通过传感器/人工复核 |
| conveyor.photoelectric_detection | 光电检测 | 检测系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| conveyor.motor_temperature | 电机温度 | 驱动系统 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| conveyor.bearing_vibration | 轴承振动 | 传动系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| conveyor.material_blockage | 物料堵塞 | 物料输送 | 0.12 | 按点检项清单执行并通过传感器/人工复核 |
| conveyor.tension | 张紧 | 皮带张紧 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| conveyor.emergency_stop | 急停 | 安全系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| conveyor.vfd_alarm | 变频器报警 | 电气驱动 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |

说明：保养覆盖以 maintenance_history.csv 的 performed_date 为准；未覆盖故障模式按维护窗口规则识别。
