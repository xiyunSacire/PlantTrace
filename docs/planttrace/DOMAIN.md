# PlantTrace 领域契约（五组×3设备 + AI4I 公开样本）

> 状态：五组主设备 + 10 台派生设备 + AI4I 2020 独立公开样本已实现；设备组/设备/工作空间、文件契约、12 个任务族和数值阈值已冻结（2026-12-22）。
> Python 包、模块、命令和本地项目目录已改为 `planttrace` / `PlantTrace`；公开仓库为 [xiyunSacire/PlantTrace](https://github.com/xiyunSacire/PlantTrace) 的干净快照（旧私有仓库保留完整历史）。运行时 `student → asset` 改名也已完成（见第 9 节）。
> 本文件是 PlantTrace 的单一领域语义基线。

## 1. 产品与边界

- 产品名：**PlantTrace**；GitHub 仓库名、Python 包名、模块前缀和命令为 `PlantTrace` / `planttrace`。
- 首版背景：离散制造企业的设备健康与生产质量运营。
- 当前版本：**5 个设备组 × 3 台设备（1 台主设备 + 2 台派生设备）= 15 个合成工作空间**；另有 **AI4I 2020 独立公开工业数据工作空间 1 个**。合计 **16 个工作空间、192 个任务**。
- 数据：合成设备数据 + AI4I 2020 故障事件增强公开样本；不含真实企业、员工、生产记录或个人信息；没有真实工厂接口。
- 技术路线：Workspace → Tasks/Reference → Verifier → Calibration → Dataset/Bench。
- 最终离线产物：192 Dataset、192 Bench、16 校准报告、16 静态报告；29 项自动测试。

## 2. 设备组、设备与工作空间

| 设备组（asset_type） | 设备组 ID | 主设备 / 工作空间 | 派生设备 02 / 工作空间 | 派生设备 03 / 工作空间 | 任务 ID 前缀 | 检查项前缀 |
|---|---|---|---|---|---|---|
| `cnc` / CNC 加工中心 | `cnc_group` | `CNC-01` / `cnc_demo`（默认） | `CNC-02` / `cnc_demo_02` | `CNC-03` / `cnc_demo_03` | 主设备 `cnc`；派生用 workspace_id | 主 `CNC`；派生 `CNC2`、`CNC3` |
| `robot` / 工业机器人 | `robot_group` | `ROBOT-01` / `robot_demo` | `ROBOT-02` / `robot_demo_02` | `ROBOT-03` / `robot_demo_03` | 主设备 `robot`；派生用 workspace_id | 主 `ROBOT`；派生 `ROBOT2`、`ROBOT3` |
| `compressor` / 空压机 | `compressor_group` | `COMPRESSOR-01` / `compressor_demo` | `COMPRESSOR-02` / `compressor_demo_02` | `COMPRESSOR-03` / `compressor_demo_03` | 主设备 `compressor`；派生用 workspace_id | 主 `COMP`；派生 `COMP2`、`COMP3` |
| `conveyor` / 自动化输送线 | `conveyor_group` | `CONVEYOR-01` / `conveyor_demo` | `CONVEYOR-02` / `conveyor_demo_02` | `CONVEYOR-03` / `conveyor_demo_03` | 主设备 `conveyor`；派生用 workspace_id | 主 `CONV`；派生 `CONV2`、`CONV3` |
| `aoi` / AOI 视觉检测 | `aoi_group` | `AOI-01` / `aoi_demo` | `AOI-02` / `aoi_demo_02` | `AOI-03` / `aoi_demo_03` | 主设备 `aoi`；派生用 workspace_id | 主 `AOI`；派生 `AOI2`、`AOI3` |

公开工业数据独立工作空间：

| 类别 | 工作空间 | 设备 ID / 名称 | 任务 ID 前缀 | 许可 |
|---|---|---|---|---|
| `public_ai4i` / 公开工业数据样本 | `ai4i_2020` | `AI4I-01` / AI4I 2020 预测性维护样本 | `ai4i` | CC-BY-4.0（AI4I 原始数据）+ MIT（任务覆盖层） |

- `workspaces/registry.json`：`default_workspace = cnc_demo`；6 个 `classes`，总计 16 个 `assets`。
- 五个主设备工作空间登记为模板、受保护、`origin = builtin`；10 个派生工作空间受保护、非模板、`origin = derived`，并带 `derived_from`。
- AI4I 工作空间受保护、非模板、`origin = public_ai4i`；不在五个设备组模板中。
- registry 的 `classes` 键按用户确认保留；`classes[].assets` 已完成改名。
- 派生设备默认命名与差异：
  - 工作空间 `<primary_workspace>_02` / `_03`，设备 ID `<PREFIX>-02` / `-03`，名称 `<label> 02` / `03`。
  - 独立随机种子：主设备 1000–1007；派生 02 为 2000–2007；派生 03 为 3000–3007。
  - 保养日期整体偏移：派生 02 为 -1 天；派生 03 为 +1 天。
  - 初始健康指数偏移：派生 02 为 +0.02；派生 03 为 -0.02。
  - 每日建议保养分钟：主设备 30；派生 02 为 25；派生 03 为 35。
  - 故障模式结构、任务族和输出契约保持一致；派生记录因种子/偏移而不同。

## 3. 文件与字段契约

### 3.1 文件改名对照（历史映射）

| 教育快照中的文件 | PlantTrace 文件 |
|---|---|
| `knowledge_graph.json` | `failure_mode_graph.json` |
| `question_bank.csv` | `check_items.csv` |
| `student_profile.json` | `asset_profile.json` |
| `review_history.csv` | `maintenance_history.csv` |
| `syllabus/*.md` | `inspection_standard/*.md` |
| `calendar/exam_calendar.md` | `calendar/maintenance_calendar.md` |
| `reports/weekly_report_*.md` | `reports/weekly_equipment_report_*.md` |

> 历史映射中的 `student_*` 只用于说明旧版来源；当前任务、参考、Dataset、Bench 和静态报告不含这些旧字段。

### 3.2 `failure_mode_graph.json`

节点字段：`failure_mode_id`、`name`、`subsystem`、`criticality`（同组节点合计 1.0）、`prerequisites`、`check_type`；边字段：`from`、`to`、`relation`。

合成设备每工作空间 8 个故障模式（5 组共享同一角色模板，但各组的模式名称、子系统、检查类型、保养动作和前置关系独立）：

| 设备组 | 故障模式 |
|---|---|
| CNC | 主轴振动、冷却液压力、刀具磨损、导轨润滑、伺服报警、定位精度、防护门联锁、程序传输 |
| 工业机器人 | 关节电流、气路压力、减速机温度、视觉标定、夹具状态、末端定位、安全光栅、急停回路 |
| 空压机 | 排气温度、油压、电机电流、振动、滤芯压差、泄漏、冷却水、储气压力 |
| 自动化输送线 | 皮带跑偏、光电检测、电机温度、轴承振动、物料堵塞、张紧、急停、变频器报警 |
| AOI 视觉检测 | 光源亮度、相机焦距、图像噪声、定位偏移、误报率、漏检率、通信、镜头污染 |

AI4I 2020 独立工作空间使用 5 个模式列，模式 ID 为 `ai4i.*`：

| failure_mode_id | 名称 | 来源列 | 子系统 |
|---|---|---|---|
| `ai4i.tool_wear_failure` | 刀具磨损失效 | TWF | 刀具/主轴 |
| `ai4i.heat_dissipation_failure` | 散热失效 | HDF | 冷却/散热 |
| `ai4i.power_failure` | 功率失效 | PWF | 电源/驱动 |
| `ai4i.overstrain_failure` | 过载失效 | OSF | 传动/负载 |
| `ai4i.random_failure` | 随机失效 | RNF | 随机因素 |

合成设备模式 ID 形如 `<group>.*`；AI4I 的 criticality 由原始 10,000 行中五个模式列计数归一化（合计 1.0）。AI4I 模式无前置关系。

### 3.3 `check_items.csv`

列：`check_id`, `failure_mode_id`, `failure_mode_name`, `check_type`, `severity`, `max_score`, `source`。

- 合成设备：每模式 6 条，每工作空间 48 条；`max_score=100`。
- AI4I：每模式 1 条，共 5 条；`source=ai4i2020`，`max_score=100`。

### 3.4 `logs/YYYY-MM-DD.jsonl`

每行字段：
`inspection_id, asset_id, date, check_id, failure_mode_id, passed, score, max_score, duration_sec, attempt, shift, work_order_id, source`。

- **已冻结判定**：`passed = score >= 0.6 × max_score`。
- 合成设备：每工作空间 96 条，7 天，每模式 12 条；`passed` 与分数保持一致；`source=synthetic_demo`。
- AI4I：348 行故障事件 × 5 个模式列 = 1,740 条，7 个合成日期，每模式 348 条；`source=ai4i2020_failure_sample`；附加 `udi`、`product_id`、`type`、`source_machine_failure` 原始字段。
- AI4I 的日期、检查/工单 ID、用时、班次和 `source` 是合成任务层；TWF/HDF/PWF/OSF/RNF 标签来自公开数据。
- 五组主设备及派生设备数据周期均为 `2026-12-15` 至 `2026-12-21`。

### 3.5 `maintenance_history.csv`

列：`maintenance_id, asset_id, failure_mode_id, performed_date, action, work_order_id, duration_min, note`。

- 合成设备：每工作空间 15 条；每组三个未覆盖模式（角色 A/B/C）按 14 天窗口识别。
- 派生设备保养日期按第 2 节偏移，未覆盖模式保持未覆盖。
- AI4I：10 条合成保养覆盖层记录；TWF/PWF/RNF 未覆盖，HDF/OSF 覆盖。AI4I 原始数据没有保养字段，这一点在 provenance 中明确标注。
- 旧 `reviewed_date/source` 不再使用；`performed_date/action` 是现行字段。

### 3.6 `asset_profile.json`

字段：`asset_id, asset_name, asset_type, line_id, model, health_index, preferred_maintenance_minutes_per_day, last_updated, history, notes`。
试点额外保留 `audit_title` 作为画像中的“下次审核/保养”标题；审核日期以 `calendar/maintenance_calendar.md` 为任务事实来源。

- 主设备型号：CNC-800H、RB-2000、AC-160、CV-1200、AOI-X500；派生设备复用对应组型号。
- 派生设备线体 ID 为 `LINE-<GROUP>-02/03`，健康指数为组初始值 +0.02 / -0.02（截断 0..1），每日建议保养分钟为 25 / 35。
- AI4I 工作空间初始健康指数等于样本内五个模式通过率；`preferred_maintenance_minutes_per_day=30`。

### 3.7 其他快照文件

- `inspection_standard/<group>_inspection_standard.md` 或 `ai4i_2020_inspection_standard.md`：点检标准与故障模式。
- `calendar/maintenance_calendar.md`：审核/保养节点（2027-01-15）与保养窗口。
- `reports/weekly_equipment_report_YYYY-MM-DD.md`：每工作空间 2 版历史设备周报；最新版日期（2026-12-14）早于数据周期，用于 `report_version` 和 `report_fact_check`。
- `incoming/raw_logs_2026-12-22.jsonl`：每工作空间 12 条原始日志，3 条有效、9 条故意异常；异常覆盖重复工单、缺字段、资产 ID 不匹配、非法日期、非法 `passed`、未知检查项、未知故障模式、检查项/故障模式不匹配、日期不匹配。
- `workspaces/<workspace_id>/provenance.json`：合成或公开来源、许可、生成器、版本、随机种子/选择方法、无真实数据声明和免责声明。
- AI4I 原始 CSV：`workspaces/ai4i_2020/raw/ai4i2020.csv`；来源/许可/选择说明：`workspaces/ai4i_2020/raw/SOURCE.md`。
- 历史 AI4I 公开数据样本的日期、点检/工单 ID、维护、报告和画像属于 PlantTrace 任务覆盖层；不得视为真实工厂数据。

## 4. 字段映射（历史教育 → 企业契约）

`student_id→asset_id`、`student_name→asset_name`、`subject→asset_type`、`subject_label→asset_type_label`、`skill_id→failure_mode_id`、`skill_name→failure_mode_name`、`question_id→check_id`、`correct→passed`、`mastery→health_index`、`mastery_trend→health_trend`、`exam_weight→criticality`、`weak_skills→high_risk_modes`、`strong_skills→stable_modes`、`uncovered_skills→uncovered_modes`、`weak_threshold→risk_threshold`、`strong_threshold→stable_threshold`、`weak_min_attempts→min_checks_for_risk`、`exam_date→audit_date`、`exam_title→audit_title`、`days_remaining→days_to_audit`、`study_days_available→maintenance_days_available`、`total_study_minutes→total_maintenance_minutes`、`parent_summary→manager_summary`、`parent_talking_points→manager_talking_points`、`review_plan→maintenance_plan`、`learning_path→remediation_path`。

派生映射：
- `accuracy→pass_rate`、`attempts→checks`、`total_attempts→total_checks`、`total_correct→total_passed`、`error_count→failed_count`、`extra_correct_needed→extra_passes_needed`、`seconds_per_correct→seconds_per_pass`。
- `skill_stats→mode_stats`、`skill_facts→mode_facts`、`skill_gaps→mode_gaps`、`skill_time→mode_time`、`focus_skills→focus_modes`、`target_skill_ids→target_failure_mode_ids`、`attention_skill_ids→attention_failure_mode_ids`、`mentioned_skill_ids→mentioned_failure_mode_ids`。
- `time_spent_sec→duration_sec`、`total_time_sec→total_duration_sec`、`total_time_minutes→total_duration_minutes`、`avg_time_per_attempt_sec→avg_duration_per_check_sec`、`avg_time_sec→avg_duration_sec`、`slow_avg_sec→slow_avg_duration_sec`、`day_time→day_duration`。
- `review_history→maintenance_history`、`reviewed_date→performed_date`、`review_window_days→maintenance_window_days`、`review_id→maintenance_id`、`last_reviewed→last_performed`、`days_since_review→days_since_maintenance`、`daily_minutes→maintenance_minutes_per_day`。
- `learning_rate→health_update_rate`、`daily_mastery→daily_health`、`daily_update_summary.json→daily_health_summary.json`、`study_sequence→remediation_sequence`。

## 5. 12 个任务族（名称冻结）

| task_type | 标题 | 主要输出 |
|---|---|---|
| `weekly_health_diagnosis` | 周度设备健康诊断 | `outputs/weekly_health_diagnosis.json` |
| `coverage_gap` | 风险覆盖缺口 | `outputs/coverage_gap.json` |
| `daily_health_update` | 每日设备健康画像更新 | `outputs/daily/state_YYYY-MM-DD.json`、`outputs/daily_health_summary.json` |
| `maintenance_plan` | 保养与点检计划 | `outputs/maintenance_plan.json` |
| `source_log_qc` | 原始运行日志质检 | `outputs/source_log_qc.json` |
| `report_version` | 设备报告版本追溯 | `outputs/report_version.json` |
| `audit_countdown` | 审核/保养倒计时 | `outputs/audit_countdown.json` |
| `manager_summary` | 值班经理摘要 | `outputs/manager_summary.json` |
| `maintenance_time_audit` | 检修工时审计 | `outputs/maintenance_time_audit.json` |
| `report_fact_check` | 报告事实核对 | `outputs/report_fact_check.json` |
| `quality_goal_gap` | 质量目标差距 | `outputs/quality_goal_gap.json` |
| `remediation_path` | 故障处置路径 | `outputs/remediation_path.json` |

任务 ID：

- 合成主设备：`<group>_001_*` … `<group>_012_*`，例如 `robot_001_weekly_health_diagnosis`。
- 合成派生设备：`<workspace_id>_001_*` …，例如 `cnc_demo_02_001_weekly_health_diagnosis`。
- AI4I：`ai4i_001_*` … `ai4i_012_*`。

每组/设备 12 个任务，共 192 个；五组任务标题相同，设备语义通过 task 元数据、schema、提示词和 AI4I 模式集合表达。

## 6. 已冻结的数值阈值（v1.0，2026-12-22）

用户已确认按当前默认值冻结；以下值写入 generator、task 配置、参考和校准，后续变更需重新生成并重跑验收：

- `min_checks_for_risk = 8`
- `risk_threshold = 0.70`
- `stable_threshold = 0.80`
- `health_threshold = 0.75`
- `health_update_rate = 0.25`
- `maintenance_window_days = 14`
- 保养计划：`7` 天、每天 `30` 分钟、每个高风险模式至少覆盖 `2` 次
- 质量目标：`target_mode_pass_rate = 0.80`、`target_overall_pass_rate = 0.85`、`focus_mode_count = 3`
- 检修工时：`slow_avg_duration_sec = 90`
- 审核/保养节点：`2027-01-15`
- **`passed = score >= 0.6 × max_score`**

AI4I 与合成设备共用同一组阈值和通过线；AI4I 使用 5 个模式列作为检查结果。AI4I 工作空间是故障事件增强样本，通过率不代表原始数据集或真实工厂的正常发生率。

## 7. 算法语义

- 周度诊断：按模式统计 `checks/passed/pass_rate/failed_count`；checks 达到阈值且 pass_rate 低于风险阈值列为高风险，按 pass_rate 升序、failed_count 降序、failure_mode_id 升序；pass_rate 达到稳定阈值列为稳定模式。
- 覆盖缺口：以 `performed_date >= as_of - maintenance_window_days` 视为已覆盖；从未覆盖或间隔 ≥21 天为 high，14–20 天为 medium，其余 low。
- 每日画像：`health_after = clamp(health_before + health_update_rate × (observed_pass_rate - health_before), 0, 1)`；每日覆盖 `state/asset_profile.json` 并保留 history。
- 审核倒计时：`days_to_audit = audit_date - as_of`；可保养整天数 = max(0, days_to_audit - 1)；总分钟 = 天数 × 每日建议保养分钟。
- 质量目标差距：`weighted_pass_rate = Σ(criticality × pass_rate)`；模式差距、加权差距、需补通过次数按提示词与参考输出计算。
- 故障处置路径：以高风险模式及其传递先修模式为 targets；先修模式健康指数低于阈值视为 prerequisite gap；按 criticality 降序、health_index 升序、failure_mode_id 升序做拓扑排序。
- AI4I 工作空间使用相同算法；其 `prerequisites` 为空，因此整改目标只来自高风险模式本身。

## 8. 数据来源、许可与规模

### 8.1 合成设备

- 由 `tools/build_plant_demo.py` 确定性生成；默认生成 15 个工作空间（每类 1 主设备 + 2 派生设备）。
- 每工作空间：8 个故障模式、48 个点检项、96 条点检日志、15 条保养记录、2 版设备周报、12 条原始日志、12 个任务。
- 15 个工作空间合计：120 个模式节点、720 个点检项、1,440 条点检日志、225 条保养记录、30 版设备周报、180 条待质检日志、180 个任务。
- 数据许可：CC0-1.0；代码许可：MIT。
- 每个工作空间的 provenance 记载 synthetic、生成器、版本、来源、随机种子/派生关系、隐私和免责声明。

### 8.2 AI4I 2020 公开样本

- 来源：UCI Machine Learning Repository dataset 601，AI4I 2020 Predictive Maintenance Dataset。
- 引用：AI4I 2020 Predictive Maintenance Dataset [Dataset]. (2020). UCI Machine Learning Repository. https://doi.org/10.24432/C5HS5C.
- 许可：CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）。
- 工作空间：`ai4i_2020`；独立 `public_ai4i` 类别；原始 CSV 保留在 `workspaces/ai4i_2020/raw/ai4i2020.csv`；`raw/SOURCE.md` 记录来源与许可。
- 样本选择：原始 10,000 行中，TWF/HDF/PWF/OSF/RNF 任一为 1 的行全部纳入，共 348 行；这是**故障事件增强样本**，不是代表性故障率样本。原始数据本身也是合成工业基准数据。
- 任务层：5 个模式、5 个点检项、1,740 条日志、10 条保养记录、2 版报告、12 条 incoming 日志、12 个任务；日期、点检/工单 ID、用时、保养、报告和画像为 PlantTrace 合成覆盖层。
- 数据集元数据带有 CC-BY-4.0 许可和 attribution；不得把该样本描述为真实工厂生产数据。

### 8.3 总计

16 个工作空间、192 个任务、192 份 Dataset、192 个 Bench、16 份校准报告、16 份静态报告；按工作空间累计 125 个故障模式节点、725 个点检项、3,180 条点检日志、235 条保养记录、32 版报告、192 条 incoming 日志。

## 9. 改名与内部事项状态

- **已完成**：运行时 `student → asset` 改名，包含：
  - `studytrace/students.py → planttrace/assets.py`（历史名到当前名）；
  - Python 函数、内部变量与测试；
  - API 路由 `/api/student* → /api/asset*`，包括 `/api/assets/create|update|delete`；
  - registry `classes[].students → classes[].assets`；
  - 前端内部 key、CSS/JS 状态和 `origin: ui_student → ui_asset`；
  - 当前文档与测试中的运行时命名。
- **按用户确认保留**：registry `classes` 键、本地完整 Git 历史、旧私有 `StudyTrace` 仓库；公开仓库 `xiyunSacire/PlantTrace` 是当前干净快照。
- **已完成项目改名**：本地文件夹 `PlantTrace`、Python 包 `planttrace`、CLI/模块导入 `planttrace`、环境变量前缀 `PLANTRACE_`、本地认证库 `.planttrace/`、Cookie `planttrace_session`、静态报告全局量 `__PLANTRACE_*` / `PlantTraceCharts`、Ollama 生成配置模型名 `planttrace-qwen35-2b`。旧 `studyTrace` 兼容别名不保留。
- **历史兼容**：`tests/` 中仍保留对 `student_id` 等旧字段的禁用扫描，以及历史文档/旧产物中的旧名称；这些是回归检查/历史材料，不是运行时字段。
- **没有**：旧教育版资产回迁、真实工厂接入、第三方生产认证；公开仓库历史为干净快照，不包含旧教育版提交/tag。

## 10. 本地多用户、权限、审计与工厂数据接入

这是一个本地可交付框架，不是第三方认证产品：

- **账户与角色**：`viewer`（只读用户）、`engineer`（工程师）、`admin`（管理员）。管理员可管理用户；工程师可运行、校准、录入、上传、接入、导入数据；只读用户只能查看。
- **认证**：SQLite 用户库默认 `.planttrace/auth.sqlite3`（已 gitignore；可用 `PLANTRACE_AUTH_DB` 覆盖）。密码以 PBKDF2-HMAC-SHA256（310,000 次）加盐存储；登录使用 HttpOnly、SameSite=Lax 的本地会话 Cookie，也支持 `Authorization: Bearer <token>` 供 API 客户端使用；会话默认 12 小时。
- **用户管理**：命令行 `python -m planttrace user create|list|set-role|display-name|reset-password|disable|enable|delete`；HTTP `/api/users/create|update|delete`（仅管理员）；不能删除/禁用/降级最后一个启用的管理员。
- **审计**：SQLite `audit` 表记录登录/登出、用户管理、数据接入、运行、验证、导出、校准、构建、manifest 保存、录入、上传和设备增删改；可通过 `python -m planttrace audit` 或 `/api/audit`（仅管理员）查看。
- **登录界面**：Web UI 启动后先登录；顶部显示用户名/角色；只读用户隐藏开发者模式；支持退出登录。
- **工厂数据接入**：
  - CLI：`python -m planttrace ingest --workspace <id> --kind logs|maintenance --file <path> [--format csv|jsonl|json] [--align] [--no-rebuild]`。
  - HTTP：`POST /api/ingest`，JSON 体含 `workspace`、`kind`、`format`、`content`（或 `records` 数组）及可选的 `align_manifest`、`rebuild`。
  - 标准 logs 字段：`date, failure_mode_id, check_id, passed, duration_sec`（可选 `shift`、`attempt`）；maintenance 字段：`date, failure_mode_id, action, duration_min`（可选 `note`）。
  - 接入记录经相同校验和追加路径写入，标记 `source=factory_ingest`、`WO-FACTORY`/`WO-M-FACTORY` 工单前缀；单次最多 500 条（可分批）。工厂字段到标准字段的专用 ETL 由调用方/后续适配器完成。
  - 未提供真实工厂数据或工厂接口；AI4I 是公开基准样本，不是“真实工厂数据”。
- **限制**：本地账户（无 SSO/企业目录）、无第三方安全认证/渗透测试、无正式审计留存策略、无生产部署编排；这些不能宣称已满足。真实工厂接入需要用户授权、数据/接口和隐私/安全评估。

## 11. 最终验收清单（当前版本）

1. 16 个工作空间 manifest 校验 0 错误；5 个设备组 × 3 台设备 + AI4I 独立样本。
2. 192 个任务 ReferenceAgent 全部通过。
3. 16 个工作空间 × 四类校准全部符合预期。
4. 192 个 Dataset、192 个 Bench、16 份校准报告、16 份静态报告齐全。
5. 任务/参考/Dataset/Bench/静态报告无旧教育字段；仅测试保留旧字段禁用扫描。
6. 派生设备具有不同的随机种子、保养日期、健康基线、建议保养分钟和日志记录。
7. AI4I 工作空间带 CC BY 4.0 来源、原始 CSV、选择方法、attribution 和 provenance；原数据导出带 CC-BY-4.0 许可。
8. 本地登录、角色权限、会话、用户管理、审计和工厂 CSV/JSONL 接入框架测试通过；未宣称第三方认证或真实工厂接入。
