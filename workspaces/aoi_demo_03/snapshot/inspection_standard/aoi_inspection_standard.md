# AOI 视觉检测点检标准（Demo）

适用设备：AOI-03，AOI 视觉检测 03，型号 AOI-X500；下次审核/保养：2027-01-15。

| failure_mode_id | 故障模式 | 子系统 | 关键度 | 点检要求 |
|---|---|---|---:|---|
| aoi.light_brightness | 光源亮度 | 光学系统 | 0.16 | 按点检项清单执行并通过传感器/人工复核 |
| aoi.camera_focus | 相机焦距 | 成像系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| aoi.image_noise | 图像噪声 | 图像处理 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| aoi.positioning_offset | 定位偏移 | 机械定位 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| aoi.false_positive_rate | 误报率 | 检测算法 | 0.12 | 按点检项清单执行并通过传感器/人工复核 |
| aoi.missed_detection_rate | 漏检率 | 检测算法 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |
| aoi.communication | 通信 | 通信系统 | 0.10 | 按点检项清单执行并通过传感器/人工复核 |
| aoi.lens_contamination | 镜头污染 | 光学系统 | 0.14 | 按点检项清单执行并通过传感器/人工复核 |

说明：保养覆盖以 maintenance_history.csv 的 performed_date 为准；未覆盖故障模式按维护窗口规则识别。
