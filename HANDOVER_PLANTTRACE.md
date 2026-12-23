# PlantTrace 交接文档（16 工作空间最终版本）

> 产品：**PlantTrace**；仓库/包/命令仍为 `PlantTrace` / `planttrace`。
> 本地开发分支：`feature/planttrace`；公开仓库 `main` 为当前 PlantTrace 干净快照（已推送至 `xiyunSacire/PlantTrace`）；完整历史在本地分支与旧私有 `StudyTrace` 仓库。
> 本轮扩展核心提交：`ab4817cc44239360a5a4e1affa4656b9dafda335`；完整改名提交：`89a3992b5f47a165b9506f547181f3bd61823bad`；最终复核包随后单独提交。
> 公开仓库为干净快照；本文件中的旧 commit/tag 引用属于本地完整历史或旧私有仓库，不在公开快照历史中。
> 最终复核：[deliverables/PlantTrace_Final_Review.md](<deliverables/PlantTrace_Final_Review.md>)
> 历史五组复核：[deliverables/PlantTrace_FiveGroup_Review.md](<deliverables/PlantTrace_FiveGroup_Review.md>)；CNC 试点：[deliverables/PlantTrace_CNC_Pilot_Review.md](<deliverables/PlantTrace_CNC_Pilot_Review.md>)
> 领域契约：[docs/planttrace/DOMAIN.md](<docs/planttrace/DOMAIN.md>)；认证/接入：[docs/planttrace/AUTH_INGEST.md](<docs/planttrace/AUTH_INGEST.md>)

## 1. 本轮用户确认的范围

用户确认全部推进：

1. 每类再加 2 台派生设备（共 10 台派生，15 个合成工作空间，180 个合成任务）。
2. 按当前默认值冻结阈值/质量目标/通过线。
3. 全部运行时 `student→asset` 改名。
4. 接入 AI4I 2020 独立公开样本。
5. 先做本地多用户 + 权限 + 会话/审计 + 工厂数据 CSV/JSONL 接入框架。

边界（已执行）：

- 真实工厂数据未提供，**未编造/接入**；AI4I 是公开基准故障事件样本，不是真实工厂数据。
- 未宣称第三方生产认证；本地多用户/权限/审计是本地可交付框架。
- 已按用户审批执行一次 `deepseek-flash` low 单任务强模型基线（1/1，score 1.0，17,901 tokens）；未调用其他网络模型，未做全量网络基线。
- 已推送至公开仓库 `xiyunSacire/PlantTrace` 的 `main`（干净快照，不含旧教育版历史/tag）；完整本地历史与旧私有 `StudyTrace` 仓库另行保留。
- 按“临时产物保留”要求：历史 runs/exports/中间材料归档，不自动清理。

## 2. 最终结果

- 工作空间：**16**（5 个设备组 × 3 台设备 = 15 合成 + AI4I `ai4i_2020`）。
- Registry：6 个 `classes`，16 个 `assets`；5 个主设备模板，11 个派生/公开设备受保护非模板。
- 任务：**192**；ReferenceAgent **192/192** 通过（16 个 Demo 会话 × 12）。
- 校准：**16 × 12 × 4 = 768 个案例符合预期**。
- 自动测试：**29/29 通过**（241.328 秒；离线；含认证 HTTP/RBAC、CSV/JSONL 接入、180+12 任务验收）。
- 本地模型 smoke：`planttrace-qwen35-2b` 在 `cnc_001_weekly_health_diagnosis` 上 **0/1 未通过**（score 0.6111，`validation_failed`，7 项检查失败；prompt 15,973 / completion 1,998 tokens）；ReferenceAgent 1/1 通过。详情见 [PlantTrace_Rename_Local_Model_Test.md](<deliverables/PlantTrace_Rename_Local_Model_Test.md>)。
- 强模型 smoke：`deepseek-flash-low` 在同一任务上 **1/1 通过**（score 1.0，18/18，1 次调用，17,901 tokens，其中 prompt 14,225 / completion 3,676）；未做全量网络基线。详情见 [PlantTrace_Strong_Model_Baseline.md](<deliverables/PlantTrace_Strong_Model_Baseline.md>)。
- 最终导出：**192 Dataset、192 Bench、16 校准报告、16 静态报告**（192/192/16/16）。
- 许可：180 份合成 Dataset/派生数据为 CC0-1.0；12 份 AI4I Dataset 为 CC-BY-4.0；代码 MIT。
- 数值：冻结为第 5 节所列值；`passed = score >= 0.6 × max_score`。
- 运行时改名：已完成（模块 `assets.py`、函数、API `/api/asset*`、registry `assets`、前端内部 key、`ui_asset`）。
- 项目完整改名：本地目录 `PlantTrace`、Python 包/模块/CLI `planttrace`、环境变量前缀 `PLANTRACE_`、认证库 `.planttrace/`、Cookie `planttrace_session`、静态报告全局量 `__PLANTRACE_*` / `PlantTraceCharts` 已完成；不保留旧 `studytrace` 别名。
- 保留：registry `classes` 键、本地完整 Git 历史、旧私有 `StudyTrace` 仓库；公开仓库为 PlantTrace 干净快照。

## 3. 最终 Demo 会话（每个 12/12 通过）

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

校准报告：默认 CNC 为 `exports/calibration/calibration_report.json`；其他为 `calibration_report_<workspace_id>.json`（共 16 份）。

静态报告（16）：`cnc.html`、`cnc_demo_02.html`、`cnc_demo_03.html`、`robot.html`、`robot_demo_02.html`、`robot_demo_03.html`、`compressor.html`、`compressor_demo_02.html`、`compressor_demo_03.html`、`conveyor.html`、`conveyor_demo_02.html`、`conveyor_demo_03.html`、`aoi.html`、`aoi_demo_02.html`、`aoi_demo_03.html`、`ai4i.html`。

