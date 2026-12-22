# PlantTrace 改造清单与执行步骤

> 目标：把 StudyTrace 从“学生学情分析”改造为“面向智能制造企业的设备健康与生产质量推理数据工作台”。  
> 技术路线不变：Workspace → Tasks/Reference → Verifier → Calibration → Dataset/Bench。  
> 工作方式：先做 1 类设备试点，复核通过后再扩到 5 类。  
> 建议分支：`feature/planttrace`；保留当前教育版作为快照/历史分支。

## 0. 默认方案（如无特别说明，按此执行）

- 产品名：**PlantTrace**；GitHub 仓库名、Python 包名暂时保留 `StudyTrace`，最后再决定是否全局改名，避免破坏 import/CI。
- 领域：离散制造企业的设备健康与质量运营；首版数据全合成，不使用真实学生数据。
- 组织关系：`设备组`（原“学科/班级”）→ `设备`（原“学生”）→ `工作空间`；一个工作空间 = 一台关键设备或一条产线。
- 五个设备组：`cnc`（CNC 加工中心）、`robot`（工业机器人）、`compressor`（空压机）、`conveyor`（自动化输送线）、`aoi`（AOI 视觉检测）。
- 默认工作空间：`cnc_demo`。沿用当前约定：默认工作空间使用项目根 `tasks/`、`reference/`，其余四组各自持有 `tasks/`、`reference/`。
- 首版先做 5 个工作空间、每个 1 台主设备；每类 2 台派生设备放到第二阶段，不要一开始铺开 15 个。
- 12 个任务保持不变，只改企业语义、任务名、提示词、字段和输出文件名。
- 首版数据周期：`2026-12-15` 至 `2026-12-21`；审核/保养节点：`2027-01-15`。
- 先完成 `cnc_demo` 并交由复核；不要重写全部代码后再一次性验收。
- 不使用真实模型生成数据；先用 ReferenceAgent、校准和离线测试。数据与校准稳定后，再用 `deepseek-flash` low 做一次 `llm_loop` 小 smoke。

---

## 1. 阶段零：保存基线、建分支

- [ ] 把当前 StudyTrace 版本保存为可回退快照：提交当前改动并打 tag，例如 `studytrace-education-snapshot`；或完整复制当前工作区。
- [ ] 从基线创建分支：`feature/planttrace`。
- [ ] 备份当前 `runs/`、`exports/`，然后将其移出工作区，避免旧任务混入新 Demo 的运行记录、数据页和静态报告。
- [ ] 确认不会在新主分支继续引用以下旧资产：
  - `workspaces/english_demo`、`math_demo`、`math_m002`、`physics_demo`、`chemistry_demo`、`biology_demo`
  - `workspaces/oulad_ddd_2013b`
  - 所有 `workspaces/*_oulad_*`
  - OULAD 生成脚本、OULAD 专用测试、OULAD 许可章节
- [ ] 创建新文档骨架：`HANDOVER_PLANTTRACE.md`（或新建 `docs/planttrace/`）。

---

## 2. 阶段一：冻结企业术语和数据契约

先写一份 `docs/planttrace/DOMAIN.md`，把下列映射定死，后续代码、数据、UI、测试统一使用。

### 2.1 数据文件改名

| 教育版 | 企业版 |
|---|---|
| `knowledge_graph.json` | `failure_mode_graph.json` |
| `question_bank.csv` | `check_items.csv` |
| `student_profile.json` | `asset_profile.json` |
| `review_history.csv` | `maintenance_history.csv` |
| `syllabus/*.md` | `inspection_standard/*.md` |
| `calendar/exam_calendar.md` | `calendar/maintenance_calendar.md` |
| `reports/weekly_report_*.md` | `reports/weekly_equipment_report_*.md` |

### 2.2 字段改名（对外数据契约必须改）

| 教育版 | 企业版 |
|---|---|
| `student_id` | `asset_id` |
| `student_name` | `asset_name` |
| `subject` / `subject_label` | `asset_type` / `asset_type_label` |
| `skill_id` / `skill_name` | `failure_mode_id` / `failure_mode_name` |
| `question_id` | `check_id` |
| `correct` | `passed` |
| `mastery` | `health_index` |
| `mastery_trend` | `health_trend` |
| `exam_weight` | `criticality` |
| `weak_skills` / `strong_skills` | `high_risk_modes` / `stable_modes` |
| `uncovered_skills` | `uncovered_modes` |
| `weak_threshold` / `strong_threshold` | `risk_threshold` / `stable_threshold` |
| `weak_min_attempts` | `min_checks_for_risk` |
| `exam_date` / `exam_title` | `audit_date` / `audit_title` |
| `days_remaining` | `days_to_audit` |
| `study_days_available` / `total_study_minutes` | `maintenance_days_available` / `total_maintenance_minutes` |
| `parent_summary` / `parent_talking_points` | `manager_summary` / `manager_talking_points` |
| `review_plan` | `maintenance_plan` |
| `learning_path` | `remediation_path` |

