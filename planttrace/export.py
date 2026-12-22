from __future__ import annotations

import copy
import json
import re
import shutil
from pathlib import Path
from typing import Any

from .core import load_task_for_meta
from .utils import (
    append_jsonl,
    exports_root as default_exports_root,
    file_hashes,
    iso_now,
    read_json,
    read_jsonl,
    resolve_project_path,
    sha256_file,
    workspace_id_from_snapshot,
    write_json,
)


def _workspace_id(task: dict[str, Any], meta: dict[str, Any] | None = None) -> str | None:
    meta = meta or {}
    value = task.get("workspace_id") or meta.get("workspace_id")
    if value:
        return str(value)
    value = workspace_id_from_snapshot(task.get("workspace")) or workspace_id_from_snapshot(
        meta.get("workspace_snapshot")
    )
    return str(value) if value else None


def dataset_filename(meta: dict[str, Any]) -> str:
    """Build a collision-free dataset file name that keeps the run/session id."""
    session = meta.get("demo_session") or meta.get("session") or ""
    run_id = meta.get("run_id") or "run"
    parts = []
    if session:
        parts.append(re.sub(r"[^A-Za-z0-9._-]+", "_", str(session)))
    parts.append(re.sub(r"[^A-Za-z0-9._-]+", "_", str(run_id)))
    return "__".join(parts) + ".jsonl"


def _artifacts(workspace: Path, task: dict[str, Any]) -> list[dict[str, Any]]:
    paths: list[Path] = []
    outputs = workspace / "outputs"
    if outputs.exists():
        paths.extend(sorted(p for p in outputs.rglob("*") if p.is_file()))
    for rel in task.get("allowed_modified", []):
        p = workspace / rel
        if p.exists():
            paths.append(p)
    seen: set[str] = set()
    result = []
    for p in paths:
        rel = p.relative_to(workspace).as_posix()
        if rel in seen:
            continue
        seen.add(rel)
        item: dict[str, Any] = {
            "path": rel,
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        }
        if p.suffix == ".json":
            item["content"] = read_json(p)
        result.append(item)
    return result


