"""PlantTrace operators for the OpenDCAI DataFlow ecosystem.

Conventions follow DataFlow operator style:

* ``run(self, storage, input_*, output_*)`` — the first parameter is ``storage``,
  every other parameter name is prefixed with ``input_`` / ``output_``;
* operators read ``storage.read("dataframe")`` (pandas DataFrame), add one
  output column and write it back with ``storage.write(dataframe)``;
* operators return ``[output_key]``;
* each operator provides a static ``get_desc(lang)`` description.

The module works with or without DataFlow installed (see ``_compat.py``).
"""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from planttrace.builder import build_from_manifest
from planttrace.core import run_task
from planttrace.export import export_bench, export_dataset
from planttrace.utils import PROJECT_ROOT, read_json, runs_root
from planttrace.verify import verify_run

from ._compat import DATAFLOW_AVAILABLE, OPERATOR_REGISTRY, OperatorABC, DataFlowStorage


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    if path.is_absolute():
        return path.resolve()
    cwd_path = (Path.cwd() / path)
    if cwd_path.exists():
        return cwd_path.resolve()
    return (PROJECT_ROOT / path).resolve()


def _as_dict(value: Any) -> dict[str, Any] | None:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip().startswith("{"):
        try:
            data = json.loads(value)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None
    return None


def _read(storage: DataFlowStorage) -> tuple[Any, list[dict[str, Any]]]:
    dataframe = storage.read("dataframe")
    return dataframe, dataframe.to_dict(orient="records")


def _write(storage: DataFlowStorage, dataframe: Any, output_key: str, values: list[Any]) -> list[str]:
    dataframe[output_key] = values
    storage.write(dataframe)
    return [output_key]