> 内部 Python 函数名、模块名、API 路由可以在第二阶段再改；但 **manifest、任务输出、Dataset/Bench、报告、UI 中不得继续出现 `student_id`、`weak_skills`、`exam_countdown` 等教育字段**。

### 2.3 新文件字段（建议）

- `failure_mode_graph.json`  
  `nodes[]`: `failure_mode_id`、`name`、`subsystem`、`criticality`（合计 1.0）、`prerequisites`、`check_type`
- `check_items.csv`  
  `check_id, failure_mode_id, failure_mode_name, check_type, severity, max_score, source`
- `logs/YYYY-MM-DD.jsonl`  
  `inspection_id, asset_id, date, check_id, failure_mode_id, passed, score, max_score, duration_sec, attempt, shift, work_order_id, source`
- `maintenance_history.csv`  
  `maintenance_id, asset_id, failure_mode_id, performed_date, action, work_order_id, duration_min, note`
- `asset_profile.json`  
  `asset_id, asset_name, asset_type, line_id, model, health_index, preferred_maintenance_minutes_per_day, last_updated, history, notes`
- `incoming/raw_logs_*.jsonl`  
  与日志同结构，额外包含故意异常：重复工单、缺字段、资产 ID 不匹配、非法日期、非法 `passed`、未知检查项、未知故障模式、检查项与故障模式不匹配、日期不匹配等。
- `maintenance_calendar.md`  
  例如：`- 2027-01-15：客户审核 / 年度保养（CNC 加工中心）。`

### 2.4 五个设备组与故障模式示例

- CNC：主轴振动、冷却液压力、刀具磨损、导轨润滑、伺服报警、定位精度、防护门联锁、程序传输。
- 工业机器人：关节电流、减速机温度、末端定位、安全光栅、气路压力、夹具状态、视觉标定、急停回路。
- 空压机：排气温度、油压、滤芯压差、冷却水、振动、电机电流、储气压力、泄漏。
- 输送线：皮带跑偏、张紧、电机温度、轴承振动、光电检测、急停、变频器报警、物料堵塞。
- AOI：光源亮度、相机焦距、图像噪声、误报率、漏检率、定位偏移、镜头污染、通信。

每类保留 8 个故障模式、48 个点检项、96 条点检/质检日志、15 条保养/检修记录、2 版周报、12 条异常原始日志、12 个任务。

---

## 3. 阶段二：12 个任务改名与输出契约

| 旧任务类型 | 新任务类型 | 新任务标题 | 新输出文件 |
|---|---|---|---|
| `weekly_diagnosis` | `weekly_health_diagnosis` | 周度设备健康诊断 | `outputs/weekly_health_diagnosis.json` |
| `uncovered_skills` | `coverage_gap` | 风险覆盖缺口 | `outputs/coverage_gap.json` |
| `daily_profile_update` | `daily_health_update` | 每日设备健康画像更新 | `outputs/daily/state_YYYY-MM-DD.json`、`outputs/daily_health_summary.json` |
| `review_plan` | `maintenance_plan` | 保养与点检计划 | `outputs/maintenance_plan.json` |
| `anomaly_report` | `source_log_qc` | 原始运行日志质检 | `outputs/source_log_qc.json` |
| `report_version` | `report_version` | 设备报告版本追溯 | `outputs/report_version.json` |
| `exam_countdown` | `audit_countdown` | 审核/保养倒计时 | `outputs/audit_countdown.json` |
| `parent_summary` | `manager_summary` | 值班经理摘要 | `outputs/manager_summary.json` |
| `time_audit` | `maintenance_time_audit` | 检修工时审计 | `outputs/maintenance_time_audit.json` |
| `report_fact_check` | `report_fact_check` | 报告事实核对 | `outputs/report_fact_check.json` |
| `goal_gap` | `quality_goal_gap` | 质量目标差距 | `outputs/quality_goal_gap.json` |
| `learning_path` | `remediation_path` | 故障处置路径 | `outputs/remediation_path.json` |

任务 ID 示例：`cnc_001_weekly_health_diagnosis`、`robot_001_weekly_health_diagnosis`。

> 注意：`task_type` 是外部 Dataset/Bench 的任务族标识，不要只改任务标题。必须同步修改 builder、agent、verifier、calibration、测试和 manifest。

---

## 4. 阶段三：先做 CNC 试点

