# PlantTrace 完整改名与本地模型测试记录

日期：2026-12-22
本地开发分支：`feature/planttrace`；公开仓库 `main` 为当前 PlantTrace 干净快照（已推送至 `xiyunSacire/PlantTrace`）。

## 1. 改名

本地项目已从 `StudyTrace` 完整改名为 `PlantTrace`，当前路径：`F:\Work Folder\PlantTrace`。

改名范围：

- 目录：`F:\Work Folder\StudyTrace` → `F:\Work Folder\PlantTrace`。
- Python 包/模块：`studytrace` → `planttrace`；`pyproject.toml` 项目名、构建入口与 packages。
- CLI/模块调用：`python -m studytrace` → `python -m planttrace`；console script 改为 `planttrace`。
- 导入/测试/工具/集成：`from studytrace...` → `from planttrace...`。
- 环境变量前缀：`STUDYTRACE_*` → `PLANTRACE_*`（包括 `PLANTRACE_AUTH_DB`、`PLANTRACE_USER_PASSWORD`、`PLANTRACE_LLM_API_KEY` 等）。
- 认证库：`.studytrace/` → `.planttrace/`；Cookie：`studytrace_session` → `planttrace_session`。
- 静态报告全局量：`__STUDYTRACE_*` → `__PLANTRACE_*`；`StudyTraceCharts` → `PlantTraceCharts`。
- 本地 Ollama 派生模型名：`planttrace-qwen35-2b`（profile 文件与 Modelfile 注释已更新；旧模型保留未删除）。
- 文档/脚本/CI/测试和本地产物均按新名称调用。

不保留 `studytrace` 兼容别名；本地项目名与包/命令统一为 PlantTrace/planttrace。

保留项：

- 本地完整 Git 历史、分支 `feature/planttrace`、旧提交/tag `studytrace-education-snapshot`（不在公开干净快照中；旧私有仓库保留完整历史）。
- 仓库外历史归档目录 `F:\Work Folder\StudyTrace_education_archive_20261222\`。
- 公开远端已迁移到 `xiyunSacire/PlantTrace`；旧私有 `StudyTrace` 仓库保留完整历史。公开仓库只含当前干净快照，不含旧教育版提交/tag。
- 历史复核文档和旧样例中的旧名称（作为历史材料）。

改名后本地测试：**29/29 通过，241.328 秒**（离线；含认证 HTTP/RBAC、CSV/JSONL 接入、180+12 任务验收）。

本地 `planttrace` 可编辑包装入环境 `hbpu-ai`；`python -m planttrace --help` 可用。`C:\Tools\Anaconda3\envs\hbpu-ai\Scripts` 不在当前 PATH 时，使用 `python -m planttrace` 或完整脚本路径。

## 2. 本地模型测试

目的：改名后用本地 Ollama 小模型跑一个代表任务，检查流程与输出质量；不调用任何网络模型。

命令：

```powershell
python -m planttrace baseline --profiles configs\ollama_profiles.json --tasks cnc_001_weekly_health_diagnosis --allow-real
```

本地 profile：`ollama-qwen35-2b` → `planttrace-qwen35-2b`（qwen3.5:2b 派生，16k context，thinking 关闭，base_url `http://127.0.0.1:11434/v1`）。

### 结果

| profile | model | 结果 | score | LLM 调用 | prompt tokens | completion tokens | 耗时 |
|---|---|---|---:|---:|---:|---:|---:|
| `reference` | ReferenceAgent | 1/1 通过 | 1.0 | 0 | 0 | 0 | 0.12s |
| `ollama-qwen35-2b` | `planttrace-qwen35-2b` | **0/1 未通过**（`validation_failed`） | **0.6111** | 1 | 15,973 | 1,998 | 38.29s |

会话：`runs/baseline_20261222_122538/`
基线报告：`exports/baselines/baseline_20261222_122538/baseline.md`
模型原始输出：`runs/baseline_20261222_122538/ollama-qwen35-2b/cnc_001_weekly_health_diagnosis/llm_raw/001_cnc_001_weekly_health_diagnosis.txt`
最终输出：`runs/baseline_20261222_122538/ollama-qwen35-2b/cnc_001_weekly_health_diagnosis/workspace/outputs/weekly_health_diagnosis.json`

### 具体差异

模型能输出合法 JSON，`task_id`、`asset_id`、`asset_type`、`period`、`summary` 等字段齐全，也能写出可读的中文分析与建议；但统计/排序错误导致验证失败：

- `total_checks`: 模型 106，期望 96。
- `total_passed`: 模型 68，期望 63。
- `overall_pass_rate`: 模型 0.6415，期望 0.6562。
- 各模式 checks 计数错误：例如主轴振动 10（期望 12）、刀具磨损 6（期望 12）、伺服报警 8（期望 12）、程序传输 5（期望 12）。
- 高风险模式错误：模型 `[主轴振动, 导轨润滑, 伺服报警, 程序传输]`；期望 `[主轴振动, 刀具磨损, 导轨润滑, 伺服报警]`（漏了刀具磨损，多了程序传输）。
- 稳定模式错误：模型 4 个，期望仅 `[防护门联锁]`。
- 7 项检查失败：total_checks、total_passed、overall_pass_rate、mode_stats match、high_risk_modes match expected order、stable_modes match expected order、recommendations cover high_risk skills。

### 效果判断

- 流程通：本地 OpenAI 兼容接口、profile、ReferenceAgent 对照、验证器、基线报告都正常。
- 格式通：2B 模型可以给出结构完整、语义像样的 JSON。
- 精度不够：任务核心是对 96 条点检日志/多个模式做精确聚合和规则排序；`qwen35-2b` 在 15k+ prompt 下明显数错，不能作为可靠求解基线。
- 这条单任务 smoke 说明了 PlantTrace 任务的区分度：如果只看可读性，模型“像在做”；但验证器会按精确规则拒绝。ReferenceAgent 仍 1/1 通过。

## 3. 后续建议

- 如需更强本地效果，可再试 `gemma4:e4b`（9.6GB）；但会新增耗时，本轮未测。
- 后续已按用户审批完成一次网络强模型对照：`deepseek-flash-low` 在 `cnc_001_weekly_health_diagnosis` 上通过（1.0，18/18，17,901 tokens）；详见 [PlantTrace_Strong_Model_Baseline.md](<PlantTrace_Strong_Model_Baseline.md>)。
- 不把旧 `studytrace` 模型删除，避免破坏已有本地环境；新 profile 使用 `planttrace-qwen35-2b`。