## 4. 环境与命令

- 工作目录：`F:\Work Folder\PlantTrace`
- Conda `hbpu-ai`；解释器 `C:\Tools\Anaconda3\envs\hbpu-ai\python.exe`；核心只用标准库。

```powershell
$py = 'C:\Tools\Anaconda3\envs\hbpu-ai\python.exe'
cd 'F:\Work Folder\PlantTrace'

# 生成 15 个合成 + AI4I
& $py tools\build_plant_demo.py
& $py tools\build_ai4i_sample.py

# 29 项测试（约 4 分钟；不含真实模型）
& $py -m unittest discover -s tests -v

# 创建本地管理员（默认 .planttrace/auth.sqlite3；已 gitignore）
& $py -m planttrace user create admin --role admin --display-name "值班管理员"

# UI
& $py -m planttrace ui --host 127.0.0.1 --port 8765
```

- 批量：`run_demo.cmd` / `run_calibrate.cmd` / `run_report.cmd` 均循环 16 个工作空间；`run_tests.cmd`、`run_ui.cmd`。
- 用户：`user create|list|set-role|display-name|reset-password|disable|enable|delete`。
- 审计：`audit --limit 200`。
- 工厂数据接入：`ingest --workspace <id> --kind logs|maintenance --file <path>`；HTTP `POST /api/ingest`。详见 `docs/planttrace/AUTH_INGEST.md`。
- API 登录：`POST /api/auth/login` 返回 `user`、`token`（Bearer）、`expires_at`；Cookie 为 HttpOnly/SameSite=Lax；默认 12 小时。

## 5. 已冻结数值契约

`min_checks_for_risk=8`、`risk_threshold=0.70`、`stable_threshold=0.80`、`health_threshold=0.75`、`health_update_rate=0.25`、`maintenance_window_days=14`、计划 `7` 天/每天 `30` 分钟/每高风险模式至少 `2` 次、质量目标 `0.80/0.85`、focus `3`、`slow_avg_duration_sec=90`、审核节点 `2027-01-15`、`passed = score >= 0.6 × max_score`。

AI4I 使用相同阈值/通过线；其 5 个模式来自 TWF/HDF/PWF/OSF/RNF。样本为全部 348 行故障事件（五列任一为 1），是**故障事件增强样本**，不代表原始数据或真实工厂发生率。

## 6. 多用户与工厂数据接入（已实现范围）

- `viewer`：只读概览/设备画像；`engineer`：查看 + 运行/校准/导出/录入/上传/接入；`admin`：+ 用户管理/审计。
- SQLite 用户库/会话/审计；PBKDF2-HMAC-SHA256 + 随机盐；会话 Cookie 或 Bearer；管理员 CLI/HTTP 用户管理；不可删除/禁用/降级最后一个启用的管理员。
- UI 登录页、用户/角色显示、退出、只读账户隐藏开发者模式；浏览器人工验证通过。
- 用户管理/审计/工厂接入当前无专用 UI 页面（CLI/HTTP 可用）。
- 审计记录：login/logout、用户管理、run/verify/export/calibrate/build/manifest/entry/upload/ingest/assets 等；不记录密码/会话 token。
- 本地框架不包含 SSO/OIDC、企业目录、MFA、多租户、静态数据库加密、审计轮转、渗透测试或第三方认证；不要直接暴露公网。
- 真实工厂数据接入需要数据所有者授权、字段映射和隐私/安全评估；当前没有真实工厂连接器。

## 7. 归档与回退

- 旧教育版本快照 tag：`studytrace-education-snapshot`（commit `8d41610`，本地完整历史/旧私有仓库，不在公开干净快照）；CNC 试点实现 `55ed184`；五组首版 `703b8de`；五组复核包 `fbc2fa0`；本轮扩展核心 `ab4817c`；完整改名 `89a3992`（这些 hash 均属于本地完整历史）。
- 外部归档：`F:\Work Folder\StudyTrace_education_archive_20261222\`；新增 `planttrace_pre_final16_20261222/`（最终扩展前 runs/exports）、`planttrace_pre_rename_20261222/`（改名前的最终 Demo/导出）、`planttrace_pre_rename_build_20261222/`（旧 build/egg-info 缓存）。
- 历史五组样例仍在 `deliverables/planttrace_final_samples/`；新最终样例在 `deliverables/planttrace_final16_samples/`；新截图在 `deliverables/screenshots/final16_*.png`。
- 旧 final review/diffstat 已改名为 `PlantTrace_FiveGroup_Review.md` / `PlantTrace_FiveGroup_DiffStat.txt`。
- 当前五组/AI4I 数据全部在公开快照与本地开发分支中；公开快照已推送，旧私有仓库保留完整历史。

## 8. 已知限制与后续建议

- 生产级认证/真实工厂接入未完成；本框架不能对外宣称已认证或已接真实生产数据。
- 公开数据仅 AI4I 2020 一个独立样本；不是代表性故障率样本，也没有其他公开工业数据。
- 用户界面暂未提供用户管理、审计、工厂接入专用页面；目前通过 CLI/HTTP 管理。
- 派生/公开设备受保护，不可通过 UI 删除；主设备模板仍可克隆新设备。
- 阈值/质量目标冻结；如需调整，需重新生成全部 15+1 工作空间、运行、校准、导出、报告和测试。
- 已完成一次 `deepseek-flash` low 单任务网络 smoke；未做全量网络基线，后续若扩展仍只用该模型做小任务。
- 历史教育/旧公开数据资产保留在 tag 与仓库外归档，不进入当前主版本。
