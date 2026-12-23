# PlantTrace · 设备健康推理数据工作台（5 组 × 3 设备 + AI4I 2020）

> GitHub：<https://github.com/xiyunSacire/PlantTrace>（公开仓库为当前 PlantTrace 干净快照；完整本地历史与旧私有 `StudyTrace` 仓库另行保留）
> CI：[![CI](https://github.com/xiyunSacire/PlantTrace/actions/workflows/ci.yml/badge.svg)](https://github.com/xiyunSacire/PlantTrace/actions/workflows/ci.yml)
>
> 面向“魔搭 AI 公开赛 2027 · 课题 8.1：构建 Agent 长程推理数据的开源工具”的 **PlantTrace** 可运行示例。
> 产品名、Python 包、模块和命令均为 **PlantTrace** / `planttrace`。
> 当前版本：**5 个设备组 × 3 台设备（主设备 + 2 台派生设备）= 15 个合成工作空间**，另加 **AI4I 2020 独立公开样本 1 个**；合计 **16 个工作空间、192 个任务**。

> 关键功能说明（Word）：[deliverables/PlantTrace_Key_Features.docx](<deliverables/PlantTrace_Key_Features.docx>)
> 最终复核：[deliverables/PlantTrace_Final_Review.md](<deliverables/PlantTrace_Final_Review.md>)；改名与本地模型测试：[deliverables/PlantTrace_Rename_Local_Model_Test.md](<deliverables/PlantTrace_Rename_Local_Model_Test.md>)；强模型基线：[deliverables/PlantTrace_Strong_Model_Baseline.md](<deliverables/PlantTrace_Strong_Model_Baseline.md>)；交接：[HANDOVER_PLANTTRACE.md](<HANDOVER_PLANTTRACE.md>)；领域契约：[docs/planttrace/DOMAIN.md](<docs/planttrace/DOMAIN.md>)；认证/接入：[docs/planttrace/AUTH_INGEST.md](<docs/planttrace/AUTH_INGEST.md>)；界面：[UI_PLAN.md](<UI_PLAN.md>)；许可：[DATA_LICENSES.md](<DATA_LICENSES.md>)；基线：[BASELINES.md](<BASELINES.md>)。

## 0. 评委快速导读

**PlantTrace 是什么**：一个面向离散制造业、用来构建和校验“Agent 长程推理数据”的开源数据工作台。它不是只放一份静态数据，而是提供完整的可复核链路：Workspace 快照 → 任务与隐藏参考 → 参考/模型运行轨迹 → 验证器 → 四类评分校准 → 可追溯 Dataset/Bench → 静态报告。

**为什么有意义**：设备健康分析需要跨天读取故障模式图、点检项、日志、保养历史、旧报告和待质检原始日志，再做统计、排序、覆盖判断、时间计算和证据核对。PlantTrace 把这些长程步骤固化为 12 个任务族，并用隐藏参考和四类校准防止“看起来合理但数字不对”的输出蒙混过关。

**当前可演示规模**：

- 5 个设备组 × 3 台设备（15 个合成工作空间）+ 1 个 AI4I 2020 独立公开样本工作空间；
- 16 个工作空间、192 个任务、192 份 Dataset、192 个 Bench、16 份校准报告、16 份静态报告；
- 29 项离线测试；ReferenceAgent 192/192 通过；四类校准 768 个案例全部符合预期；
- 全部核心代码只用 Python 标准库，数据生成器确定性可重建。

**可验证性证据**：在 `cnc_001_weekly_health_diagnosis` 上，ReferenceAgent 通过（1.0）；本地小模型 `planttrace-qwen35-2b` 输出格式完整但精确统计/排序错误（score 0.6111，7 项检查失败）；按规则的强模型 `deepseek-flash-low` 通过（1.0，18/18，1 次调用，17,901 tokens）。这说明任务可解、验证器能拒绝“写得像但算错”的输出，也说明 2B 本地模型还不足以可靠完成长程精确推理任务。自动化测试和 Demo 不调用网络模型；强模型仅做此一次单任务 smoke。

**开源与边界**：代码 MIT；15 个合成工作空间 CC0-1.0；AI4I 2020 为 CC BY 4.0。当前定位是申请/演示阶段的可复用开源工具，不是真实生产系统：不接真实工厂数据，不做第三方生产认证，不声称已多租户/SSO 生产部署。后续可通过工厂数据接入框架和身份/部署硬化继续完善。

**推荐审阅顺序**：这份 Word 版 [关键功能说明](<deliverables/PlantTrace_Key_Features.docx>) → README（本页）→ [最终复核说明](<deliverables/PlantTrace_Final_Review.md>) → [改名与本地模型测试](<deliverables/PlantTrace_Rename_Local_Model_Test.md>) → `python -m planttrace demo` / `run_demo.cmd` → [领域契约](<docs/planttrace/DOMAIN.md>)。最小可运行路径见“快速开始”。

## 1. 当前版本

- **五个设备组**：CNC 加工中心、工业机器人、空压机、自动化输送线、AOI 视觉检测。
- **每组 3 台设备**：
  - 主设备：`cnc_demo` / `robot_demo` / `compressor_demo` / `conveyor_demo` / `aoi_demo`；
  - 派生 02/03：`cnc_demo_02`、`cnc_demo_03` 等，设备 ID 为 `CNC-02`、`CNC-03` 等。
  - 派生设备使用独立随机种子、保养日期偏移、初始健康指数偏移和建议保养分钟差异。
- **AI4I 2020 独立工作空间**：`ai4i_2020`，UCI dataset 601，CC BY 4.0；使用 348 行故障事件增强样本，5 个模式、1,740 条日志；不替代五组设备数据。
- **12 个任务族**（名称冻结）：周度设备健康诊断、风险覆盖缺口、每日设备健康画像更新、保养与点检计划、原始运行日志质检、设备报告版本追溯、审核/保养倒计时、值班经理摘要、检修工时审计、报告事实核对、质量目标差距、故障处置路径。
- **每组/工作空间 12 个任务**：192 个任务；192 份 Dataset、192 个 Bench、16 份校准报告、16 份静态报告。
- **自动测试**：29 项离线测试（五组×3 设备、AI4I、校准、导出、静态报告、认证/RBAC、工厂数据接入等）。
- **多用户**：本地 SQLite 账户、`viewer` / `engineer` / `admin` 角色、登录会话、用户管理 CLI/API、审计日志；Web UI 登录界面和只读账户限制。
- **工厂数据接入**：CSV/JSONL 接入接口（CLI `ingest` + `POST /api/ingest`），标准 logs/maintenance 字段与校验；不包含真实工厂连接器。
- **数值已冻结**：`min_checks_for_risk=8`、risk 0.70、stable 0.80、health 0.75、update 0.25、window 14、7 天/30 分钟/coverage 2、目标 80%/85%/focus 3、审核节点 2027-01-15、`passed = score >= 60% × max_score`。
- **离线优先**：Demo、测试、校准均使用 ReferenceAgent，不调用网络模型。网络模型规则为只允许 `deepseek-flash` low；已按用户审批完成一次单任务强模型 smoke（不是全量基线）。

## 2. 快速开始

环境：Conda `hbpu-ai`，解释器 `C:\Tools\Anaconda3\envs\hbpu-ai\python.exe`；核心仅标准库（Python 3.10+）。

```powershell
cd 'F:\Work Folder\PlantTrace'
$py = 'C:\Tools\Anaconda3\envs\hbpu-ai\python.exe'

# 生成 15 个合成工作空间 + AI4I 独立工作空间
& $py tools\build_plant_demo.py
& $py tools\build_ai4i_sample.py

# 29 项离线测试
& $py -m unittest discover -s tests -v

# 创建本地管理员（交互输入密码；也可设 PLANTRACE_USER_PASSWORD）
& $py -m planttrace user create admin --role admin --display-name "值班管理员"

# 启动本地 UI（登录后使用）
& $py -m planttrace ui --host 127.0.0.1 --port 8765
```

批量脚本：

- `run_demo.cmd`：16 个工作空间分别运行 12 任务（ReferenceAgent）。
- `run_calibrate.cmd`：16 个工作空间分别四类校准。
- `run_report.cmd`：16 份静态报告（主设备沿用 `cnc.html`、`robot.html` 等，派生/AI4I 用 workspace 名）。
- `run_tests.cmd` / `run_ui.cmd`。

`python -m planttrace demo` 默认只跑 `cnc_demo`；其他使用 `--workspace <id>`。CLI 用户管理：`user create|list|set-role|display-name|reset-password|disable|enable|delete`；用户库默认 `.planttrace/auth.sqlite3`（gitignore）。

### 用户角色

| 角色 | 能力 |
|---|---|
| `viewer` | 只读查看概览/设备画像；不能运行、录入、上传、接入或管理用户 |
| `engineer` | 查看、运行 ReferenceAgent、校准、导出、录入、上传、数据接入 |
| `admin` | 工程师能力 + 用户管理 + 审计查看 |

### 工厂数据接入示例

```powershell
# 标准 logs CSV: date,failure_mode_id,check_id,passed,duration_sec [,shift,attempt]
& $py -m planttrace ingest --workspace cnc_demo_02 --kind logs --file factory_logs.csv
# maintenance CSV: date,failure_mode_id,action,duration_min [,note]
& $py -m planttrace ingest --workspace cnc_demo_02 --kind maintenance --file factory_maintenance.csv
```

HTTP `POST /api/ingest`（需 engineer/admin，支持 Cookie 或 Bearer token）接受 `workspace`、`kind`、`format`、`content` 或 `records`；详见 DOMAIN 第 10 节。它不会连接真实工厂，真实数据仍需授权提供。

## 3. 工作空间

| 组 | 主设备 | 派生设备 02 | 派生设备 03 | 模板 |
|---|---|---|---|---|
| CNC | `cnc_demo` | `cnc_demo_02` | `cnc_demo_03` | 仅主设备 |
| 工业机器人 | `robot_demo` | `robot_demo_02` | `robot_demo_03` | 仅主设备 |
| 空压机 | `compressor_demo` | `compressor_demo_02` | `compressor_demo_03` | 仅主设备 |
| 输送线 | `conveyor_demo` | `conveyor_demo_02` | `conveyor_demo_03` | 仅主设备 |
| AOI | `aoi_demo` | `aoi_demo_02` | `aoi_demo_03` | 仅主设备 |
| AI4I 公开样本 | `ai4i_2020` | — | — | 否（受保护） |

- `workspaces/registry.json`：`default_workspace = cnc_demo`，6 个 `classes`，16 个 `assets`。
- 主设备注册为模板；派生设备与 AI4I 受保护但非模板；通过设备管理创建的新设备才可通过界面删除。
- 任务 ID：主设备 `<group>_001_*`；派生 `<workspace_id>_001_*`；AI4I `ai4i_001_*`。

## 4. 目录结构

```text
workspaces/
  registry.json
  cnc_demo/ ... cnc_demo_03/
  robot_demo/ ... robot_demo_03/
  compressor_demo/ ... compressor_demo_03/
  conveyor_demo/ ... conveyor_demo_03/
  aoi_demo/ ... aoi_demo_03/
  ai4i_2020/
    raw/ai4i2020.csv              # UCI 原始公开数据；raw/SOURCE.md
    raw/SOURCE.md
    snapshot/...
    tasks/ ... reference/ ...
tasks/ reference/                  # CNC 主设备任务/参考（默认工作空间）
planttrace/
  assets.py                        # 设备/工作空间管理（原 studytrace.students 模块已改名）
  auth.py                          # 本地账户、角色、会话、审计
  ingest.py                        # 工厂 CSV/JSONL 接入
  server.py ... viewmodel.py ...
  web/ ...
tools/build_plant_demo.py          # 15 个合成工作空间生成器
tools/build_ai4i_sample.py         # AI4I 2020 独立工作空间生成器
tests/                             # 29 项测试
docs/planttrace/DOMAIN.md
.planttrace/                       # 本地认证库（gitignore）
runs/ exports/                     # 生成物（gitignore）
```

## 5. 任务与数据契约

12 个任务族、输出文件名、字段契约、5 组故障模式、AI4I 映射、派生规则和冻结阈值见 [docs/planttrace/DOMAIN.md](<docs/planttrace/DOMAIN.md>)。

- 合成设备每工作空间：8 个故障模式、48 个点检项、96 条日志、15 条保养记录、2 版报告、12 条待质检原始日志。
- AI4I 工作空间：5 个模式、5 个点检项、1,740 条日志、10 条保养记录、2 版报告、12 条待质检日志；故障标签来自公开数据，其余为明确标注的合成任务覆盖层。
- AI4I 选择方法：所有五个模式列任一为 1 的 348 行；**故障事件增强样本**，不代表原始数据或真实工厂的正常故障率。

## 6. 界面与认证

- Web UI 启动后先登录；登录界面支持 `/api/auth/login`、`/api/auth/logout`、`/api/auth/me`、`/api/auth/status`。
- 顶部显示当前用户/角色与退出按钮；只读用户不显示开发者模式；工程师/管理员保留开发者工作台。
- 设备组/设备/工作空间选择器展示 16 个工作空间。
- 支持任务运行/验证/导出、运行记录、评分校准、数据与导出、运行记录录入、设备管理、设置。
- 静态报告是可离线打开的单文件；不使用登录，也不包含真实模型调用。

## 7. 测试与 CI

- 29 项测试：五组×3 设备 manifest/参考/校准/导出/静态报告，AI4I manifest/参考/校准/导出/静态报告，认证/HTTP RBAC/Bearer/登出，CSV/JSONL 接入与非法记录拒绝，旧字段禁用扫描。
- CI：Windows 之外在 Python 3.10/3.11/3.12 重建 15 合成 + AI4I，运行测试，16 工作空间 Demo/校准/报告，检查 192/192/16/16。
- 当前测试/最终产物结果见复核文档和 BASELINES。

## 8. 许可、来源与边界

- 代码：MIT（[LICENSE](<LICENSE>)）。
- 15 个合成工作空间：CC0-1.0；全部由标准库确定性生成，无真实企业/员工/生产数据。
- AI4I 2020：CC BY 4.0，引用 DOI 10.24432/C5HS5C；原始 CSV 与 `raw/SOURCE.md` 一并保留。AI4I 本身是合成工业基准数据；故障事件增强样本不代表真实发生率。
- 未接入真实工厂数据/接口，未做第三方生产认证、SSO、企业目录、多租户或正式渗透测试；本地多用户/权限/审计只是可交付框架，不宣传为已认证。
- 自动化测试与 Demo 不调用网络模型；已按用户审批执行一次 `deepseek-flash` low 单任务基线（17,901 tokens），未做 192 任务全量网络基线，也未调用其他网络模型。
- 已推送到公开仓库 `xiyunSacire/PlantTrace`；公开仓库为当前干净快照，完整开发历史和旧私有 `StudyTrace` 仓库另行保留。
- 历史五组复核：[deliverables/PlantTrace_FiveGroup_Review.md](<deliverables/PlantTrace_FiveGroup_Review.md>)；历史 CNC 试点复核：[deliverables/PlantTrace_CNC_Pilot_Review.md](<deliverables/PlantTrace_CNC_Pilot_Review.md>)；历史材料保留在仓库。
