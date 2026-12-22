# PlantTrace × DataFlow 集成

> 目标：把 PlantTrace 的 `Workspace2Dataset` / `Workspace2Bench` 两个出口以 **DataFlow 算子 + Pipeline** 的形式接入 OpenDCAI DataFlow 生态。
> DataFlow 项目：<https://github.com/OpenDCAI/DataFlow>；文档：<https://opendcai.github.io/DataFlow-Doc/>

## 1. 文件

| 文件 | 作用 |
|---|---|
| `_compat.py` | 可选导入 DataFlow 的 `OperatorABC` / `PipelineABC` / `FileStorage` / `OPERATOR_REGISTRY`；未安装时提供基于 pandas 的兜底 `FileStorage` |
| `operators.py` | 5 个 DataFlow 风格算子（见下表），带 DataFlow 规范要求的 `__init__` / `run(storage, input_key, output_key)` / `static get_desc(lang)` |
| `pipeline_workspace2dataset.py` | `Workspace2DatasetPipeline`：manifest → 任务包 → Agent 运行 → 验证 → Dataset + Bench；也可直接作为脚本运行 |
| `example_input.json` | 最小输入表：一行 `{"workspace_manifest": "workspaces/english_demo/workspace_manifest.json"}` |

## 2. 算子

| 算子 | 输入列（默认） | 输出列（默认） | 说明 |
|---|---|---|---|
| `TaskPackageOperator` | `workspace_manifest` | `task_package` | 调用 `builder.build_from_manifest`，产出 `tasks_dir` / `reference_dir` / `tasks`（task_id 列表） |
| `TaskRunnerOperator` | `task_package` | `run_result` | 对每个任务重置快照、运行 Agent（`reference` 默认；`llm`/`llm_loop` 必须显式 `allow_real=True`）、写 `run_result.runs[]` |
| `VerificationOperator` | `run_result` | `verification` | 对每个 `run_dir` 重新调用 `verify_run`，输出 `verified[]`（passed / score / failed_checks） |
| `Workspace2DatasetOperator` | `run_result`（也接受 `verification`） | `dataset_export` | 只把**通过验证**的运行导出为 Dataset JSONL；失败运行进入 `skipped[]`，不会成为训练数据 |
| `Workspace2BenchOperator` | `run_result` | `bench_export` | 导出**自包含** Bench 目录（`task.json`、`workspace/`、`reference/`、`provenance.json`），可复制到任意位置运行 |

算子遵循 DataFlow 的约定：`run(self, storage, input_*, output_*)` 首参为 storage、其余参数以 `input_` / `output_` 开头、读取 `storage.read("dataframe")`、写回 `storage.write(dataframe)`、返回 `[output_key]`，并提供 `get_desc("zh")` / `get_desc("en")` 描述。安装 DataFlow 时用 `@OPERATOR_REGISTRY.register()` 自动注册。

## 3. 使用

### 3.1 未安装 DataFlow（离线兜底）

```powershell
python integrations/dataflow/pipeline_workspace2dataset.py `
  --input integrations/dataflow/example_input.json `
  --cache .dsh-scripts/dataflow_cache
```

`_compat.py` 会检测 `dataflow` 包；找不到时用 pandas 实现的 `FileStorage` 兜底（支持 `step()` / `read("dataframe")` / `write(dataframe)`，缓存为 jsonl）。本机已验证离线链路可以跑通。

### 3.2 已安装 DataFlow

```powershell
pip install dataflow  # 或按 DataFlow 官方文档安装/克隆仓库
python integrations/dataflow/pipeline_workspace2dataset.py `
  --input integrations/dataflow/example_input.json `
  --cache cache_planttrace
```

安装后同一套算子自动改用 DataFlow 的真实 `OperatorABC` / `PipelineABC` / `FileStorage` / `OPERATOR_REGISTRY`。在 DataFlow 自己的代码中也可以直接引用：

```python
import sys
sys.path.insert(0, r"F:\Work Folder\PlantTrace")
from integrations.dataflow.pipeline_workspace2dataset import Workspace2DatasetPipeline

pipeline = Workspace2DatasetPipeline(
    first_entry_file_name="example_input.json",
    cache_path="./cache_planttrace",
    agent="reference",
)
pipeline.forward()
```

如果 DataFlow 的存储/注册行为随版本变化，只需调整 `_compat.py` 的导入与 `FileStorage` 兜底，算子逻辑无需改。

### 3.3 输入表扩展

输入 JSON/JSONL 每行一个工作空间：

```json
[
  {"workspace_manifest": "workspaces/english_demo/workspace_manifest.json"},
  {"workspace_manifest": "workspaces/oulad_ddd_2013b/workspace_manifest.json"}
]
```

`TaskPackageOperator` 会按 manifest 的 `tasks` 构建；OULAD 工作空间需要显式给出自己的输出目录（避免覆盖英语 Demo 的全局 `tasks/` / `reference/`）：

```powershell
python integrations/dataflow/pipeline_workspace2dataset.py `
  --input <your_input.json> `
  --cache .dsh-scripts/dataflow_cache_oulad `
  --tasks-dir workspaces/oulad_ddd_2013b/tasks `
  --reference-dir workspaces/oulad_ddd_2013b/reference
```

## 4. 与 PlantTrace CLI 的关系

- `python -m planttrace build` = `TaskPackageOperator` 的等价命令
- `python -m planttrace run` = `TaskRunnerOperator` 的单任务等价命令
- `python -m planttrace verify` = `VerificationOperator`
- `python -m planttrace export --format dataset|bench` = `Workspace2DatasetOperator` / `Workspace2BenchOperator`
- `python -m planttrace baseline` = 多 profile 运行 + 失败分类，不属于本 Pipeline 的五步链路，但结果可作为 Pipeline 的 `run_result` 输入进一步导出

## 5. 测试与限制

- 测试：`tests/test_dataflow_integration.py`（不依赖 DataFlow 安装，用兜底 FileStorage 跑通完整 5 步 Pipeline，使用临时目录与 2 个任务）。
- 本机没有安装 OpenDCAI DataFlow（也没有在未授权的情况下安装）；真实 DataFlow 的兼容性按官方框架文档的接口约定实现，若某版本接口差异需要微调 `_compat.py`。
- 兜底 `FileStorage` 只用 pandas，**不要**把它当作 DataFlow 的替代品；它的作用是让没有 DataFlow 的环境也能验证算子与流水线逻辑。
- 输入表里的 `workspace_manifest` 是相对项目根或当前目录的路径；如需在其他目录运行，请传绝对路径。
