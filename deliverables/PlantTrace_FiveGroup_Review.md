# PlantTrace 五组主设备最终复核说明（历史版本）

> 历史版本：本文件记录五组 × 1 台主设备首版；后续 15 合成 + AI4I 扩展见 [PlantTrace_Final_Review.md](<PlantTrace_Final_Review.md>)。
> 提交范围：迁移清单阶段 4–8 的离线必要工作；五组 × 1 台主设备、60 任务。
> 分支：`feature/planttrace`
> 五组实现提交：`703b8de81707aa9216808636c875aeeb6d5f2815`
> CNC 试点实现：`55ed184d252291847f8aa14e65792cf79498c09a`；教育快照：`studytrace-education-snapshot`（`8d41610`）；clean cut：`84720be`
> 本复核附件与样例随后单独提交；分支最新 HEAD 以 `git log -1`/交付回复为准。
> 未推送 GitHub；未调用真实网络模型。

## 1. 验收结论

1. **五组 manifest**：5/5 校验 0 错误；每组 12 任务、8 故障模式、48 点检项、96 条点检日志（7 天）、15 条保养记录、2 版周报、12 条待质检日志。
2. **ReferenceAgent**：**60/60 通过**（5 个 Demo 会话 × 12 任务）。
3. **四类校准**：**5 组 × 12 任务 × 4 类 = 120 个案例全部符合预期**（positive/alternative PASS；wrong/partial FAIL）。
4. **自动测试**：**17/17 通过**（约 65 秒；离线）。
5. **最终导出**：**60 Dataset、60 Bench、5 校准报告、5 静态报告**。
6. 任务/参考/Dataset/Bench/静态报告：**无 `student_id`、`weak_skills`、`exam_countdown` 等旧字段**，静态报告无中文教育术语。

## 2. 最终 Demo 会话

| 工作空间 | 设备 | 会话目录 | 结果 |
|---|---|---|---|
| `cnc_demo` | CNC-01 / CNC 加工中心 01 | `runs/demo_cnc_demo_20261222_064150/` | 12/12 |
| `robot_demo` | ROBOT-01 / 工业机器人 01 | `runs/demo_robot_demo_20261222_064154/` | 12/12 |
| `compressor_demo` | COMPRESSOR-01 / 空压机 01 | `runs/demo_compressor_demo_20261222_064157/` | 12/12 |
| `conveyor_demo` | CONVEYOR-01 / 自动化输送线 01 | `runs/demo_conveyor_demo_20261222_064201/` | 12/12 |
| `aoi_demo` | AOI-01 / AOI 视觉检测 01 | `runs/demo_aoi_demo_20261222_064205/` | 12/12 |

## 3. 产物索引

- Dataset：`../exports/dataset/`（60 个 `*.jsonl`；文件名带 session 与 task_id）。
- Bench：`../exports/bench/`（60 个自包含目录）。
- 校准报告：`../exports/calibration/calibration_report.json`（CNC）及 `calibration_report_robot_demo.json`、`_compressor_demo.json`、`_conveyor_demo.json`、`_aoi_demo.json`。
- 静态报告：`../exports/report/cnc.html`、`robot.html`、`compressor.html`、`conveyor.html`、`aoi.html`。
- 五组 manifest：`../workspaces/*/workspace_manifest.json`。
- 五组任务/参考：CNC 在 `../tasks/`、`../reference/`；其余四组在 `../workspaces/<workspace_id>/tasks/`、`reference/`。
- 完整变更清单（`git diff --stat`）：[PlantTrace_FiveGroup_DiffStat.txt](<PlantTrace_FiveGroup_DiffStat.txt>)（教育快照 → 五组实现提交 `703b8de`，不含后续复核附件；1052 files changed，+26,792 / -53,969）。

### 抽查样例（工业机器人）

- [最终样例说明](<planttrace_final_samples/README.md>)
- manifest：`planttrace_final_samples/workspace_manifest_robot.json`
- 任务：`planttrace_final_samples/task_robot_001_weekly_health_diagnosis.json`
- 参考：`planttrace_final_samples/reference_robot_001_weekly_health_diagnosis_expected.json`
- Dataset：`planttrace_final_samples/dataset_demo_robot_demo_20261222_064154__robot_001_weekly_health_diagnosis.jsonl`
- Bench：`planttrace_final_samples/bench_robot_001_weekly_health_diagnosis/`
- 校准：`planttrace_final_samples/calibration_report_robot_demo.json`
- 静态报告：`planttrace_final_samples/static_report_robot.html`

