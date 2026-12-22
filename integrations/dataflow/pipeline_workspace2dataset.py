#!/usr/bin/env python3
"""DataFlow-style Workspace2Dataset / Workspace2Bench pipeline for PlantTrace.

Runs offline through a pandas-backed fallback FileStorage when OpenDCAI
DataFlow is not installed; if DataFlow is installed, the same operators use
DataFlow's real storage/registry/pipeline base classes.

Example:
    python integrations/dataflow/pipeline_workspace2dataset.py \
        --input integrations/dataflow/example_input.json \
        --cache cache_planttrace
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from integrations.dataflow._compat import DATAFLOW_AVAILABLE, FileStorage, PipelineABC
from integrations.dataflow.operators import (
    TaskPackageOperator,
    TaskRunnerOperator,
    VerificationOperator,
    Workspace2BenchOperator,
    Workspace2DatasetOperator,
)


class Workspace2DatasetPipeline(PipelineABC):
    """manifest -> task packages -> agent runs -> verification -> Dataset + Bench."""

    def __init__(
        self,
        first_entry_file_name: str | Path,
        cache_path: str | Path = "./cache_planttrace",
        file_name_prefix: str = "planttrace_step",
        *,
        agent: str = "reference",
        allow_real: bool = False,
        tasks_dir: str | None = None,
        reference_dir: str | None = None,
        runs_dir: str | None = None,
        exports_dir: str | None = None,
    ) -> None:
        super().__init__()
        self.storage = FileStorage(
            first_entry_file_name=str(first_entry_file_name),
            cache_path=str(cache_path),
            file_name_prefix=file_name_prefix,
            cache_type="jsonl",
        )
        self.task_package_op = TaskPackageOperator(tasks_dir=tasks_dir, reference_dir=reference_dir)
        self.run_op = TaskRunnerOperator(agent=agent, allow_real=allow_real, runs_dir=runs_dir)
        self.verify_op = VerificationOperator()
        self.dataset_op = Workspace2DatasetOperator(exports_dir=exports_dir)
        self.bench_op = Workspace2BenchOperator(exports_dir=exports_dir)

    def forward(self):
        self.task_package_op.run(
            storage=self.storage.step(),
            input_key="workspace_manifest",
            output_key="task_package",
        )
        self.run_op.run(
            storage=self.storage.step(),
            input_key="task_package",
            output_key="run_result",
        )
        self.verify_op.run(
            storage=self.storage.step(),
            input_key="run_result",
            output_key="verification",
        )
        self.dataset_op.run(
            storage=self.storage.step(),
            input_key="run_result",
            output_key="dataset_export",
        )
        self.bench_op.run(
            storage=self.storage.step(),
            input_key="run_result",
            output_key="bench_export",
        )
        return self.storage

    def __call__(self):
        return self.forward()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PlantTrace × DataFlow Workspace2Dataset pipeline")
    parser.add_argument("--input", default=str(ROOT / "integrations" / "dataflow" / "example_input.json"))
    parser.add_argument("--cache", default=str(ROOT / "cache_planttrace"))
    parser.add_argument("--agent", default="reference", choices=["reference", "llm", "llm_loop"])
    parser.add_argument("--allow-real", action="store_true", help="确认真实模型调用（agent 非 reference 时必需）")
    parser.add_argument("--tasks-dir", default=None)
    parser.add_argument("--reference-dir", default=None)
    parser.add_argument("--runs-dir", default=None)
    parser.add_argument("--exports-dir", default=None)
    args = parser.parse_args(argv)

    pipeline = Workspace2DatasetPipeline(
        args.input,
        args.cache,
        agent=args.agent,
        allow_real=args.allow_real,
        tasks_dir=args.tasks_dir,
        reference_dir=args.reference_dir,
        runs_dir=args.runs_dir,
        exports_dir=args.exports_dir,
    )
    pipeline.forward()
    print(f"DataFlow package installed: {DATAFLOW_AVAILABLE}")
    print(f"cache: {args.cache}")
    dataframe = pipeline.storage.read("dataframe")
    for record in dataframe.to_dict(orient="records"):
        package = record.get("task_package") or {}
        run_result = record.get("run_result") or {}
        dataset_export = record.get("dataset_export") or {}
        bench_export = record.get("bench_export") or {}
        print(f"workspace: {package.get('workspace_id')}  tasks: {package.get('task_count', len(package.get('tasks', [])))}")
        runs = run_result.get("runs", [])
        passed = sum(1 for run in runs if run.get("passed"))
        print(f"  runs passed: {passed}/{len(runs)}")
        print(f"  datasets: {len(dataset_export.get('datasets', []))} (skipped {len(dataset_export.get('skipped', []))})")
        print(f"  benches: {len(bench_export.get('benches', []))} (skipped {len(bench_export.get('skipped', []))})")
        if package.get("error"):
            print(f"  task_package error: {package['error']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
