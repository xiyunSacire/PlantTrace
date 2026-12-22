from __future__ import annotations

import copy
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .agents import LLMAgent, ReferenceAgent, TraceRecorder
from .tool_agent import ToolLoopLLMAgent
from .utils import (
    PROJECT_ROOT,
    TASKS_DIR,
    copy_snapshot,
    file_hashes,
    iso_now,
    read_json,
    resolve_project_path,
    workspace_id_from_snapshot,
    write_json,
)
from .verify import verify_run


def list_tasks() -> list[dict[str, Any]]:
    if not TASKS_DIR.exists():
        return []
    return [read_json(path) for path in sorted(TASKS_DIR.glob("*.json"))]


def load_task(task_id_or_path: str | Path) -> dict[str, Any]:
    value = Path(task_id_or_path)
    if value.exists() and value.is_file():
        return read_json(value)
    candidates = [TASKS_DIR / f"{task_id_or_path}.json"]
    for path in candidates:
        if path.exists():
            return read_json(path)
    # Allow passing a full task_id without .json, even if the file name differs.
    path = TASKS_DIR / str(task_id_or_path)
    if path.exists():
        return read_json(path)
    raise FileNotFoundError(f"task not found: {task_id_or_path}")


def load_task_with_path(task_id_or_path: str | Path) -> tuple[dict[str, Any], Path]:
    """Load a task and return the file it came from (used to make runs relocatable)."""
    value = Path(task_id_or_path)
    if value.exists() and value.is_file():
        return read_json(value), value.resolve()
    candidates = [TASKS_DIR / f"{task_id_or_path}.json", TASKS_DIR / str(task_id_or_path)]
    for path in candidates:
        if path.exists():
            return read_json(path), path.resolve()
    raise FileNotFoundError(f"task not found: {task_id_or_path}")


def load_task_for_meta(meta: dict[str, Any], run_dir: str | Path | None = None) -> dict[str, Any]:
    """Resolve the task for an existing run.

    Prefer the task snapshot saved inside the run directory (so bench/ exported
    tasks stay valid after the run), then the recorded task_path, then TASKS_DIR.
    """
    if run_dir is not None:
        snapshot = Path(run_dir) / "task.json"
        if snapshot.is_file():
            return read_json(snapshot)
    task_path = meta.get("task_path")
    if task_path and Path(task_path).is_file():
        return read_json(Path(task_path))
    return load_task(meta["task_id"])


def generate_run_id(task_id: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return f"{task_id}_{stamp}_{secrets.token_hex(2)}"


def prepare_run(
    task: dict[str, Any],
    run_dir: str | Path,
    agent_name: str = "reference",
    task_path: str | Path | None = None,
) -> Path:
    run_dir = Path(run_dir)
    if run_dir.exists():
        raise FileExistsError(f"refusing to overwrite existing run directory: {run_dir}")
    snapshot = resolve_project_path(task["workspace"])
    if not snapshot.is_dir():
        raise FileNotFoundError(f"workspace snapshot not found: {snapshot}")

    run_dir.mkdir(parents=True)
    workspace_dir = run_dir / "workspace"
    copy_snapshot(snapshot, workspace_dir)
    meta = {
        "run_id": run_dir.name,
        "task_id": task["task_id"],
        "task_version": task.get("version"),
        "task_type": task.get("task_type"),
        "workspace_id": task.get("workspace_id") or workspace_id_from_snapshot(task.get("workspace")),
        "agent": agent_name,
        "created_at": iso_now(),
        "status": "reset",
        "workspace_snapshot": task["workspace"],
        "snapshot_files": file_hashes(snapshot),
        "allowed_modified": task.get("allowed_modified", []),
    }
    if task_path is not None:
        meta["task_path"] = str(Path(task_path).resolve())
    task_snapshot = copy.deepcopy(task)
    reference = task.get("reference")
    if reference:
        reference_path = resolve_project_path(reference)
        if reference_path.is_file():
            reference_copy = run_dir / "reference_expected.json"
            shutil.copy2(reference_path, reference_copy)
            task_snapshot["reference"] = str(reference_copy.resolve())
    write_json(run_dir / "task.json", task_snapshot)
    write_json(run_dir / "run_meta.json", meta)
    return workspace_dir


def run_task(
    task: dict[str, Any],
    run_dir: str | Path,
    agent_name: str = "reference",
    agent: Any | None = None,
    task_path: str | Path | None = None,
) -> dict[str, Any]:
    run_dir = Path(run_dir)
    if agent is not None:
        runner = agent
    elif agent_name == "reference":
        runner = ReferenceAgent()
    elif agent_name == "llm":
        runner = LLMAgent()
    elif agent_name == "llm_loop":
        runner = ToolLoopLLMAgent()
    else:
        raise ValueError(f"unknown agent: {agent_name} (expected 'reference', 'llm' or 'llm_loop')")
    workspace = prepare_run(task, run_dir, agent_name=agent_name, task_path=task_path)
    recorder = TraceRecorder(run_dir / "trajectory.jsonl", task["task_id"], agent_name)
    try:
        runner.run(task, workspace, run_dir, recorder)
    finally:
        recorder.close()
    result = verify_run(run_dir, task)
    meta = read_json(run_dir / "run_meta.json")
    meta["finished_at"] = iso_now()
    meta["status"] = "passed" if result["passed"] else "failed"
    meta["verifier_passed"] = result["passed"]
    write_json(run_dir / "run_meta.json", meta)
    return result