Dataset 样例顶层元数据（工业机器人）：

```json
{
  "workspace_id": "robot_demo",
  "session": "demo_robot_demo_20261222_064154",
  "run_id": "robot_001_weekly_health_diagnosis",
  "asset_id": "ROBOT-01",
  "asset_name": "工业机器人 01",
  "asset_type_label": "工业机器人",
  "license": "CC0-1.0",
  "provenance": {"available": true}
}
```

## 4. 最终截图

- [CNC 概览（默认工作空间）](<screenshots/final_01_overview_cnc.png>)
- [工业机器人概览（五组切换后）](<screenshots/final_02_robot_overview.png>)
- [工业机器人任务中心](<screenshots/final_03_robot_task_center.png>)
- [工业机器人数据与导出](<screenshots/final_04_robot_data_export.png>)
- [工业机器人运行记录录入](<screenshots/final_05_robot_entry.png>)
- [五组设备管理](<screenshots/final_06_five_group_admin.png>)

历史 CNC 试点截图保留在 `screenshots/pt_*.png`；CNC 试点复核说明见 [PlantTrace_CNC_Pilot_Review.md](<PlantTrace_CNC_Pilot_Review.md>)。

## 5. 数据许可与溯源

- 五组合成数据 CC0-1.0；代码 MIT。
- 每组 `provenance.json` 记录 synthetic、生成器、版本、随机种子、无真实企业/员工/生产数据声明；Dataset/Bench/校准报告带 workspace_id、session、run id、license、provenance。
- 未接入旧公开数据集、公开工业数据或真实工厂数据；未调用真实网络模型生成数据。
- 旧版本及旧公开数据集派生资产保存在 tag 与仓库外归档中，不在当前分支分发。

## 6. 旧资产归档确认

- 本地 tag：`studytrace-education-snapshot`。
- 外部归档：`F:\Work Folder\StudyTrace_education_archive_20261222\`；含 `ARCHIVE_MANIFEST.txt` 和旧版本 runs/exports/workspaces/tasks/reference/deliverables。
- CNC/五组中间产物归档子目录：`planttrace_intermediate_20261222/`、`planttrace_intermediate_20261222b/`、`planttrace_pre_final_20261222/`。
- 当前分支注册表、`workspaces/`、`tasks/`、`reference/`、README、DATA_LICENSES、工具和测试均不含旧版本或旧公开数据集派生资产。
- 未推送 tag 或分支到 GitHub（本地保留，按用户确认）。

## 7. 与清单的差异、未完成项和决定

- 本轮完成五组各 **1 台主设备**；未生成每类 2 台派生设备（计划中的可选第二阶段）。
- 数值阈值和质量目标未冻结（用户确认“只确认命名，数值后议”）；当前默认值见 DOMAIN 第 6 节。`passed = score >= 0.6 × max_score` 也是试点暂定判定。
- 五组共用同一八角色指标/通过率模板（A/C/D/E 高风险、G 稳定、B/F/H 中性），但各组的故障模式、子系统、检查类型、保养动作、前置关系和报告声明独立；三个未覆盖模式按组内角色固定。后续若调整阈值/数据设计，需重跑五组生成、校准、导出、报告和测试。
- `source_log_qc` 同时检查 `inspection_id` 与 `work_order_id` 唯一；异常类型包含 `duplicate_inspection_id`、`duplicate_work_order_id`。
- `asset_profile.json` 额外保留 `audit_title`；审核日期仍以日历为任务事实来源。
- 内部 Python 函数、模块名、API 路由与 registry 的 `students` 键保留旧名（按清单第二阶段再改）；UI 可见文案和外部数据契约已设备语义化。
- 未做网络模型 `llm_loop` smoke、完整网络基线、公开工业数据、真实工厂接入、生产级认证、多用户、包名/仓库名重命名。
- 旧 P2-1 失败案例复核数据随旧版本归档；尚未为 PlantTrace 新建失败案例复核数据。
- `runs/`、`exports/` 为生成物，未纳入 git；静态报告、截图和最终样例在交付工作区可查看。
- 没有推送 GitHub；分支为本地 `feature/planttrace`。

## 8. 复核后建议下一步

1. 用户复核五组领域契约、数据、60 任务、5 份校准与静态报告；确认是否冻结数值阈值。
2. 如需扩展：每类 2 台派生设备（克隆模板/调整记录）、公开工业数据、失败案例复核数据。
3. 若用户明确批准网络 smoke，仅用 `deepseek-flash` low 做一次小任务 `llm_loop`；不做 60 任务全量网络基线。
