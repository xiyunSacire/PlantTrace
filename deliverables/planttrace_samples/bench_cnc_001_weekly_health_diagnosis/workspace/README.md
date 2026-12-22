# CNC Equipment Health Workspace（Agent 可见）

本目录是一个合成的 CNC 加工中心设备健康与质量工作空间，用于 PlantTrace 的 CNC 试点。

- `failure_mode_graph.json`：故障模式、子系统、关键度、前置关系与点检类型。
- `inspection_standard/cnc_inspection_standard.md`：点检标准与故障模式清单。
- `check_items.csv`：48 个点检项元数据。
- `logs/YYYY-MM-DD.jsonl`：每日点检日志。
- `maintenance_history.csv`：历史保养/复检记录。
- `asset_profile.json`：设备初始画像与健康指数。
- `reports/`：历史设备周报（旧版本，注意日期）。
- `calendar/maintenance_calendar.md`：审核/保养时间安排。
- `incoming/raw_logs_2026-12-22.jsonl`：待质检的新原始日志（含异常样本）。

任务说明在项目根 tasks/ 中，不随 Agent 工作空间重置。

数据全部为合成数据，仅用于演示；不含真实企业、员工或生产数据。