def export_dataset(run_dir: Path, exports_dir: Path | None = None) -> Path:
    run_dir = Path(run_dir)
    meta = read_json(run_dir / "run_meta.json")
    verification = read_json(run_dir / "verification.json")
    if not verification.get("passed"):
        raise ValueError("refusing to export dataset: run has not passed verification")
    task = load_task_for_meta(meta, run_dir)
    workspace_id = _workspace_id(task, meta)
    exports_dir = Path(exports_dir) if exports_dir is not None else default_exports_root()
    out_dir = exports_dir / "dataset"
    out_dir.mkdir(parents=True, exist_ok=True)
    provenance_rel = task.get("provenance")
    provenance_path = resolve_project_path(provenance_rel) if provenance_rel else None
    provenance_data = read_json(provenance_path) if provenance_path and provenance_path.is_file() else None
    record = {
        "dataset_version": "0.1",
        "exported_at": iso_now(),
        "workspace_id": workspace_id,
        "session": meta.get("demo_session") or meta.get("session"),
        "run_id": meta.get("run_id"),
        "asset_type": task.get("asset_type"),
        "asset_type_label": task.get("asset_type_label"),
        "asset_id": task.get("asset_id"),
        "asset_name": task.get("asset_name"),
        "license": task.get("license"),
        "source": task.get("source"),
        "provenance": {
            "path": provenance_rel,
            "available": provenance_data is not None,
            "data": provenance_data,
        },
        "task": {
            "task_id": task["task_id"],
            "title": task.get("title"),
            "version": task.get("version"),
            "task_type": task.get("task_type"),
            "asset_type": task.get("asset_type"),
            "asset_type_label": task.get("asset_type_label"),
            "asset_id": task.get("asset_id"),
            "asset_name": task.get("asset_name"),
            "workspace_id": workspace_id,
            "difficulty": task.get("difficulty"),
            "instruction": task.get("instruction"),
            "required_outputs": task.get("required_outputs", []),
            "license": task.get("license"),
            "provenance": provenance_rel,
            "source": task.get("source"),
        },
        "workspace": {
            "workspace_id": workspace_id,
            "snapshot": task["workspace"],
            "snapshot_hash": meta.get("snapshot_files"),
        },
        "trajectory": read_jsonl(run_dir / "trajectory.jsonl"),
        "artifacts": _artifacts(run_dir / "workspace", task),
        "verification": verification,
        "run_meta": meta,
    }
    path = out_dir / dataset_filename(meta)
    with path.open("w", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def export_bench(run_dir: Path, exports_dir: Path | None = None) -> Path:
    run_dir = Path(run_dir)
    meta = read_json(run_dir / "run_meta.json")
    task = load_task_for_meta(meta, run_dir)
    workspace_id = _workspace_id(task, meta)
    exports_dir = Path(exports_dir) if exports_dir is not None else default_exports_root()
    dest = exports_dir / "bench" / task["task_id"]
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    snapshot = resolve_project_path(task["workspace"])
    shutil.copytree(snapshot, dest / "workspace")

    reference = resolve_project_path(task["reference"])
    if reference.exists():
        (dest / "reference").mkdir()
        shutil.copy2(reference, dest / "reference" / "expected.json")

    provenance_rel = task.get("provenance")
    provenance_ok = False
    if provenance_rel:
        provenance = resolve_project_path(provenance_rel)
        if provenance.exists():
            shutil.copy2(provenance, dest / "provenance.json")
            provenance_ok = True

    # Rewrite task paths so the benchmark directory is self-contained and can be
    # copied/moved anywhere without the original project tree.
    bench_task = copy.deepcopy(task)
    bench_task["workspace_id"] = workspace_id
    bench_task["workspace"] = "workspace"
    if reference.exists():
        bench_task["reference"] = "reference/expected.json"
    if provenance_ok:
        bench_task["provenance"] = "provenance.json"
    write_json(dest / "task.json", bench_task)

    manifest = {
        "task_id": task["task_id"],
        "workspace_id": workspace_id,
        "session": meta.get("demo_session") or meta.get("session"),
        "run_id": meta.get("run_id"),
        "asset_type": task.get("asset_type"),
        "asset_type_label": task.get("asset_type_label"),
        "asset_id": task.get("asset_id"),
        "asset_name": task.get("asset_name"),
        "task_version": task.get("version"),
        "exported_at": iso_now(),
        "snapshot_hash": file_hashes(snapshot),
        "required_outputs": task.get("required_outputs", []),
        "verifier": task.get("verifier"),
        "reference": "reference/expected.json" if reference.exists() else None,
        "license": task.get("license"),
        "source": task.get("source"),
        "provenance": "provenance.json" if provenance_ok else None,
        "task_file": "task.json",
        "self_contained": True,
        "paths": {
            "workspace": "workspace/",
            "reference": "reference/expected.json" if reference.exists() else None,
            "provenance": "provenance.json" if provenance_ok else None,
        },
    }
    write_json(dest / "manifest.json", manifest)
    append_jsonl(
        dest / "benchmark.jsonl",
        {
            "task_id": task["task_id"],
            "workspace_id": workspace_id,
            "title": task.get("title"),
            "asset_type": task.get("asset_type"),
            "task_type": task.get("task_type"),
            "instruction": task.get("instruction"),
            "task_file": "task.json",
            "workspace": "workspace/",
            "reference_hidden": "reference/expected.json",
            "required_outputs": task.get("required_outputs", []),
        },
    )
    (dest / "README.md").write_text(
        "# PlantTrace Benchmark Task\n\n"
        f"- task: `{task['task_id']}`\n"
        "- visible to agent: `workspace/` only\n"
        "- hidden ground truth: `reference/expected.json`\n"
        "- task definition: `task.json` (paths are relative to this directory)\n"
        "- the whole directory is self-contained: copy/move it anywhere\n\n"
        "## Run with a PlantTrace installation\n\n"
        "```powershell\n"
        "python -m planttrace bench run . --agent reference\n"
        "python -m planttrace bench verify <run_dir>\n"
        "```\n\n"
        "The workspace snapshot is read-only input. Each run copies `workspace/` into a fresh run directory.\n",
        encoding="utf-8",
    )
    return dest
