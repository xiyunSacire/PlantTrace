# PlantTrace CNC 试点复核说明

> 提交范围：迁移清单阶段 0–3（CNC 试点复核门）；按用户要求，未扩展到其余 4 个设备组、未推送 GitHub。
> 分支：`feature/planttrace`
> 核心实现提交：`55ed184d252291847f8aa14e65792cf79498c09a`
> 教育版快照：tag `studytrace-education-snapshot`（commit `8d41610`）
> clean-cut 提交：`84720be`
> 本复核附件与样例随后单独提交；分支最新 HEAD 以 `git log -1`/交付回复为准。

## 1. 验收结论

1. `validate_manifest`：**0 错误**。
2. CNC 12 个任务 ReferenceAgent：**12/12 通过**；最终 Demo 会话 `demo_20261222_054840`。
3. 四类评分校准：**12/12 符合预期**（每个任务 positive/alternative PASS，wrong/partial FAIL）。
4. 产物：**12 份 Dataset、12 个 Bench、1 份校准报告、1 份静态报告**。
5. 抽样任务 JSON 与 Dataset 记录：**无 `student_id`、`weak_skills`、`exam_countdown` 等旧字段**；静态报告也无中文教育术语。

## 2. 运行与测试结果

- 最终离线 Demo：`../runs/demo_20261222_054840/`（12 个 run，全部通过）。
- 测试：**13/13 通过**，最终运行约 10.8 秒；覆盖 manifest/快照契约、12 任务 ReferenceAgent、四类校准、空列表/单元素校准回归、Dataset/Bench 元数据、运行记录录入、设备管理。测试产物保留在 `../tests/_tmp/`（不自动清理）。
- 校准报告：`../exports/calibration/calibration_report.json`；样例副本 `planttrace_samples/calibration_report.json`。
- 静态报告：`../exports/report/cnc.html`（261.4 KB）；样例副本 `planttrace_samples/static_report_cnc.html`。

### 12 任务 Demo 结果

| 任务 ID | 通过检查 |
|---|---|
| `cnc_001_weekly_health_diagnosis` | 18/18 |
| `cnc_002_coverage_gap` | 13/13 |
| `cnc_003_daily_health_update` | 17/17 |
| `cnc_004_maintenance_plan` | 19/19 |
| `cnc_005_source_log_qc` | 18/18 |
| `cnc_006_report_version` | 15/15 |
| `cnc_007_audit_countdown` | 17/17 |
| `cnc_008_manager_summary` | 20/20 |
| `cnc_009_maintenance_time_audit` | 26/26 |
| `cnc_010_report_fact_check` | 25/25 |
| `cnc_011_quality_goal_gap` | 22/22 |
| `cnc_012_remediation_path` | 21/21 |

## 3. 产物与样例索引

- 完整 manifest：`../workspaces/cnc_demo/workspace_manifest.json`；样例副本 `planttrace_samples/workspace_manifest.json`。
- 任务 JSON 样例：`../tasks/cnc_001_weekly_health_diagnosis.json`；副本 `planttrace_samples/task_cnc_001_weekly_health_diagnosis.json`。
- 参考 JSON 样例：`../reference/cnc_001_weekly_health_diagnosis_expected.json`；副本 `planttrace_samples/reference_cnc_001_weekly_health_diagnosis_expected.json`。
- Dataset 样例：`../exports/dataset/demo_20261222_054840__cnc_001_weekly_health_diagnosis.jsonl`；副本 `planttrace_samples/dataset_demo_20261222_054840__cnc_001_weekly_health_diagnosis.jsonl`。
- Bench 目录样例：`../exports/bench/cnc_001_weekly_health_diagnosis/`；副本 `planttrace_samples/bench_cnc_001_weekly_health_diagnosis/`（自包含 `task.json`、`workspace/`、`reference/expected.json`、`provenance.json`）。
- 12 份 Dataset：`../exports/dataset/`；12 个 Bench：`../exports/bench/`。
- 校准报告：`../exports/calibration/calibration_report.json`。
- 静态报告：`../exports/report/cnc.html`。
- 完整变更清单（`git diff --stat`）：[PlantTrace_CNC_Pilot_DiffStat.txt](<PlantTrace_CNC_Pilot_DiffStat.txt>)（教育快照 → 核心实现提交 `55ed184`，不含后续复核附件）。