@OPERATOR_REGISTRY.register()
class TaskPackageOperator(OperatorABC):
    """workspace_manifest path -> built task package (tasks_dir / reference_dir / task ids)."""

    def __init__(self, tasks_dir: str | None = None, reference_dir: str | None = None) -> None:
        self.tasks_dir = tasks_dir
        self.reference_dir = reference_dir

    @staticmethod
    def get_desc(lang: str = "zh"):
        if lang == "zh":
            return (
                "把 workspace_manifest.json 构建为任务包与隐藏参考答案（调用 PlantTrace builder）。\n"
                "输入参数：\n- input_key：包含 manifest 路径的字段名，默认 workspace_manifest\n"
                "输出参数：\n- output_key：任务包对象字段名，默认 task_package；包含 ok、workspace_id、"
                "tasks_dir、reference_dir、tasks（task_id 列表）、task_count\n"
                "构造参数：tasks_dir、reference_dir 可指定输出目录，默认 PlantTrace 的全局 tasks/reference\n"
                "返回：[output_key]"
            )
        return (
            "Build PlantTrace task packages + hidden references from a workspace manifest path.\n"
            "Inputs: input_key (manifest path column, default workspace_manifest).\n"
            "Outputs: output_key (default task_package) with ok, workspace_id, tasks_dir, reference_dir, tasks, task_count.\n"
            "Returns: [output_key]"
        )

    def run(self, storage: DataFlowStorage, input_key: str = "workspace_manifest", output_key: str = "task_package") -> list[str]:
        dataframe, records = _read(storage)
        values: list[dict[str, Any]] = []
        for row in records:
            manifest_value = row.get(input_key)
            manifest_path = _resolve_path(manifest_value)
            try:
                built = build_from_manifest(
                    manifest_path,
                    tasks_dir=self.tasks_dir,
                    reference_dir=self.reference_dir,
                )
                manifest = read_json(manifest_path)
                values.append(
                    {
                        "ok": True,
                        "workspace_id": manifest.get("workspace_id"),
                        "manifest": str(manifest_path),
                        "tasks_dir": built["tasks_dir"],
                        "reference_dir": built["reference_dir"],
                        "tasks": list(built["tasks"]),
                        "task_count": len(built["tasks"]),
                    }
                )
            except Exception as exc:
                values.append(
                    {
                        "ok": False,
                        "workspace_id": None,
                        "manifest": str(manifest_value),
                        "tasks": [],
                        "task_count": 0,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
        return _write(storage, dataframe, output_key, values)


@OPERATOR_REGISTRY.register()
class TaskRunnerOperator(OperatorABC):
    """task package -> run each task with ReferenceAgent / LLM agent."""

    def __init__(self, agent: str = "reference", allow_real: bool = False, runs_dir: str | None = None) -> None:
        if agent not in {"reference", "llm", "llm_loop"}:
            raise ValueError("agent must be reference, llm or llm_loop")
        if agent != "reference" and not allow_real:
            raise ValueError("调用真实模型需要显式 allow_real=True")
        self.agent = agent
        self.allow_real = allow_real
        self.runs_dir = runs_dir

    @staticmethod
    def get_desc(lang: str = "zh"):
        if lang == "zh":
            return (
                "按 task_package 逐任务重置工作空间、运行 Agent 并验证。\n"
                "输入参数：\n- input_key：任务包字段，默认 task_package\n"
                "输出参数：\n- output_key：默认 run_result；包含 ok、workspace_id、agent、session_dir、"
                "runs:[{task_id, run_dir, passed, score, checks_passed, checks_total}]（失败项含 error）\n"
                "构造参数：agent=reference（默认）/llm/llm_loop；agent 非 reference 时必须 allow_real=True；"
                "runs_dir 可覆盖默认 runs/ 目录\n"
                "返回：[output_key]"
            )
        return (
            "Reset the workspace per task, run the agent and verify each task in a task package.\n"
            "Inputs: input_key (task package column, default task_package).\n"
            "Outputs: output_key (default run_result) with ok, workspace_id, agent, session_dir, runs[].\n"
            "Constructor: agent=reference|llm|llm_loop (real models require allow_real=True), runs_dir.\n"
            "Returns: [output_key]"
        )

    def run(self, storage: DataFlowStorage, input_key: str = "task_package", output_key: str = "run_result") -> list[str]:
        dataframe, records = _read(storage)
        values: list[dict[str, Any]] = []
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        token = secrets.token_hex(2)
        for row in records:
            package = _as_dict(row.get(input_key))
            if package is None or not package.get("ok", True):
                values.append(
                    {
                        "ok": False,
                        "workspace_id": package.get("workspace_id") if package else None,
                        "agent": self.agent,
                        "session_dir": None,
                        "runs": [],
                        "error": (package or {}).get("error", f"{input_key} must be a task package object"),
                    }
                )
                continue
            tasks_dir = Path(package.get("tasks_dir", "")) if package.get("tasks_dir") else None
            base = Path(self.runs_dir) if self.runs_dir else runs_root()
            session_dir = base / f"dataflow_{package.get('workspace_id') or 'workspace'}_{stamp}_{token}"
            runs: list[dict[str, Any]] = []
            for task_id in package.get("tasks", []):
                task_path = (tasks_dir / f"{task_id}.json") if tasks_dir else None
                if task_path is None or not task_path.is_file():
                    runs.append({"task_id": task_id, "ok": False, "passed": False, "error": f"task file missing: {task_path}"})
                    continue
                task = read_json(task_path)
                run_dir = session_dir / task_id
                try:
                    result = run_task(task, run_dir, agent_name=self.agent, task_path=task_path)
                    checks = result.get("checks", [])
                    runs.append(
                        {
                            "task_id": task_id,
                            "ok": True,
                            "run_dir": str(run_dir),
                            "passed": bool(result.get("passed")),
                            "score": result.get("score"),
                            "checks_passed": sum(1 for item in checks if item.get("passed")),
                            "checks_total": len(checks),
                            "agent": self.agent,
                        }
                    )
                except Exception as exc:
                    runs.append(
                        {
                            "task_id": task_id,
                            "ok": False,
                            "run_dir": str(run_dir),
                            "passed": False,
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
            values.append(
                {
                    "ok": True,
                    "workspace_id": package.get("workspace_id"),
                    "agent": self.agent,
                    "session_dir": str(session_dir),
                    "runs": runs,
                }
            )
        return _write(storage, dataframe, output_key, values)


@OPERATOR_REGISTRY.register()
class VerificationOperator(OperatorABC):
    """run bundle -> re-verify every run directory."""

    def __init__(self) -> None:
        pass

    @staticmethod
    def get_desc(lang: str = "zh"):
        if lang == "zh":
            return (
                "对 run_result 中的每个 run_dir 重新执行 PlantTrace 验证器。\n"
                "输入参数：\n- input_key：默认 run_result，字段为 {ok, runs:[{run_dir,...}]}\n"
                "输出参数：\n- output_key：默认 verification；包含 ok、workspace_id、"
                "verified:[{task_id, run_dir, passed, score, failed_checks}] 或 error\n"
                "返回：[output_key]"
            )
        return (
            "Re-run PlantTrace verification for every run_dir in a run bundle.\n"
            "Inputs: input_key (default run_result). Outputs: output_key (default verification) with verified[].\n"
            "Returns: [output_key]"
        )

    def run(self, storage: DataFlowStorage, input_key: str = "run_result", output_key: str = "verification") -> list[str]:
        dataframe, records = _read(storage)
        values: list[dict[str, Any]] = []
        for row in records:
            bundle = _as_dict(row.get(input_key))
            if bundle is None or not bundle.get("ok", True):
                values.append(
                    {
                        "ok": False,
                        "workspace_id": bundle.get("workspace_id") if bundle else None,
                        "verified": [],
                        "error": (bundle or {}).get("error", f"{input_key} must be a run bundle object"),
                    }
                )
                continue
            verified: list[dict[str, Any]] = []
            for run in bundle.get("runs", []) or []:
                run_dir = run.get("run_dir")
                if not run_dir or not (Path(run_dir) / "run_meta.json").is_file():
                    verified.append(
                        {
                            "task_id": run.get("task_id"),
                            "run_dir": run_dir,
                            "passed": False,
                            "error": "run_dir missing",
                        }
                    )
                    continue
                try:
                    result = verify_run(Path(run_dir))
                    verified.append(
                        {
                            "task_id": run.get("task_id"),
                            "run_dir": run_dir,
                            "passed": bool(result.get("passed")),
                            "score": result.get("score"),
                            "failed_checks": [c["name"] for c in result.get("checks", []) if not c.get("passed")],
                        }
                    )
                except Exception as exc:
                    verified.append(
                        {
                            "task_id": run.get("task_id"),
                            "run_dir": run_dir,
                            "passed": False,
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
            values.append(
                {
                    "ok": True,
                    "workspace_id": bundle.get("workspace_id"),
                    "verified": verified,
                }
            )
        return _write(storage, dataframe, output_key, values)


def _bundle_items(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    items = bundle.get("runs")
    if not items:
        items = bundle.get("verified")
    return list(items or [])


@OPERATOR_REGISTRY.register()
class Workspace2DatasetOperator(OperatorABC):
    """verified runs -> PlantTrace Dataset JSONL (only passed runs are exported)."""

    def __init__(self, exports_dir: str | None = None) -> None:
        self.exports_dir = exports_dir

    @staticmethod
    def get_desc(lang: str = "zh"):
        if lang == "zh":
            return (
                "把 run_result/verification 中已通过验证的运行导出为 Dataset JSONL（失败运行会被跳过，不导出训练数据）。\n"
                "输入参数：\n- input_key：默认 run_result（也接受 verification 的 verified 列表）\n"
                "输出参数：\n- output_key：默认 dataset_export；包含 ok、workspace_id、"
                "datasets:[{task_id, run_dir, dataset_path}]、skipped:[{task_id, run_dir, reason}] 或 error\n"
                "构造参数：exports_dir 可覆盖默认 exports/ 目录\n"
                "返回：[output_key]"
            )
        return (
            "Export verified runs as PlantTrace Dataset JSONL (failed runs are skipped).\n"
            "Inputs: input_key (default run_result; also accepts verification bundles).\n"
            "Outputs: output_key (default dataset_export) with datasets[] and skipped[].\n"
            "Returns: [output_key]"
        )

    def run(self, storage: DataFlowStorage, input_key: str = "run_result", output_key: str = "dataset_export") -> list[str]:
        dataframe, records = _read(storage)
        values: list[dict[str, Any]] = []
        for row in records:
            bundle = _as_dict(row.get(input_key))
            if bundle is None or not bundle.get("ok", True):
                values.append(
                    {
                        "ok": False,
                        "workspace_id": bundle.get("workspace_id") if bundle else None,
                        "datasets": [],
                        "skipped": [],
                        "error": (bundle or {}).get("error", f"{input_key} must be a run bundle object"),
                    }
                )
                continue
            datasets: list[dict[str, Any]] = []
            skipped: list[dict[str, Any]] = []
            for run in _bundle_items(bundle):
                run_dir = run.get("run_dir")
                if not run.get("passed") or not run_dir or not Path(run_dir).is_dir():
                    skipped.append({"task_id": run.get("task_id"), "run_dir": run_dir, "reason": "run did not pass verification"})
                    continue
                try:
                    path = export_dataset(Path(run_dir), Path(self.exports_dir) if self.exports_dir else None)
                    datasets.append({"task_id": run.get("task_id"), "run_dir": run_dir, "dataset_path": str(path)})
                except Exception as exc:
                    skipped.append({"task_id": run.get("task_id"), "run_dir": run_dir, "reason": f"{type(exc).__name__}: {exc}"})
            values.append(
                {
                    "ok": True,
                    "workspace_id": bundle.get("workspace_id"),
                    "datasets": datasets,
                    "skipped": skipped,
                }
            )
        return _write(storage, dataframe, output_key, values)


@OPERATOR_REGISTRY.register()
class Workspace2BenchOperator(OperatorABC):
    """runs -> self-contained PlantTrace Bench directories."""

    def __init__(self, exports_dir: str | None = None) -> None:
        self.exports_dir = exports_dir

    @staticmethod
    def get_desc(lang: str = "zh"):
        if lang == "zh":
            return (
                "把运行导出为自包含的 Bench 目录（task.json/workspace/reference/provenance，可复制到任意位置）。\n"
                "输入参数：\n- input_key：默认 run_result\n"
                "输出参数：\n- output_key：默认 bench_export；包含 ok、workspace_id、"
                "benches:[{task_id, run_dir, bench_dir}]、skipped 或 error\n"
                "构造参数：exports_dir 可覆盖默认 exports/ 目录\n"
                "返回：[output_key]"
            )
        return (
            "Export runs as self-contained PlantTrace Bench directories.\n"
            "Inputs: input_key (default run_result). Outputs: output_key (default bench_export) with benches[] and skipped[].\n"
            "Returns: [output_key]"
        )

    def run(self, storage: DataFlowStorage, input_key: str = "run_result", output_key: str = "bench_export") -> list[str]:
        dataframe, records = _read(storage)
        values: list[dict[str, Any]] = []
        for row in records:
            bundle = _as_dict(row.get(input_key))
            if bundle is None or not bundle.get("ok", True):
                values.append(
                    {
                        "ok": False,
                        "workspace_id": bundle.get("workspace_id") if bundle else None,
                        "benches": [],
                        "skipped": [],
                        "error": (bundle or {}).get("error", f"{input_key} must be a run bundle object"),
                    }
                )
                continue
            benches: list[dict[str, Any]] = []
            skipped: list[dict[str, Any]] = []
            for run in _bundle_items(bundle):
                run_dir = run.get("run_dir")
                if not run_dir or not (Path(run_dir) / "run_meta.json").is_file():
                    skipped.append({"task_id": run.get("task_id"), "run_dir": run_dir, "reason": "run_dir missing"})
                    continue
                try:
                    bench_dir = export_bench(Path(run_dir), Path(self.exports_dir) if self.exports_dir else None)
                    benches.append({"task_id": run.get("task_id"), "run_dir": run_dir, "bench_dir": str(bench_dir)})
                except Exception as exc:
                    skipped.append({"task_id": run.get("task_id"), "run_dir": run_dir, "reason": f"{type(exc).__name__}: {exc}"})
            values.append(
                {
                    "ok": True,
                    "workspace_id": bundle.get("workspace_id"),
                    "benches": benches,
                    "skipped": skipped,
                }
            )
        return _write(storage, dataframe, output_key, values)


OPERATOR_CLASSES = [
    TaskPackageOperator,
    TaskRunnerOperator,
    VerificationOperator,
    Workspace2DatasetOperator,
    Workspace2BenchOperator,
]

__all__ = [
    "DATAFLOW_AVAILABLE",
    "TaskPackageOperator",
    "TaskRunnerOperator",
    "VerificationOperator",
    "Workspace2DatasetOperator",
    "Workspace2BenchOperator",
    "OPERATOR_CLASSES",
]
