# 工业机器人点检标准（Demo）

适用设备：ROBOT-01，工业机器人 01，型号 RB-2000；下次审核/保养：2027-01-15。

| failure_mode_id | 故障模式 | 子系统 | 关键度 | 点检要求 |
|---|---|---|---:|---|
| robot.joint_current | 关节电流 | 关节驱动 | 0.16 | 按点检项清单执行并通过传感器/人工复核 |
| robot.air_pressure | 气路压力 | 气动系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| robot.gearbox_temperature | 减速机温度 | 减速机 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| robot.vision_calibration | 视觉标定 | 视觉系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| robot.gripper_state | 夹具状态 | 末端执行 | 0.12 | 按点检项清单执行并通过传感器/人工复核 |
| robot.end_effector_positioning | 末端定位 | 末端执行 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| robot.safety_light_curtain | 安全光栅 | 安全系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| robot.emergency_stop_loop | 急停回路 | 安全系统 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |

说明：保养覆盖以 maintenance_history.csv 的 performed_date 为准；未覆盖故障模式按维护窗口规则识别。