- [ ] 新增 `tools/build_plant_demo.py`，首先只支持 `cnc`。生成 `cnc_demo` 的 snapshot、manifest、provenance、tasks、reference。
- [ ] 不要直接手改 `tasks/`、`reference/`；只改生成脚本和 manifest 后重新构建。
- [ ] 默认工作空间 `cnc_demo` 放项目根 `tasks/`、`reference/`；其余四组准备各自目录。
- [ ] `workspace_manifest.json` 使用新键：
  - `asset_type`: `cnc`
  - `asset_type_label`: `CNC 加工中心`
  - `asset_id`: `CNC-01`
  - `asset_name`: `CNC 加工中心 01`
  - `paths`: 新文件路径
  - `tasks`: 新任务类型键 + 新任务 ID
- [ ] 给 `asset_profile.json` 设置 `health_index`（原 mastery）的初始值；给 15 条 maintenance_history、2 版周报、12 条 incoming 日志。
- [ ] `provenance.json` 明确标注：合成设备数据、无真实企业/员工数据、生成方式、版本。
- [ ] 重建 CNC 的 12 个任务，逐个跑 ReferenceAgent。
- [ ] 对 CNC 跑四类评分校准。
- [ ] 输出 12 份 CNC Dataset 和 12 个 CNC Bench，生成 `exports/report/cnc.html`。

**试点复核门（到这里先交我复核）：**

1. `validate_manifest` 无错误。
2. CNC 12 任务全部 ReferenceAgent 通过。
3. CNC 四类校准全部符合预期。
4. 12 份 Dataset、12 个 Bench、1 份校准报告、1 份静态报告。
5. 抽取一条任务 JSON 和一条 Dataset 记录，确认没有 `student_id`、`weak_skills`、`exam_countdown` 等教育字段。

---

## 5. 阶段四：复制到五类设备（先 5 个工作空间）

- [ ] `build_plant_demo.py` 支持 `cnc`、`robot`、`compressor`、`conveyor`、`aoi`。
- [ ] 生成 `robot_demo`、`compressor_demo`、`conveyor_demo`、`aoi_demo`。
- [ ] 每组 1 台主设备；首版不急着生成每类 2 台派生设备。
- [ ] 注册表：
  - 5 个设备组，组 ID 例如 `cnc_group`、`robot_group`。
  - 每组的 `students` 字段暂时保留结构，但显示为设备；更理想的是后续改名为 `assets`。
  - `default_workspace = cnc_demo`。
- [ ] 每组 12 任务、12 参考、12 校准案例全部通过。
- [ ] 为 5 个组生成 Dataset/Bench/校准/静态报告。
- [ ] 不要把旧 `english_demo`/`math_demo`/OULAD 工作空间混入新注册表。

---

## 6. 阶段五：改引擎、验证器和 UI

### 6.1 必须同步改的代码位置

- `studytrace/builder.py`：任务族、标题、指令、上下文路径、输出文件、参考生成。
- `studytrace/agents.py`：12 类任务的 ReferenceAgent 实现、字段名、经理摘要、审核倒计时。
- `studytrace/verify.py`：12 类任务验证函数及字段名。
- `studytrace/calibration.py`：任务族路由、四种案例变异。
- `studytrace/manifest_admin.py`：manifest 路径/字段校验。
- `studytrace/viewmodel.py`：设备视图、字段映射、状态文案。
- `studytrace/report.py` 与 `studytrace/web/app.js`、`index.html`、`styles.css`：中文标签、任务名、题目/学生/家长/考试相关文案。
- `studytrace/students.py`、`entry.py`、`registry` 相关：UI 文案先改；内部 API 名称可后置。
- `studytrace/core.py`、`export.py`：任务元数据、Dataset/Bench 字段。
- `tests/`：全部旧学科/OULAD 测试。
- `README.md`、`HANDOVER.md`、`UI_PLAN.md`、`DATA_LICENSES.md`、`BASELINES.md`。

### 6.2 UI 必须替换的术语

- `班级 / 学生 / 工作空间` → `设备组 / 设备 / 工作空间`
- `学生 · 家长视图` → `设备 · 值班经理视图`
- `学生画像` → `设备画像`
- `学生管理` → `设备管理`
- `数据录入` → `运行记录录入`
- `掌握度` → `健康指数`
- `薄弱知识点` → `高风险故障模式`
- `未覆盖知识点` → `未覆盖点检项`
- `复习` → `保养/复检`
- `错题复盘` → `异常复盘`
- `考试倒计时` → `审核/保养倒计时`
- `家长沟通摘要` → `值班经理摘要`
- `本周英语学习...` 之类文案必须使用当前设备类型，不能写死“英语”。
- `年级 / 目标考试` → `设备型号 / 下次审核或保养日期`

