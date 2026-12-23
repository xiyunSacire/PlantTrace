# PlantTrace 强模型单任务基线

日期：2026-12-23  
模型规则：唯一允许的网络模型 `deepseek-flash`，低思考模式（`reasoning_effort=low`）  
任务：`cnc_001_weekly_health_diagnosis`（CNC 主设备周度设备健康诊断；与本地 qwen35-2b smoke 同一任务）

## 结果

| profile | model | 结果 | score | 检查 | LLM 调用 | prompt | completion | reasoning | 耗时 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `reference` | ReferenceAgent | 通过 | 1.0 | 18/18 | 0 | 0 | 0 | 0 | 0.29s |
| `deepseek-flash-low` | `deepseek-flash` | **通过** | **1.0** | **18/18** | 1 | 14,225 | 3,676 | 1,707 | 17.16s |

总 token：**17,901**（14,225 prompt + 3,676 completion；其中 reasoning 1,707）。

## 对比

- 本地 `planttrace-qwen35-2b`（qwen3.5:2b，thinking 关闭）：同一任务 **0/1 通过**，score **0.6111**，7 项验证失败（总计/分模式计数、风险排序等）。
- `deepseek-flash-low`：同一任务 **1/1 通过**，score 1.0，18/18。
- ReferenceAgent 对照：通过（1.0）。

这说明该任务对强模型是可解的，同时验证器能拒绝小模型“格式完整但统计/排序错误”的输出。单任务 smoke 不能替代 192 任务全量网络评估。

## 执行与开销控制

命令：

```powershell
python -m planttrace baseline --profiles configs\llm_profiles.json `
  --tasks cnc_001_weekly_health_diagnosis --allow-real
```

- 只调用 `deepseek-flash-low` 一次；无重试、无工具循环、无其他网络模型、无 192 任务全量基线。
- 使用本地已配置的 API Key；不把 Key 写入仓库。
- 本地 ReferenceAgent 对照不消耗网络 token。
- 本次在进程内完成环境变量映射，不修改系统环境变量或密钥文件。

## 产物

- 会话：`runs/baseline_20261223_004439/`
- 基线报告：`exports/baselines/baseline_20261223_004439/baseline.md`
- 强模型验证：`runs/baseline_20261223_004439/deepseek-flash-low/cnc_001_weekly_health_diagnosis/verification.json`
- 本地模型记录：`deliverables/PlantTrace_Rename_Local_Model_Test.md`

公开仓库内可核查副本（`deliverables/planttrace_strong_model_baseline/`）：

- [baseline.md](<planttrace_strong_model_baseline/baseline.md>)
- [summary.json](<planttrace_strong_model_baseline/summary.json>)
- [verification.json](<planttrace_strong_model_baseline/verification.json>)
- [weekly_health_diagnosis.json](<planttrace_strong_model_baseline/weekly_health_diagnosis.json>)

## 解释

强模型通过不代表任务没有价值：它验证了任务标准可被可靠求解，同时本地 2B 模型的失败说明该任务确实需要精确的日志聚合、阈值判断、排序和证据核对。后续若扩大网络评估，应仅使用 `deepseek-flash` low，并控制为逐任务、小批量执行。
