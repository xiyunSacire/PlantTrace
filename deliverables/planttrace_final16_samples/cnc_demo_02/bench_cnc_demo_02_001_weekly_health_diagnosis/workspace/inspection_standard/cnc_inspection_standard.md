# CNC 加工中心点检标准（Demo）

适用设备：CNC-02，CNC 加工中心 02，型号 CNC-800H；下次审核/保养：2027-01-15。

| failure_mode_id | 故障模式 | 子系统 | 关键度 | 点检要求 |
|---|---|---|---:|---|
| cnc.spindle_vibration | 主轴振动 | 主轴系统 | 0.16 | 按点检项清单执行并通过传感器/人工复核 |
| cnc.coolant_pressure | 冷却液压力 | 冷却系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| cnc.tool_wear | 刀具磨损 | 刀具系统 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| cnc.guideway_lubrication | 导轨润滑 | 进给系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| cnc.servo_alarm | 伺服报警 | 伺服系统 | 0.12 | 按点检项清单执行并通过传感器/人工复核 |
| cnc.positioning_accuracy | 定位精度 | 进给系统 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| cnc.door_interlock | 防护门联锁 | 安全系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| cnc.program_transfer | 程序传输 | 数控系统 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |

说明：保养覆盖以 maintenance_history.csv 的 performed_date 为准；未覆盖故障模式按维护窗口规则识别。