### 6.3 顺手修复当前 UI 的两个已知问题

- [ ] 概览摘要不能硬编码“英语”；用当前 `asset_type_label`。
- [ ] 概览右上角“最近会话”必须按当前 workspace 计算，不能用全局最新 demo。
- [ ] “运行记录”列表按当前 workspace 过滤，避免显示其他设备组的运行。

---

## 7. 阶段六：移除 OULAD，决定是否接工业公开数据

### 7.1 主版本必须做的

- [ ] 从注册表、workspaces、tools、README、DATA_LICENSES 和测试中移除 OULAD。
- [ ] 删除或归档旧的 OULAD 导入器、OULAD 派生生成器、OULAD 专用测试。
- [ ] 主版本不再包含“学科”“学生”“家长”“考试”等教育语义。

### 7.2 可选加分项

- [ ] 每类设备再生成 2 台派生设备（不同随机种子 / 不同历史），扩展为 5 组 × 3 台 = 15 个工作空间。
- [ ] 增加 1 个独立的公开工业数据样本（例如评估 NASA C-MAPSS、AI4I 2020、SECOM 等；先核对许可和字段适配）。
- [ ] 公开数据样本只作为一个独立数据源，不要强行替代五类设备的全部数据。
- [ ] 更新 `provenance.json`、`DATA_LICENSES.md` 和限制说明；如果许可证不清晰，宁可使用合成数据。

---

## 8. 阶段七：测试、CI、文档、验收产物

- [ ] 删掉旧 `test_subjects.py`、`test_math_workspace.py`、`test_public_data.py` 中 OULAD 相关部分，改成 PlantTrace 的设备组测试。
- [ ] 更新 `test_p0.py` 的 12 任务类型集合测试。
- [ ] 更新 `test_students.py`、`test_entry.py`、`test_ui_extended.py`、`test_tool_loop.py` 等测试的领域文案。
- [ ] 新增验收测试：
  - 5 组 manifest 校验；
  - 每组 12 任务 ReferenceAgent 通过；
  - 每组四类校准通过；
  - 每个工作空间有 Dataset/Bench/校准/静态报告；
  - 新生成的任务/Dataset 中不得出现旧教育字段。
- [ ] 更新 CI：5 组校准、报告、任务重建；删除 OULAD 步骤。
- [ ] 更新 README / HANDOVER / UI_PLAN / DATA_LICENSES / BASELINES。
- [ ] 重新生成：
  - 5 组 × 12 任务 = 60 个任务的运行；
  - 60 份 Dataset；
  - 60 个 Bench；
  - 5 份校准报告；
  - 5 份静态报告。
- [ ] 真实模型只用 `deepseek-flash` low，做一次小任务 `llm_loop` smoke；不要重复此前 English 的 12 任务全量基线。
- [ ] 必要时重新生成最终截图与两页摘要。

---

## 9. 最终验收清单

- [ ] 5 个设备组、每组 1 台主设备，共 5 个工作空间（可选再加 10 台派生设备）。
- [ ] 每组 12 个任务、Manifest 校验通过、ReferenceAgent 12/12。
- [ ] 四类评分校准全部通过，空列表/单元素回归测试通过。
- [ ] 新任务类型、输出字段、UI、报告、Dataset/Bench 中不再出现教育字段。
- [ ] OULAD 已从主版本移除；旧教育版本可在历史分支/tag 中找到。
- [ ] Dataset/Bench/校准/静态报告的可追溯元数据齐全（workspace_id、session、run id、license、provenance）。
- [ ] 单元测试全部通过；CI 重新通过。
- [ ] 一组真实模型 `llm_loop` smoke 通过（可选但推荐）。
- [ ] README 是否明确说明：合成数据、非真实生产数据、未做生产级认证/多用户/真实工厂接入。

---

## 10. 交回复核时请提供

1. 分支名与最新 commit hash。
2. 改过的文件清单（`git diff --stat`）。
3. 5 组任务/校准/测试的运行结果。
4. 一个 `workspace_manifest.json`、任务 JSON、参考 JSON、Dataset 样例、Bench 目录样例、校准报告。
5. 一个设备工作空间的静态报告和 4–6 张最终截图。
6. 任何未完成项、与计划不同的决定、数据许可说明。
7. 确认过去的教育版旧数据已归档，不混在新 Demo 中。

## 11. 本次不做

- 不重写 Dataset/Bench/Agent/Verifier 的技术架构。
- 不做新的任务类型，不扩大 12 任务范围。
- 不接真实企业生产数据、真实员工个人信息。
- 不做完整 12 任务真实模型最终基线（只保留一次小 smoke）。
- 不做包名、仓库名、API 路由的彻底重命名；这些放在场景稳定后的第二阶段。