Dataset 样例顶层元数据：

```json
{
  "workspace_id": "cnc_demo",
  "session": "demo_20261222_054840",
  "run_id": "cnc_001_weekly_health_diagnosis",
  "asset_id": "CNC-01",
  "asset_name": "CNC 加工中心 01",
  "asset_type_label": "CNC 加工中心",
  "license": "CC0-1.0",
  "provenance": {"available": true}
}
```

## 4. 最终截图

- [概览](<screenshots/pt_01_overview.png>)
- [设备画像](<screenshots/pt_02_asset_profile.png>)
- [任务中心](<screenshots/pt_03_task_center.png>)
- [数据与导出](<screenshots/pt_04_data_export.png>)
- [运行记录录入](<screenshots/pt_05_entry.png>)
- [设备管理](<screenshots/pt_06_asset_admin.png>)

## 5. 数据许可与溯源

- 当前数据全部合成：CC0-1.0；代码 MIT。
- `workspaces/cnc_demo/provenance.json` 明确记录 synthetic、生成器、版本、随机种子、无真实企业/员工/生产数据声明。
- 未接入 OULAD、未接入公开工业数据、未调用真实网络模型生成数据。
- 旧教育版和旧公开数据集派生资产保存在 tag 与仓库外归档中，不在当前分支分发。

## 6. 旧资产归档确认

- 本地 tag：`studytrace-education-snapshot`。
- 外部归档：`F:\Work Folder\StudyTrace_education_archive_20261222\`；内含教育快照 `runs/exports/workspaces/tasks/reference/deliverables`、归档清单 `ARCHIVE_MANIFEST.txt`，以及 CNC 中间产物子目录 `planttrace_intermediate_20261222`、`planttrace_intermediate_20261222b`。
- 当前分支注册表、`workspaces/`、`tasks/`、`reference/`、README、DATA_LICENSES、工具和测试均不含旧教育/OULAD 资产。
- 未推送 tag 或分支到 GitHub（本地保留，按用户确认）。

## 7. 与清单的差异、未完成项和决定

- 本轮只完成 CNC；其余 4 个设备组、每类派生设备、5 组/60 任务验收仍在复核之后。
- 数值阈值和质量目标未冻结（用户确认“只确认命名，数值后议”）；当前默认值见 DOMAIN 第 6 节。`passed = score >= 0.6 × max_score` 也是试点暂定判定。
- 质检试点同时检查 `inspection_id` 唯一和 `work_order_id` 唯一，异常类型在清单的“重复工单”之外保留/增加了 `duplicate_inspection_id`、`duplicate_work_order_id`。
- `asset_profile.json` 额外保留 `audit_title`；日期事实仍以日历为准。
- 内部 Python 函数、模块名、API 路由与 registry 的 `students` 键保留旧名（按清单第二阶段再改）；UI 可见文案和外部数据契约已改为设备语义。
- 未做网络模型 `llm_loop` smoke；未做完整网络基线；未接公开工业数据、真实工厂、生产级认证、多用户、包名/仓库名重命名。
- 旧 P2-1 失败案例复核数据随教育版归档；尚未为 PlantTrace 新建失败案例复核数据。
- `runs/`、`exports/` 为生成物，未纳入 git；静态报告与截图在交付工作区可查看。
- 没有推送 GitHub；分支为本地 `feature/planttrace`。

## 8. 复核后建议下一步

1. 用户复核 CNC 领域契约、12 任务字段和校准结果；确认数值阈值是否要调整。
2. 确认通过后，将 `build_plant_demo.py` 扩展到其余 4 个设备组、各组 1 台主设备。
3. 再按清单阶段 5–8 完成跨组 UI/test/CI/docs 和最终验收；网络模型仅做一次经批准的 `deepseek-flash` low `llm_loop` 小 smoke。
