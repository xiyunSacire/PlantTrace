from __future__ import annotations

"""Run exported, self-contained benchmark directories."""

import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import run_task
from .utils import read_json


def resolve_bench_dir(bench_dir: str | Path) -> Path:
    value = Path(bench_dir).resolve()
    if value.is_file() and value.name == "task.json":
        value = value.parent
    elif value.is_file() and value.name == "manifest.json":
        value = value.parent
    if not (value / "task.json").is_file():
        raise FileNotFoundError(f"not a PlantTrace bench directory (task.json missing): {bench_dir}")
    if not (value / "workspace").is_dir():
        raise FileNotFoundError(f"bench workspace missing: {value / 'workspace'}")
    return value


def load_bench_task(bench_dir: str | Path) -> dict[str, Any]:
    bench = resolve_bench_dir(bench_dir)
    task = read_json(bench / "task.json")
    for key in ("workspace", "reference", "provenance"):
        value = task.get(key)
        if isinstance(value, str) and value and not Path(value).is_absolute():
            task[key] = str((bench / value).resolve())
    return task


def run_bench(
    bench_dir: str | Path,
    run_dir: str | Path | None = None,
    *,
    agent_name: str = "reference",
    agent: Any | None = None,
    runs_dir: str | Path | None = None,
) -> dict[str, Any]:
    bench = resolve_bench_dir(bench_dir)
    task = load_bench_task(bench)
    if run_dir is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        base = Path(runs_dir) if runs_dir is not None else bench / "runs"
        run_id = f"bench_{task['task_id']}_{stamp}_{secrets.token_hex(2)}"
        run_dir = base / run_id
    run_dir = Path(run_dir)
    result = run_task(
        task,
        run_dir,
        agent_name=agent_name,
        agent=agent,
        task_path=bench / "task.json",
    )
    return {
        "bench_dir": str(bench),
        "run_dir": str(run_dir),
        "task_id": task["task_id"],
        "result": result,
    }
