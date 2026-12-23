# PlantTrace 最终复核说明（16 工作空间）

> 范围：5 个设备组 × 3 台设备（1 主 + 2 派生 = 15 个合成工作空间）+ AI4I 2020 独立公开样本 1 个。
> 本地开发分支：`feature/planttrace`；已推送至公开仓库 [xiyunSacire/PlantTrace](https://github.com/xiyunSacire/PlantTrace) 的 `main`（干净快照，不含旧教育版历史）。
> 本轮扩展核心提交：`ab4817cc44239360a5a4e1affa4656b9dafda335`
> 完整改名为 PlantTrace 的提交：`89a3992b5f47a165b9506f547181f3bd61823bad`
> 历史：CNC 试点 `55ed184`；五组首版 `703b8de`；五组复核包 `fbc2fa0`；教育快照 `studytrace-education-snapshot`（`8d41610`）。这些 hash/tag 属于本地完整历史/旧私有仓库；公开仓库为干净快照。
> 最终复核附件提交见本轮最新 HEAD/交付回复。
> 本地项目已完整改名为 PlantTrace（目录/包/CLI）；本地 Ollama qwen35-2b 单任务测试见 [PlantTrace_Rename_Local_Model_Test.md](<PlantTrace_Rename_Local_Model_Test.md>)。
> 已按审批执行一次 `deepseek-flash` low 单任务强模型基线（通过，未做全量网络基线）；未接入真实工厂数据；未宣称第三方生产认证。

## 1. 验收结论

1. **16 个工作空间**：5 个设备组 × 3 台设备 + AI4I 独立样本；6 个 classes、16 个 assets。
2. **Manifest**：16/16 校验 0 错误。
3. **ReferenceAgent**：**192/192 通过**（16 个 Demo 会话 × 12）。
4. **四类校准**：**16 × 12 × 4 = 768 个案例符合预期**（positive/alternative PASS；wrong/partial FAIL）。
5. **自动测试**：**29/29 通过，241.328 秒**（离线；含认证 HTTP/RBAC、CSV/JSONL 接入、派生与 AI4I 验收）。
6. **最终导出**：**192 Dataset、192 Bench、16 校准报告、16 静态报告**。
7. **许可**：180 份合成 Dataset/Bench 为 CC0-1.0；12 份 AI4I 为 CC-BY-4.0；代码 MIT。
8. **冻结**：阈值/质量目标/通过线已冻结；`passed = score >= 0.6 × max_score`。
9. **改名**：项目目录/包/命令行已改为 `PlantTrace` / `planttrace`；全部运行时 `student→asset` 也已完成。保留 registry `classes` 键、本地完整历史和旧私有仓库；公开仓库为干净快照。
10. **多用户/接入**：本地账户、角色、会话、审计、工厂 CSV/JSONL 接入框架完成并通过测试；浏览器验证管理员登录和只读账户限制。
11. **本地模型 smoke**：`planttrace-qwen35-2b` 在 `cnc_001_weekly_health_diagnosis` 上未通过验证（score 0.6111，`validation_failed`）；ReferenceAgent 通过（1.0）。详见 [本地模型测试记录](<PlantTrace_Rename_Local_Model_Test.md>)。
12. **强模型 smoke**：`deepseek-flash-low` 在同一任务上通过（score 1.0，18/18 检查，1 次调用，17,901 tokens）；未做全量网络基线。详见 [强模型单任务基线](<PlantTrace_Strong_Model_Baseline.md>)。

## 2. 最终 Demo 会话

| 工作空间 | 会话 |
|---|---|
| `cnc_demo` | `demo_cnc_demo_20261222_123024` |
| `cnc_demo_02` | `demo_cnc_demo_02_20261222_123027` |
| `cnc_demo_03` | `demo_cnc_demo_03_20261222_123031` |
| `robot_demo` | `demo_robot_demo_20261222_123035` |
| `robot_demo_02` | `demo_robot_demo_02_20261222_123038` |
| `robot_demo_03` | `demo_robot_demo_03_20261222_123042` |
| `compressor_demo` | `demo_compressor_demo_20261222_123045` |
| `compressor_demo_02` | `demo_compressor_demo_02_20261222_123049` |
| `compressor_demo_03` | `demo_compressor_demo_03_20261222_123053` |
| `conveyor_demo` | `demo_conveyor_demo_20261222_123057` |
| `conveyor_demo_02` | `demo_conveyor_demo_02_20261222_123101` |
| `conveyor_demo_03` | `demo_conveyor_demo_03_20261222_123104` |
| `aoi_demo` | `demo_aoi_demo_20261222_123108` |
| `aoi_demo_02` | `demo_aoi_demo_02_20261222_123112` |
| `aoi_demo_03` | `demo_aoi_demo_03_20261222_123115` |
| `ai4i_2020` | `demo_ai4i_2020_20261222_123119` |

## 3. 产物索引

- Dataset：`../exports/dataset/`（192 个 `*.jsonl`）。
- Bench：`../exports/bench/`（192 个自包含目录）。
- 校准报告：`../exports/calibration/calibration_report.json`（CNC 默认）+ 另外 15 个 `calibration_report_<workspace_id>.json`。
- 静态报告：`../exports/report/cnc.html`、`cnc_demo_02.html`、`cnc_demo_03.html`、`robot.html`、`robot_demo_02.html`、`robot_demo_03.html`、`compressor.html`、`compressor_demo_02.html`、`compressor_demo_03.html`、`conveyor.html`、`conveyor_demo_02.html`、`conveyor_demo_03.html`、`aoi.html`、`aoi_demo_02.html`、`aoi_demo_03.html`、`ai4i.html`。
- 完整变更清单：[PlantTrace_Final_DiffStat.txt](<PlantTrace_Final_DiffStat.txt>)（教育快照 → 完整改名提交 `89a3992`，不含后续复核附件；1662 files changed，+101,932 / -55,739）。

### 抽查样例（新增能力）

- [最终样例说明](<planttrace_final16_samples/README.md>)
- 派生设备样例：`planttrace_final16_samples/cnc_demo_02/`（manifest、任务、参考、Dataset、Bench、校准、静态报告）
- AI4I 公开样本样例：`planttrace_final16_samples/ai4i_2020/`（同上）
- 历史五组样例：`planttrace_final_samples/`（保留，不删除）

## 4. 本轮扩展内容

### 4.1 派生设备

- 每类新增 02/03 两台：`cnc_demo_02/03`、`robot_demo_02/03`、`compressor_demo_02/03`、`conveyor_demo_02/03`、`aoi_demo_02/03`。
- 工作空间/设备 ID/任务前缀/检查项前缀按 DOMAIN 第 2 节；任务 ID 使用 workspace 前缀避免冲突。
- 不同随机种子（2000/3000）、保养日期偏移（-1/+1 天）、健康基线偏移（+0.02/-0.02）、建议保养分钟（25/35）；参考、校准、导出和报告均独立生成。
- 派生设备受保护、非模板、不可通过 UI 删除；主设备模板仍可克隆。

### 4.2 AI4I 2020 独立公开样本

- 工作空间 `ai4i_2020`，类别 `public_ai4i`，设备 `AI4I-01`；不在 5 个设备组模板中。
- 来源：UCI dataset 601，AI4I 2020 Predictive Maintenance Dataset；CC BY 4.0；DOI [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C)。原始 CSV 在 `workspaces/ai4i_2020/raw/ai4i2020.csv`，来源/许可见 `raw/SOURCE.md`。
- 样本：原始 10,000 行中，TWF/HDF/PWF/OSF/RNF 任一为 1 的全部 **348 行**；故障事件增强样本，非代表性发生率。
- 5 个模式、5 个点检项、1,740 条日志、10 条合成保养覆盖层、2 版报告、12 条 incoming、12 个任务。
- 日期、检查/工单 ID、用时、保养、报告和画像是 PlantTrace 合成任务层；原始标签来自公开数据。
- 12 个 Dataset/Bench、校准报告和静态报告均携带 CC-BY-4.0，并保留 provenance/attribution。

### 4.3 冻结数值

已按 2026-12-22 用户确认冻结：`min_checks_for_risk=8`、risk 0.70、stable 0.80、health 0.75、update 0.25、window 14、7 天/30 分钟/coverage 2、目标 80%/85%、focus 3、slow 90 秒、审核节点 2027-01-15、`passed = score >= 0.6 × max_score`。这些值在 generator、task 配置、参考、校准和测试中一致。

### 4.4 运行时改名

- `studytrace/students.py → planttrace/assets.py`（历史名到当前名）；函数/内部变量/UI 内部 key/测试/当前文档改为 asset。
- API：`/api/asset`、`/api/asset-admin`、`/api/assets/create|update|delete`；registry `classes[].assets`；`ui_asset`。
- 项目完整改名：本地目录 `PlantTrace`、包/模块/CLI `planttrace`、环境变量 `PLANTRACE_*`、认证库 `.planttrace/`、Cookie `planttrace_session`、静态全局量 `__PLANTRACE_*` / `PlantTraceCharts`；不保留 `studytrace` 兼容别名。
- 保留：registry `classes` 键、本地完整 Git 历史、旧私有 `StudyTrace` 仓库；公开仓库 `xiyunSacire/PlantTrace` 为当前干净快照。
- 测试仍保留 `student_id` 等旧字段**禁用扫描**；历史文档中的旧名称是历史材料。

### 4.5 本地多用户、权限、审计与接入

- 账户：SQLite `.planttrace/auth.sqlite3`（gitignore），PBKDF2-HMAC-SHA256 310k 次；角色 viewer/engineer/admin；会话 Cookie（HttpOnly/SameSite=Lax）与 Bearer token；默认 12 小时。
- 登录界面、用户/角色显示、退出；只读用户隐藏开发者模式。管理员 CLI/HTTP 用户管理；最后管理员保护；密码重置撤销会话。
- 审计：登录/登出、用户管理、运行、验证、导出、校准、构建、manifest、录入、上传、接入、设备增删改。
- 工厂数据接入：CLI/HTTP CSV/JSONL/JSON；logs/maintenance 标准字段；资产/模式/点检/日期/类型校验；`source=factory_ingest`、`WO-FACTORY`/`WO-M-FACTORY`；单次最多 500 条；可选 manifest 对齐/重建。
- 认证与接入测试：`test_auth.py`（含真实 HTTP 登录/RBAC/Bearer/登出）与 `test_ingest.py` 均通过。
- 详见 [docs/planttrace/AUTH_INGEST.md](<../docs/planttrace/AUTH_INGEST.md>)。

## 5. 最终截图（`screenshots/`）

- [登录页](<screenshots/final16_01_login.png>)
- [派生设备 CNC 02 概览](<screenshots/final16_02_overview_derived.png>)
- [AI4I 2020 公开样本概览](<screenshots/final16_03_ai4i_overview.png>)
- [设备管理（16 设备 / 6 类 / 5 模板）](<screenshots/final16_04_asset_admin.png>)
- [AI4I 数据与导出（CC-BY-4.0）](<screenshots/final16_05_data_export.png>)
- [AI4I 任务中心](<screenshots/final16_06_task_center.png>)

历史五组截图 `final_*.png` 和 CNC 试点 `pt_*.png` 保留。浏览器验证：管理员可切换 16 工作空间、查看设备管理与数据；只读用户仅见概览/设备画像、无开发者模式。

## 6. 测试与运行摘要

- 29 项测试通过，耗时 241.328 秒；自动化测试/Demo 无网络模型调用。
- 本地模型测试：`ollama-qwen35-2b` → `planttrace-qwen35-2b` 单任务未通过验证（score 0.6111，7 个检查失败；prompt 15,973 / completion 1,998 tokens）；ReferenceAgent 通过（1.0）。会话 `runs/baseline_20261222_122538/`，报告 `exports/baselines/baseline_20261222_122538/baseline.md`。
- 强模型 smoke：`deepseek-flash-low` 同任务通过（score 1.0，18/18，1 次调用，17,901 tokens）；未做全量网络基线。会话 `runs/baseline_20261223_004439/`，详情见 [PlantTrace_Strong_Model_Baseline.md](<PlantTrace_Strong_Model_Baseline.md>)。
- 最终批量运行：`run_demo.cmd`、`run_calibrate.cmd`、`run_report.cmd` 全部成功，生成 192/192/16/16 产物。
- 最终文件检查：AI4I 12 份 Dataset 为 CC-BY-4.0，其余 180 份为 CC0-1.0；静态报告无教育字段/旧字段。
- UI 服务在截图验证后停止；静态报告和产物保留。

## 7. 归档与旧资产

- 外部归档新增 `F:\Work Folder\StudyTrace_education_archive_20261222\planttrace_pre_final16_20261222/`（最终扩展前 runs 2,079 files、exports 2,028 files）；改名前的最终 Demo/导出归档在 `planttrace_pre_rename_20261222/`；旧 build/egg-info 缓存归档在 `planttrace_pre_rename_build_20261222/`。
- 旧五组复核/差异清单已改为 `PlantTrace_FiveGroup_Review.md` / `PlantTrace_FiveGroup_DiffStat.txt`，链接保留；CNC 试点材料保留。
- 旧教育/旧公开数据集资产仍在 tag 和外部归档，不进入当前注册表或产物。
- 已推送至公开仓库 `xiyunSacire/PlantTrace` 的 `main`（干净快照，不含旧教育版历史/tag）；旧私有 `StudyTrace` 仓库保留完整历史。

## 8. 未完成 / 边界（如实声明）

- **没有真实工厂数据**：工厂接入是标准 CSV/JSONL 框架；真实数据、PLC/SCADA/MES 连接器和授权映射未做。AI4I 是公开基准，不是真实工厂数据。
- **没有第三方生产认证**：本地账户/权限/会话/审计不等同于认证。未做 SSO/OIDC、企业目录、MFA、多租户、静态库加密、审计轮转/SIEM、渗透测试或正式安全审查。
- 用户管理、审计、工厂接入暂无专用 UI 页面；CLI 与 HTTP API 可用。
- 已按用户审批执行一次 `deepseek-flash` low 单任务强模型 smoke（通过，17,901 tokens）；未做 192 任务全量网络基线，也未调用其他网络模型。自动化测试/Demo 仍为离线。
- AI4I 是故障事件增强样本，不代表原始数据集或真实工厂故障流行率；不能用于真实生产决策。
- 当前只有 AI4I 一个公开工业数据源；没有其他公开工业数据。
- 旧失败案例复核数据未在 PlantTrace 重建；当前无 PlantTrace 失败案例复核数据。
- 阈值已冻结；后续若改数值，必须重新生成/运行/校准/导出/报告/测试。

## 9. 复核后下一步建议

1. 用户复核实名文件、AI4I 许可/样本和本地认证配置方式；登录前先创建管理员。
2. 若继续：提供真实工厂数据/接口与授权，明确身份/认证需求；选择是否补充用户管理/审计/接入 UI。
3. 网络 smoke 已完成一次（`deepseek-flash` low）；后续若扩展仍只用该模型做小任务，不做 192 任务全量网络基线。
4. 如需其他公开工业数据，先核对许可和字段映射再另建独立工作空间。
