# AI4I 2020 公开样本点检标准（独立数据源）

来源：UCI AI4I 2020 Predictive Maintenance Dataset，CC BY 4.0；DOI 10.24432/C5HS5C。
本工作空间使用 348 行故障事件样本（原始 10,000 行中五个模式列任一为 1），共 1740 条点检日志。
原始传感器值与 Machine failure/TWF/HDF/PWF/OSF/RNF 列来自公开数据；日期、点检编号、保养、报告与画像为合成任务层。

| failure_mode_id | 故障模式 | 来源列 | 子系统 | 关键度 | 点检项 |
|---|---|---|---|---:|---|
| ai4i.tool_wear_failure | 刀具磨损失效 | TWF | 刀具/主轴 | 0.123 | AI4I-CHK-001 |
| ai4i.heat_dissipation_failure | 散热失效 | HDF | 冷却/散热 | 0.308 | AI4I-CHK-002 |
| ai4i.power_failure | 功率失效 | PWF | 电源/驱动 | 0.255 | AI4I-CHK-003 |
| ai4i.overstrain_failure | 过载失效 | OSF | 传动/负载 | 0.263 | AI4I-CHK-004 |
| ai4i.random_failure | 随机失效 | RNF | 随机因素 | 0.051 | AI4I-CHK-005 |

说明：故障事件样本刻意增强了异常，不代表 AI4I 原始数据或真实工厂的故障发生率。
