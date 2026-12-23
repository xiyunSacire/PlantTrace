# PlantTrace 基线记录（16 工作空间最终版本）

## 1. 规则

- 网络模型只允许 `deepseek-flash` 低思考模式（`reasoning_effort=low`）；不测试其他网络模型。真实调用仍需用户明确审批。
- 自动化测试、Demo、校准和报告使用 ReferenceAgent，不调用网络模型。
- 已按用户审批执行一次网络模型单任务 smoke：`deepseek-flash` low；未执行 `llm_loop`，未做 192 任务全量网络基线。
- 本地 Ollama 模型已获授权并用于单任务 smoke（见第 3 节）；不访问外部网络。

## 2. 最终离线结果

| 项目 | 结果 | 产物 |
|---|---|---|
| Registry | 6 个 classes、16 个 assets、16 个工作空间 | `workspaces/registry.json` |
| Manifest | 16/16 校验通过 | `workspaces/*/workspace_manifest.json` |
| ReferenceAgent | **192/192 通过**（16 会话 × 12） | `runs/demo_*` |
| 四类评分校准 | **16 × 12 × 4 = 768 个案例符合预期** | `exports/calibration/calibration_report*.json`（16 份） |
| 自动测试 | **29/29 通过，241.328 秒**（离线） | `tests/` |
| Dataset/Bench | 各 **192** 份 | `exports/dataset/`、`exports/bench/` |
| 静态报告 | **16** 份 | `exports/report/*.html` |
| 许可 | 合成 180 份 CC0-1.0；AI4I 12 份 CC-BY-4.0 | Dataset 元数据 / provenance |
| 本地模型 smoke | `planttrace-qwen35-2b` 0/1（score 0.6111，`validation_failed`）；ReferenceAgent 1/1 | `runs/baseline_20261222_122538/` |
| 强模型 smoke | `deepseek-flash-low` 1/1（score 1.0，18/18，17,901 tokens）；ReferenceAgent 1/1 | `runs/baseline_20261223_004439/` |

本地模型测试（`ollama-qwen35-2b` → `planttrace-qwen35-2b`，qwen3.5:2b，thinking 关闭）在 `cnc_001_weekly_health_diagnosis` 上输出合法 JSON，但计数/风险排序错误，7 项检查失败；ReferenceAgent 通过。详情与差异见 [PlantTrace_Rename_Local_Model_Test.md](<deliverables/PlantTrace_Rename_Local_Model_Test.md>)。

强模型单任务测试：`deepseek-flash-low` 在同一个任务上通过 18/18，score 1.0，1 次 LLM 调用，prompt 14,225 + completion 3,676（其中 reasoning 1,707），总 17,901 tokens，约 17.16 秒。它说明任务可解且验证器有区分度；单任务结果不代表全量网络基线。详情见 [PlantTrace_Strong_Model_Baseline.md](<deliverables/PlantTrace_Strong_Model_Baseline.md>)。

最终 Demo 会话完整表见 [HANDOVER_PLANTTRACE.md](<HANDOVER_PLANTTRACE.md>) 第 3 节。关键会话示例：

- CNC 主设备：`demo_cnc_demo_20261222_123024`
- CNC 派生 02：`demo_cnc_demo_02_20261222_123027`
- AI4I：`demo_ai4i_2020_20261222_123119`

## 3. 测试覆盖

- 15 个合成工作空间 manifest/8 模式/48 点检项/96 日志/15 保养/2 报告/12 incoming；180 任务 ReferenceAgent；15 工作空间四类校准；180 Dataset/Bench；15 静态报告；派生设备独立种子/保养日期/健康基线/日志差异。
- AI4I 独立工作空间：5 模式、5 点检项、1,740 日志、10 保养、348 行故障事件增强样本、CC-BY-4.0；12 任务 ReferenceAgent/四类校准/12 Dataset/Bench/静态报告。
- 认证：用户创建/认证、PBKDF2 字段不暴露、角色校验、最后管理员保护、会话创建/撤销、密码重置撤销会话、审计、HTTP 登录/RBAC/Bearer/登出。
- 工厂接入：CSV logs、JSONL logs、JSONL maintenance、asset 校验、非法记录拒绝、source=WO-FACTORY 前缀。
- 旧字段禁用扫描仍然检查 `student_id` 等历史名称；旧字段不会进入新产物。

## 4. 冻结数值与数据规模

- 数值阈值/质量目标/通过线已按 2026-12-22 用户确认冻结，值见 [docs/planttrace/DOMAIN.md](<docs/planttrace/DOMAIN.md>) 第 6 节。
- 合成 15 工作空间：按工作空间累计 120 模式节点、720 点检项、1,440 日志、225 保养、30 报告、180 incoming、180 任务。
- AI4I：5 模式、5 点检项、1,740 日志、10 保养、2 报告、12 incoming、12 任务。
- 合计 16 工作空间、125 模式节点、725 点检项、3,180 日志、235 保养、32 报告、192 incoming、192 任务。

## 5. Profile 与命令

- 网络 profile 配置：`configs/llm_profiles.json`，唯一网络 profile 为 `deepseek-flash-low`；只保存环境变量名，不保存 API Key。
- 离线/重建/测试/认证/接入命令见 [HANDOVER_PLANTTRACE.md](<HANDOVER_PLANTTRACE.md>) 和 [AUTH_INGEST.md](<docs/planttrace/AUTH_INGEST.md>)。

## 6. 失败分类（保留口径）

`planttrace/failures.py` 和 `planttrace/baseline.py` 保留：

- `passed`：隐藏检查全部通过；
- `material_missing`：运行前材料/上下文缺失；
- `environment_error`：配置、环境、评分或 harness 故障；
- `agent_execution_error`：Agent 执行阶段的鉴权、超时、解析、截断等错误；
- `validation_failed`：写出输出但隐藏检查未全部通过。

## 7. 历史说明

- 旧版历史网络基线、本地模型基线、失败案例复核数据与旧公开数据集派生样本已归档到 `studytrace-education-snapshot` tag 与外部归档；当前分支不使用。
- CNC 试点、五组首版与当前扩展的复核材料分别保留，见 `deliverables/`。
- 当前没有 PlantTrace 失败案例复核数据。
