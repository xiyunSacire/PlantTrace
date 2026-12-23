# PlantTrace 多模型基线

- 会话：`baseline_20261223_004439`
- 生成时间：2026-12-23T00:44:57+00:00
- 任务数：1；运行数：2
- 失败分类：材料缺失 / 环境或评分故障 / Agent 执行错误 / Agent 输出未通过验证 / 通过

## 通过率与 token 消耗

| profile | model | passed / total | pass_rate | llm_calls | prompt_tokens | completion_tokens | reasoning_tokens | avg_duration_s |
|---|---|---|---:|---:|---:|---:|---:|---:|
| reference | ReferenceAgent | 1 / 1 | 100.0% | 0 | 0 | 0 | 0 | 0.29 |
| deepseek-flash-low | deepseek-flash | 1 / 1 | 100.0% | 1 | 14225 | 3676 | 1707 | 17.16 |

## 失败分类统计

| profile | category | count |
|---|---|---:|
| reference | 通过 | 1 |
| deepseek-flash-low | 通过 | 1 |

说明：`通过` 也计入统计；`材料缺失` 在运行前预检；`环境或评分故障` 包含配置缺失、IO 或 harness 异常。

## 每个任务结果

| task | title | reference | deepseek-flash-low |
|---|---|---|---|
| cnc_001_weekly_health_diagnosis | 周度设备健康诊断 | PASS (1.0) | PASS (1.0) |

## 失败明细

无失败记录。
