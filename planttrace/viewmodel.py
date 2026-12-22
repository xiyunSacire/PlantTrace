from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .builder import load_manifest
from .utils import (
    PROJECT_ROOT,
    exports_root,
    read_json,
    read_jsonl,
    resolve_project_path,
    runs_root,
)


DEFAULT_WORKSPACE = "cnc_demo"
DEFAULT_MANIFEST = PROJECT_ROOT / "workspaces" / "cnc_demo" / "workspace_manifest.json"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def workspaces_root() -> Path:
    return Path(os.environ.get("PLANTRACE_WORKSPACES_DIR", str(PROJECT_ROOT / "workspaces")))


def registry_path() -> Path:
    return workspaces_root() / "registry.json"


def manifest_path(workspace_id: str | None = None) -> Path:
    return Path(get_workspace(workspace_id)["manifest_path"])


def load_registry() -> dict[str, Any]:
    path = registry_path()
    if not path.is_file():
        return {}
    try:
        data = read_json(path)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _class_for_workspace(workspace_id: str, registry: dict[str, Any]) -> tuple[str, str, str]:
    for class_entry in registry.get("classes", []) or []:
        for asset in class_entry.get("assets", []) or []:
            if asset.get("workspace_id") == workspace_id:
                return (
                    str(class_entry.get("class_id", "")),
                    str(class_entry.get("name", class_entry.get("class_id", ""))),
                    str(asset.get("asset_name", "")),
                )
    return "", "未分组", ""


def _workspace_entry(
    workspace_id: str,
    manifest: dict[str, Any],
    manifest_file: Path,
    cfg: dict[str, Any],
    registry: dict[str, Any],
) -> dict[str, Any]:
    class_id, class_name, _asset_name = _class_for_workspace(workspace_id, registry)
    default_tasks_dir = (
        PROJECT_ROOT / "tasks" if workspace_id == DEFAULT_WORKSPACE else manifest_file.parent / "tasks"
    )
    default_reference_dir = (
        PROJECT_ROOT / "reference" if workspace_id == DEFAULT_WORKSPACE else manifest_file.parent / "reference"
    )
    tasks_dir = resolve_project_path(cfg.get("tasks_dir") or manifest.get("tasks_dir") or default_tasks_dir)
    reference_dir = resolve_project_path(
        cfg.get("reference_dir") or manifest.get("reference_dir") or default_reference_dir
    )
    source = manifest.get("source") if isinstance(manifest.get("source"), dict) else {}
    task_count = len(list(tasks_dir.glob("*.json"))) if tasks_dir.is_dir() else 0
    return {
        "workspace_id": workspace_id,
        "title": manifest.get("title", workspace_id),
        "asset_type": manifest.get("asset_type", ""),
        "asset_type_label": manifest.get("asset_type_label", manifest.get("asset_type", "")),
        "asset_id": manifest.get("asset_id", ""),
        "asset_name": manifest.get("asset_name", ""),
        "class_id": class_id,
        "class_name": class_name,
        "license": manifest.get("license"),
        "source_type": source.get("type", "synthetic"),
        "synthetic": source.get("type", "synthetic") == "synthetic",
        "manifest": str(manifest_file.resolve()),
        "manifest_path": str(manifest_file.resolve()),
        "tasks_dir": str(tasks_dir.resolve()),
        "reference_dir": str(reference_dir.resolve()),
        "snapshot": manifest.get("snapshot"),
        "task_count": task_count,
    }


def list_workspaces() -> list[dict[str, Any]]:
    registry = load_registry()
    registered = registry.get("workspaces", {}) if isinstance(registry.get("workspaces"), dict) else {}
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for workspace_id, cfg in registered.items():
        manifest_file = resolve_project_path(
            cfg.get("manifest") or f"workspaces/{workspace_id}/workspace_manifest.json"
        )
        if not manifest_file.is_file():
            continue
        try:
            manifest = read_json(manifest_file)
        except Exception:
            continue
        entries.append(_workspace_entry(workspace_id, manifest, manifest_file, cfg, registry))
        seen.add(workspace_id)
    root = workspaces_root()
    if root.is_dir():
        for manifest_file in sorted(root.glob("*/workspace_manifest.json")):
            try:
                manifest = read_json(manifest_file)
            except Exception:
                continue
            workspace_id = str(manifest.get("workspace_id") or manifest_file.parent.name)
            if workspace_id in seen:
                continue
            entries.append(_workspace_entry(workspace_id, manifest, manifest_file, {}, registry))
            seen.add(workspace_id)
    if not entries and DEFAULT_MANIFEST.is_file():
        manifest = read_json(DEFAULT_MANIFEST)
        entries.append(
            _workspace_entry(DEFAULT_WORKSPACE, manifest, DEFAULT_MANIFEST, {}, registry)
        )
    return entries


def get_workspace(workspace_id: str | None = None) -> dict[str, Any]:
    entries = list_workspaces()
    if not entries:
        raise FileNotFoundError("no workspace manifests found")
    if workspace_id:
        for entry in entries:
            if entry["workspace_id"] == workspace_id:
                return entry
        raise FileNotFoundError(f"workspace not found: {workspace_id}")
    default_id = load_registry().get("default_workspace") or DEFAULT_WORKSPACE
    for entry in entries:
        if entry["workspace_id"] == default_id:
            return entry
    return entries[0]


def _load_manifest(workspace_id: str | None = None) -> dict[str, Any]:
    return load_manifest(manifest_path(workspace_id))


def workspace_tasks(workspace_id: str | None = None) -> list[dict[str, Any]]:
    entry = get_workspace(workspace_id)
    tasks_dir = Path(entry["tasks_dir"])
    if not tasks_dir.is_dir():
        return []
    tasks: list[dict[str, Any]] = []
    for path in sorted(tasks_dir.glob("*.json")):
        try:
            tasks.append(read_json(path))
        except Exception:
            continue
    return tasks


def _task_titles(workspace_id: str | None = None) -> dict[str, str]:
    return {task["task_id"]: task.get("title", task["task_id"]) for task in workspace_tasks(workspace_id)}


def _iter_run_dirs(root: Path | None = None):
    root = Path(root) if root is not None else runs_root()
    if not root.exists():
        return
    for meta_path in root.rglob("run_meta.json"):
        parts = set(meta_path.parts)
        if "_builder_tmp" in parts or "_calibration" in parts:
            continue
        try:
            meta = read_json(meta_path)
        except Exception:
            continue
        yield meta_path.parent, meta


def _run_time(meta: dict[str, Any], run_dir: Path) -> str:
    value = meta.get("finished_at") or meta.get("created_at")
    if value:
        return str(value)
    try:
        return datetime.fromtimestamp(run_dir.stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return ""


def _task_ids_for(workspace_id: str | None) -> set[str] | None:
    if workspace_id is None:
        return None
    return {task["task_id"] for task in workspace_tasks(workspace_id)}


def _run_entries(root: Path | None = None, workspace_id: str | None = None) -> list[dict[str, Any]]:
    root = Path(root) if root is not None else runs_root()
    titles = _task_titles(workspace_id)
    allowed_ids = _task_ids_for(workspace_id)
    entries: list[dict[str, Any]] = []
    for run_dir, meta in _iter_run_dirs(root):
        task_id = meta.get("task_id")
        if allowed_ids is not None and task_id not in allowed_ids:
            continue
        verification_path = run_dir / "verification.json"
        verification = read_json(verification_path) if verification_path.exists() else {}
        entries.append(
            {
                "run_key": run_dir.relative_to(root).as_posix(),
                "run_id": meta.get("run_id", run_dir.name),
                "task_id": task_id,
                "task_title": titles.get(task_id, task_id),
                "task_type": meta.get("task_type"),
                "agent": meta.get("agent"),
                "status": meta.get("status"),
                "passed": bool(verification.get("passed", meta.get("verifier_passed"))),
                "score": verification.get("score"),
                "checks_passed": sum(1 for c in verification.get("checks", []) if c.get("passed")),
                "checks_total": len(verification.get("checks", [])),
                "created_at": meta.get("created_at"),
                "finished_at": meta.get("finished_at"),
                "time": _run_time(meta, run_dir),
            }
        )
    entries.sort(key=lambda item: item.get("time") or "", reverse=True)
    return entries


def latest_demo_session(
    root: Path | None = None,
    workspace_id: str | None = None,
    task_ids: set[str] | list[str] | None = None,
) -> Path | None:
    root = Path(root) if root is not None else runs_root()
    if not root.exists():
        return None
    candidates = sorted(
        (p for p in root.iterdir() if p.is_dir() and p.name.startswith("demo_")),
        key=lambda p: p.name,
        reverse=True,
    )
    wanted = set(task_ids) if task_ids is not None else None
    for candidate in candidates:
        if workspace_id is None and wanted is None:
            if (candidate / "demo_summary.json").exists() or any(candidate.rglob("run_meta.json")):
                return candidate
            continue
        for meta_path in candidate.rglob("run_meta.json"):
            try:
                meta = read_json(meta_path)
            except Exception:
                continue
            if workspace_id is not None and meta.get("workspace_id") != workspace_id:
                continue
            if wanted is not None and meta.get("task_id") not in wanted:
                continue
            return candidate
    return None


def latest_runs_by_task(
    root: Path | None = None,
    session: Path | None = None,
    task_ids: set[str] | list[str] | None = None,
) -> dict[str, Path]:
    root = Path(root) if root is not None else runs_root()
    allowed = set(task_ids) if task_ids is not None else None
    entries = [
        entry
        for entry in _run_entries(root)
        if allowed is None or entry.get("task_id") in allowed
    ]
    mapping: dict[str, Path] = {}
    # Prefer the newest *passed* run for asset/parent views; fall back to the newest run.
    for entry in entries:
        task_id = entry.get("task_id")
        if task_id and task_id not in mapping and entry.get("passed"):
            mapping[task_id] = root / entry["run_key"]
    for entry in entries:
        task_id = entry.get("task_id")
        if task_id and task_id not in mapping:
            mapping[task_id] = root / entry["run_key"]
    # Session runs are a fallback for tasks that have not been run individually yet.
    if session is not None:
        session_tasks = task_ids
        if session_tasks is None:
            from .core import list_tasks

            session_tasks = [task["task_id"] for task in list_tasks()]
        for task_id in session_tasks:
            if task_id in mapping:
                continue
            run_dir = Path(session) / task_id
            if (run_dir / "run_meta.json").exists():
                mapping[task_id] = run_dir
    return mapping


def _output(run_map: dict[str, Path], task_id: str | None, rel: str) -> dict[str, Any] | None:
    if not task_id:
        return None
    run_dir = run_map.get(task_id)
    if not run_dir:
        return None
    path = run_dir / "workspace" / rel
    if not path.exists():
        return None
    try:
        return read_json(path)
    except Exception:
        return None


def _reference(task_id: str | None, reference_dir: str | Path) -> dict[str, Any] | None:
    if not task_id:
        return None
    path = Path(reference_dir) / f"{task_id}_expected.json"
    if not path.exists():
        return None
    try:
        return read_json(path)
    except Exception:
        return None


def _load_logs(snapshot: Path, paths: dict[str, str]) -> list[dict[str, Any]]:
    logs_dir = snapshot / paths["logs_dir"]
    if not logs_dir.exists():
        return []
    rows: list[dict[str, Any]] = []
    for path in sorted(logs_dir.glob("*.jsonl")):
        rows.extend(read_jsonl(path))
    return rows


def _heatmap(logs: list[dict[str, Any]], nodes: list[dict[str, Any]]) -> dict[str, Any]:
    dates = sorted({str(row.get("date")) for row in logs if row.get("date")})
    skills = [{"failure_mode_id": node["failure_mode_id"], "failure_mode_name": node["name"]} for node in nodes]
    cells: list[dict[str, Any]] = []
    for d in dates:
        for node in nodes:
            sid = node["failure_mode_id"]
            rows = [row for row in logs if row.get("date") == d and row.get("failure_mode_id") == sid]
            checks = len(rows)
            passed = sum(1 for row in rows if bool(row.get("passed")))
            cells.append(
                {
                    "date": d,
                    "failure_mode_id": sid,
                    "checks": checks,
                    "passed": passed,
                    "pass_rate": round(passed / checks, 4) if checks else None,
                }
            )
    return {"dates": dates, "skills": skills, "cells": cells}


def _mode_stats_from_logs(logs: list[dict[str, Any]], nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stats = []
    for node in nodes:
        sid = node["failure_mode_id"]
        rows = [row for row in logs if row.get("failure_mode_id") == sid]
        checks = len(rows)
        passed = sum(1 for row in rows if bool(row.get("passed")))
        stats.append(
            {
                "failure_mode_id": sid,
                "failure_mode_name": node["name"],
                "checks": checks,
                "passed": passed,
                "pass_rate": round(passed / checks, 4) if checks else 0.0,
                "failed_count": checks - passed,
            }
        )
    return stats


def _trend_from_expected(expected: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not expected:
        return []
    daily = expected.get("daily_health", {})
    if not isinstance(daily, dict):
        return []
    return [{"date": d, "health_index": daily[d]} for d in sorted(daily)]


def build_asset_view(
    asset_id: str | None = None,
    root: Path | None = None,
    workspace_id: str | None = None,
) -> dict[str, Any]:
    root_path = Path(root) if root is not None else runs_root()
    entry = get_workspace(workspace_id)
    manifest = read_json(entry["manifest_path"])
    paths = manifest["paths"]
    snapshot = resolve_project_path(manifest["snapshot"])
    graph = read_json(snapshot / paths["failure_mode_graph"])
    nodes = graph["nodes"]
    logs = _load_logs(snapshot, paths)
    initial_profile = read_json(snapshot / paths["asset_profile"])
    tasks = workspace_tasks(entry["workspace_id"])
    task_by_type = {task["task_type"]: task for task in tasks}
    task_ids = {task["task_id"] for task in tasks}
    session = latest_demo_session(root_path, workspace_id=entry["workspace_id"])
    run_map = latest_runs_by_task(root_path, session, task_ids=task_ids)

    def tid(task_type: str) -> str | None:
        task = task_by_type.get(task_type)
        return task["task_id"] if task else None

    def output_for(task_type: str, rel: str) -> dict[str, Any] | None:
        return _output(run_map, tid(task_type), rel)

    def reference_for(task_type: str) -> dict[str, Any] | None:
        return _reference(tid(task_type), entry["reference_dir"])

    initial_profile_id = str(initial_profile.get("asset_id", manifest["asset_id"]))
    asset = initial_profile_id
    final_profile = output_for("daily_health_update", "state/asset_profile.json") or initial_profile
    weekly = output_for("weekly_health_diagnosis", "outputs/weekly_health_diagnosis.json") or reference_for("weekly_health_diagnosis")
    coverage = output_for("coverage_gap", "outputs/coverage_gap.json") or reference_for("coverage_gap")
    maintenance_plan = output_for("maintenance_plan", "outputs/maintenance_plan.json") or {}
    exam = output_for("audit_countdown", "outputs/audit_countdown.json") or reference_for("audit_countdown")
    parent = output_for("manager_summary", "outputs/manager_summary.json") or {}
    trend = []
    daily_task_id = tid("daily_health_update")
    run3 = run_map.get(daily_task_id) if daily_task_id else None
    if run3:
        daily_dir = run3 / "workspace" / "outputs" / "daily"
        if daily_dir.exists():
            for path in sorted(daily_dir.glob("state_*.json")):
                try:
                    state = read_json(path)
                except Exception:
                    continue
                trend.append({"date": state.get("last_updated"), "health_index": state.get("health_index", {})})
    if not trend:
        trend = _trend_from_expected(reference_for("daily_health_update"))
    mode_stats = (weekly or {}).get("mode_stats") or _mode_stats_from_logs(logs, nodes)
    high_risk_modes = (weekly or {}).get("high_risk_modes", [])
    stable_modes = (weekly or {}).get("stable_modes", [])
    uncovered_modes = (coverage or {}).get("uncovered_modes", [])
    total_checks = (weekly or {}).get("total_checks", len(logs))
    overall_pass_rate = (weekly or {}).get("overall_pass_rate")
    if overall_pass_rate is None:
        total_passed = sum(1 for row in logs if bool(row.get("passed")))
        overall_pass_rate = round(total_passed / total_checks, 4) if total_checks else 0.0
    weekly_period = manifest.get("tasks", {}).get("weekly_health_diagnosis", {}).get("period")
    return {
        "generated_at": _now(),
        "workspace_id": manifest.get("workspace_id", entry["workspace_id"]),
        "class_id": entry.get("class_id"),
        "class_name": entry.get("class_name"),
        "asset": asset,
        "asset_id": manifest["asset_id"],
        "asset_name": final_profile.get("asset_name") or manifest.get("asset_name"),
        "asset_type": manifest["asset_type"],
        "asset_type_label": manifest.get("asset_type_label", manifest["asset_type"]),
        "workspace_id_display": manifest.get("workspace_id"),
        "synthetic": entry.get("synthetic", True),
        "license": manifest.get("license"),
        "profile": final_profile,
        "initial_profile": initial_profile,
        "health_index": final_profile.get("health_index", {}),
        "health_trend": trend,
        "mode_stats": mode_stats,
        "high_risk_modes": high_risk_modes,
        "stable_modes": stable_modes,
        "uncovered_modes": uncovered_modes,
        "covered_modes": (coverage or {}).get("covered_modes", []),
        "maintenance_plan": maintenance_plan,
        "audit_countdown": exam,
        "manager_summary": parent,
        "heatmap": _heatmap(logs, nodes),
        "kpis": {
            "total_checks": total_checks,
            "overall_pass_rate": overall_pass_rate,
            "high_risk_count": len(high_risk_modes),
            "uncovered_mode_count": len(uncovered_modes),
            "days_to_audit": (exam or {}).get("days_to_audit"),
            "summary": (weekly or {}).get("summary") or (parent or {}).get("summary"),
        },
        "period": weekly_period,
        "as_of": (weekly_period or {}).get("end") if isinstance(weekly_period, dict) else None,
        "latest_session": session.name if session else None,
        "run_refs": {
            task_id: run_dir.relative_to(root_path).as_posix() for task_id, run_dir in run_map.items()
        },
    }


def build_overview(root: Path | None = None, workspace_id: str | None = None) -> dict[str, Any]:
    root_path = Path(root) if root is not None else runs_root()
    entry = get_workspace(workspace_id)
    manifest = read_json(entry["manifest_path"])
    tasks_all = workspace_tasks(entry["workspace_id"])
    task_ids = {task["task_id"] for task in tasks_all}
    session = latest_demo_session(root_path, workspace_id=entry["workspace_id"])
    run_map = latest_runs_by_task(root_path, session, task_ids=task_ids)
    asset = build_asset_view(root=root_path, workspace_id=entry["workspace_id"])
    titles = {task["task_id"]: task.get("title", task["task_id"]) for task in tasks_all}
    tasks = []
    for task in tasks_all:
        run_dir = run_map.get(task["task_id"])
        verification = (
            read_json(run_dir / "verification.json")
            if run_dir and (run_dir / "verification.json").exists()
            else {}
        )
        tasks.append(
            {
                "task_id": task["task_id"],
                "title": task.get("title", task["task_id"]),
                "task_type": task.get("task_type"),
                "difficulty": task.get("difficulty"),
                "passed": bool(verification.get("passed", False)),
                "score": verification.get("score"),
                "checks_passed": sum(1 for c in verification.get("checks", []) if c.get("passed")),
                "checks_total": len(verification.get("checks", [])),
                "run_key": run_dir.relative_to(root_path).as_posix() if run_dir else None,
            }
        )
    calibration = build_calibration_view(task_ids=task_ids, workspace_id=entry["workspace_id"])
    calibration_summary = {"available": calibration is not None, "tasks_total": 0, "all_ok": False}
    if calibration:
        items = calibration.get("tasks", [])
        calibration_summary = {
            "available": True,
            "tasks_total": len(items),
            "all_ok": all(
                item.get("cases", {}).get("positive", {}).get("passed")
                and item.get("cases", {}).get("alternative", {}).get("passed")
                and not item.get("cases", {}).get("wrong", {}).get("passed")
                and not item.get("cases", {}).get("partial", {}).get("passed")
                for item in items
            ),
        }
    return {
        "generated_at": _now(),
        "workspace_id": entry["workspace_id"],
        "workspaces": [
            {
                "workspace_id": item["workspace_id"],
                "title": item["title"],
                "asset_type_label": item["asset_type_label"],
                "asset_id": item["asset_id"],
                "asset_name": item["asset_name"],
                "class_id": item["class_id"],
                "class_name": item["class_name"],
                "task_count": item["task_count"],
                "license": item["license"],
                "source_type": item["source_type"],
            }
            for item in list_workspaces()
        ],
        "classes": load_registry().get("classes", []),
        "workspace": {
            "workspace_id": manifest.get("workspace_id", entry["workspace_id"]),
            "title": manifest.get("title"),
            "asset_type": manifest.get("asset_type"),
            "asset_type_label": manifest.get("asset_type_label"),
            "asset_id": manifest.get("asset_id"),
            "asset_name": manifest.get("asset_name"),
            "version": manifest.get("version"),
            "license": manifest.get("license"),
            "synthetic": entry.get("synthetic", True),
            "source": manifest.get("source"),
            "class_id": entry.get("class_id"),
            "class_name": entry.get("class_name"),
            "snapshot": manifest.get("snapshot"),
        },
        "kpis": asset["kpis"],
        "tasks": tasks,
        "tasks_total": len(tasks),
        "tasks_passed": sum(1 for item in tasks if item["passed"]),
        "latest_session": session.name if session else None,
        "latest_session_path": str(session) if session else None,
        "calibration_summary": calibration_summary,
        "asset_summary": asset.get("manager_summary") or {},
        "task_titles": titles,
    }


def build_tasks_view(root: Path | None = None, workspace_id: str | None = None) -> list[dict[str, Any]]:
    root_path = Path(root) if root is not None else runs_root()
    entry = get_workspace(workspace_id)
    tasks_all = workspace_tasks(entry["workspace_id"])
    task_ids = {task["task_id"] for task in tasks_all}
    session = latest_demo_session(root_path, workspace_id=entry["workspace_id"])
    run_map = latest_runs_by_task(root_path, session, task_ids=task_ids)
    rows = []
    for task in tasks_all:
        run_dir = run_map.get(task["task_id"])
        verification_path = run_dir / "verification.json" if run_dir else None
        verification = read_json(verification_path) if verification_path and verification_path.exists() else {}
        rows.append(
            {
                **task,
                "latest_run_key": run_dir.relative_to(root_path).as_posix() if run_dir else None,
                "latest_passed": bool(verification.get("passed", False)),
                "latest_score": verification.get("score"),
                "latest_checks_passed": sum(1 for c in verification.get("checks", []) if c.get("passed")),
                "latest_checks_total": len(verification.get("checks", [])),
            }
        )
    return rows


def build_runs_view(root: Path | None = None, limit: int = 50, workspace_id: str | None = None) -> list[dict[str, Any]]:
    return _run_entries(root, workspace_id)[:limit]


def _resolve_run_key(run_key: str, root: Path | None = None) -> Path:
    root = (Path(root) if root is not None else runs_root()).resolve()
    run_dir = (root / run_key).resolve()
    if not run_dir.is_relative_to(root) or not run_dir.exists() or not (run_dir / "run_meta.json").exists():
        raise FileNotFoundError(f"run not found: {run_key}")
    return run_dir


def build_run_detail(run_key: str, root: Path | None = None) -> dict[str, Any]:
    root_path = (Path(root) if root is not None else runs_root()).resolve()
    run_dir = _resolve_run_key(run_key, root_path)
    meta = read_json(run_dir / "run_meta.json")
    verification = read_json(run_dir / "verification.json") if (run_dir / "verification.json").exists() else {}
    trajectory = read_jsonl(run_dir / "trajectory.jsonl")[:200] if (run_dir / "trajectory.jsonl").exists() else []
    outputs: dict[str, Any] = {}
    outputs_dir = run_dir / "workspace" / "outputs"
    if outputs_dir.exists():
        for path in sorted(outputs_dir.rglob("*.json")):
            rel = path.relative_to(run_dir / "workspace").as_posix()
            try:
                outputs[rel] = read_json(path)
            except Exception:
                continue
    llm_raw = sorted(p.name for p in (run_dir / "llm_raw").glob("*")) if (run_dir / "llm_raw").exists() else []
    return {
        "run_key": run_dir.relative_to(root_path).as_posix(),
        "run_id": meta.get("run_id", run_dir.name),
        "meta": meta,
        "verification": verification,
        "trajectory": trajectory,
        "outputs": outputs,
        "llm_raw_files": llm_raw,
    }


def build_calibration_view(
    root: Path | None = None,
    task_ids: set[str] | list[str] | None = None,
    workspace_id: str | None = None,
) -> dict[str, Any] | None:
    base = Path(root) if root is not None else exports_root()
    path = base / "calibration" / "calibration_report.json"
    if workspace_id and workspace_id != DEFAULT_WORKSPACE:
        workspace_path = base / "calibration" / f"calibration_report_{workspace_id}.json"
        if workspace_path.exists():
            path = workspace_path
    if not path.exists():
        return None
    try:
        report = read_json(path)
    except Exception:
        return None
    if task_ids is not None:
        allowed = set(task_ids)
        tasks = [item for item in report.get("tasks", []) if item.get("task_id") in allowed]
        if not tasks:
            return None
        report = {**report, "tasks": tasks}
    return report


def build_settings_view(workspace_id: str | None = None) -> dict[str, Any]:
    entry = get_workspace(workspace_id)
    manifest = read_json(entry["manifest_path"])
    env_names = [
        "PLANTRACE_LLM_BASE_URL",
        "PLANTRACE_LLM_MODEL",
        "PLANTRACE_LLM_REASONING_EFFORT",
        "PLANTRACE_LLM_THINKING",
        "PLANTRACE_LLM_MAX_TOKENS",
        "PLANTRACE_LLM_JSON_MODE",
    ]
    env = {name: os.environ.get(name) for name in env_names}
    key_configured = bool(
        os.environ.get("PLANTRACE_LLM_API_KEY")
        or os.environ.get("DEEPSEEK_API_KEY")
        or os.environ.get("MODELSCOPE_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
    )
    registry = load_registry()
    return {
        "generated_at": _now(),
        "workspace_id": entry["workspace_id"],
        "workspaces": list_workspaces(),
        "classes": registry.get("classes", []),
        "manifest": entry["manifest_path"],
        "tasks_dir": entry["tasks_dir"],
        "reference_dir": entry["reference_dir"],
        "manifest_json": json.dumps(manifest, ensure_ascii=False, indent=2),
        "snapshot": manifest.get("snapshot"),
        "asset_type": manifest.get("asset_type"),
        "asset_id": manifest.get("asset_id"),
        "license": manifest.get("license"),
        "task_count": sum(1 for cfg in manifest.get("tasks", {}).values() if cfg.get("enabled", True)),
        "runs_count": len(list(_iter_run_dirs())),
        "llm": {
            "api_key_configured": key_configured,
            "base_url": env["PLANTRACE_LLM_BASE_URL"],
            "model": env["PLANTRACE_LLM_MODEL"],
            "reasoning_effort": env["PLANTRACE_LLM_REASONING_EFFORT"],
            "thinking": env["PLANTRACE_LLM_THINKING"],
            "max_tokens": env["PLANTRACE_LLM_MAX_TOKENS"],
            "json_mode": env["PLANTRACE_LLM_JSON_MODE"],
        },
        "note": "API Key 只显示是否已配置，不会返回或渲染具体值。",
    }


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _file_meta(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "size_bytes": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).replace(microsecond=0).isoformat(),
    }


def _dataset_entries(
    exports_dir: Path,
    task_ids: set[str] | None,
    titles: dict[str, str],
    workspace_id: str | None = None,
) -> list[dict[str, Any]]:
    directory = exports_dir / "dataset"
    if not directory.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    paths = sorted(directory.glob("*.jsonl"), key=lambda path: path.stat().st_mtime, reverse=True)
    for path in paths:
        record: dict[str, Any] = {}
        try:
            with path.open("r", encoding="utf-8") as handle:
                line = handle.readline().strip()
            if line:
                record = json.loads(line)
        except Exception:
            record = {}
        task = record.get("task") if isinstance(record.get("task"), dict) else {}
        run_meta = record.get("run_meta") if isinstance(record.get("run_meta"), dict) else {}
        task_id = task.get("task_id") or record.get("task_id")
        if task_ids is not None and task_id not in task_ids:
            continue
        entry = {
            "name": path.name,
            "path": _display_path(path),
            "workspace_id": record.get("workspace_id") or workspace_id,
            "task_id": task_id,
            "task_title": task.get("title") or titles.get(task_id),
            "session": record.get("session") or run_meta.get("demo_session") or run_meta.get("session"),
            "run_id": record.get("run_id") or run_meta.get("run_id"),
            "exported_at": record.get("exported_at"),
            "passed": bool((record.get("verification") or {}).get("passed")),
        }
        entry.update(_file_meta(path))
        entries.append(entry)
    return entries


def _bench_entries(
    exports_dir: Path,
    task_ids: set[str] | None,
    titles: dict[str, str],
    workspace_id: str | None = None,
) -> list[dict[str, Any]]:
    directory = exports_dir / "bench"
    if not directory.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    benches = [path for path in directory.iterdir() if path.is_dir()]
    benches.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    for path in benches:
        manifest_file = path / "manifest.json"
        manifest = {}
        if manifest_file.is_file():
            try:
                manifest = read_json(manifest_file)
            except Exception:
                manifest = {}
        task_file = path / "task.json"
        task = {}
        if task_file.is_file():
            try:
                task = read_json(task_file)
            except Exception:
                task = {}
        task_id = manifest.get("task_id") or task.get("task_id") or path.name
        if task_ids is not None and task_id not in task_ids:
            continue
        try:
            size_bytes = sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
            meta = _file_meta(path)
        except OSError:
            size_bytes = None
            meta = {"modified_at": None}
        entries.append(
            {
                "task_id": task_id,
                "workspace_id": manifest.get("workspace_id") or task.get("workspace_id") or workspace_id,
                "task_title": task.get("title") or titles.get(task_id),
                "bench_dir": path.name,
                "path": _display_path(path),
                "exported_at": manifest.get("exported_at"),
                "license": manifest.get("license"),
                "self_contained": bool(manifest.get("self_contained")),
                "reference_present": (path / "reference" / "expected.json").is_file(),
                "task_file": manifest.get("task_file"),
                "size_bytes": size_bytes,
                "modified_at": meta.get("modified_at"),
            }
        )
    return entries


def _calibration_entries(
    exports_dir: Path,
    task_ids: set[str] | None,
    calibration: dict[str, Any] | None,
    workspace_id: str | None = None,
) -> list[dict[str, Any]]:
    directory = exports_dir / "calibration"
    if not directory.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    allowed = set(task_ids) if task_ids is not None else None
    paths = sorted(directory.glob("calibration_report*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    for path in paths:
        try:
            report = read_json(path)
        except Exception:
            continue
        items = [item for item in report.get("tasks", []) if allowed is None or item.get("task_id") in allowed]
        if not items:
            continue
        all_ok = all(
            item.get("cases", {}).get("positive", {}).get("passed")
            and item.get("cases", {}).get("alternative", {}).get("passed")
            and not item.get("cases", {}).get("wrong", {}).get("passed")
            and not item.get("cases", {}).get("partial", {}).get("passed")
            for item in items
        )
        entry = {
            "name": path.name,
            "path": _display_path(path),
            "workspace_id": report.get("workspace_id") or workspace_id,
            "tasks_total": len(items),
            "all_ok": all_ok,
            "generated_at": report.get("generated_at"),
        }
        entry.update(_file_meta(path))
        entries.append(entry)
    return entries


def _report_entries(exports_dir: Path, workspace_id: str | None = None) -> list[dict[str, Any]]:
    directory = exports_dir / "report"
    if not directory.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    for path in sorted(directory.glob("*.html"), key=lambda item: item.stat().st_mtime, reverse=True):
        if workspace_id:
            try:
                head = path.read_text(encoding="utf-8")[:20000]
            except OSError:
                continue
            match = re.search(r'<meta name="planttrace-workspace" content="([^"]*)"', head)
            if not match or match.group(1) != workspace_id:
                continue
        entry = {"name": path.name, "path": _display_path(path)}
        entry.update(_file_meta(path))
        entries.append(entry)
    return entries


def _review_entries(workspace_id: str | None = None, task_ids: set[str] | None = None) -> dict[str, Any]:
    path = PROJECT_ROOT / "reviews" / "failure_reviews.json"
    if not path.is_file():
        return {"available": False}
    try:
        report = read_json(path)
    except Exception:
        return {"available": False}
    report_workspace = report.get("workspace_id") if isinstance(report, dict) else None
    if workspace_id and report_workspace and report_workspace != workspace_id:
        return {
            "available": False,
            "workspace_id": workspace_id,
            "reason": f"当前工作空间没有失败案例复核记录（现有记录属于 {report_workspace}）",
        }
    cases = report.get("cases", []) if isinstance(report, dict) else []
    if workspace_id and not report_workspace and task_ids is not None:
        cases = [case for case in cases if case.get("task_id") in task_ids]
        if not cases:
            return {"available": False, "workspace_id": workspace_id, "reason": "当前工作空间没有失败案例复核记录"}
    by_label: dict[str, int] = {}
    by_resolution: dict[str, int] = {}
    for case in cases:
        label = str(case.get("human_label", "unknown"))
        by_label[label] = by_label.get(label, 0) + 1
        resolution = str(case.get("resolution", "unknown"))
        by_resolution[resolution] = by_resolution.get(resolution, 0) + 1
    return {
        "available": True,
        "workspace_id": report_workspace,
        "path": _display_path(path),
        "review_status": report.get("review_status"),
        "reviewed_by": report.get("reviewed_by"),
        "confirmed_by": report.get("confirmed_by"),
        "confirmed_at": report.get("confirmed_at"),
        "cases_total": len(cases),
        "replayable_total": sum(1 for case in cases if case.get("replayable")),
        "by_human_label": by_label,
        "by_resolution": by_resolution,
        "cases": [
            {
                "case_id": case.get("case_id"),
                "task_id": case.get("task_id"),
                "profile": case.get("profile"),
                "model": case.get("model"),
                "category": case.get("category"),
                "human_label": case.get("human_label"),
                "resolution": case.get("resolution"),
                "review_status": case.get("review_status"),
                "replayable": bool(case.get("replayable")),
            }
            for case in cases
        ],
    }


def build_data_view(
    root: Path | None = None,
    workspace_id: str | None = None,
    exports_dir: str | Path | None = None,
) -> dict[str, Any]:
    entry = get_workspace(workspace_id)
    manifest = read_json(entry["manifest_path"])
    tasks = workspace_tasks(entry["workspace_id"])
    task_ids = {task["task_id"] for task in tasks}
    titles = {task["task_id"]: task.get("title", task["task_id"]) for task in tasks}
    exports_path = Path(exports_dir) if exports_dir is not None else exports_root()

    provenance_value = manifest.get("provenance")
    provenance_path = resolve_project_path(provenance_value) if provenance_value else None
    provenance_data = None
    if provenance_path is not None and provenance_path.is_file():
        try:
            provenance_data = read_json(provenance_path)
        except Exception:
            provenance_data = None

    calibration = build_calibration_view(task_ids=task_ids, workspace_id=entry["workspace_id"])
    datasets = _dataset_entries(exports_path, task_ids, titles, entry["workspace_id"])
    benches = _bench_entries(exports_path, task_ids, titles, entry["workspace_id"])
    calibrations = _calibration_entries(exports_path, task_ids, calibration, entry["workspace_id"])
    reports = _report_entries(exports_path, entry["workspace_id"])
    reviews = _review_entries(entry["workspace_id"], task_ids)
    session_times: dict[str, str] = {}
    for dataset in datasets:
        session = dataset.get("session")
        if not session:
            continue
        timestamp = str(dataset.get("exported_at") or dataset.get("modified_at") or "")
        if session not in session_times or timestamp > session_times[session]:
            session_times[session] = timestamp
    latest_dataset_session = max(session_times, key=lambda item: session_times[item]) if session_times else None
    return {
        "generated_at": _now(),
        "workspace_id": entry["workspace_id"],
        "title": manifest.get("title", entry["workspace_id"]),
        "license": manifest.get("license"),
        "source": manifest.get("source"),
        "provenance": {
            "path": provenance_value,
            "available": provenance_data is not None,
            "data": provenance_data,
        },
        "datasets": datasets,
        "benches": benches,
        "calibrations": calibrations,
        "reports": reports,
        "reviews": reviews,
        "exports_dir": _display_path(exports_path),
        "summary": {
            "tasks_total": len(tasks),
            "datasets": len(datasets),
            "benches": len(benches),
            "calibrations": len(calibrations),
            "reports": len(reports),
            "latest_dataset_session": latest_dataset_session,
            "reviews_status": reviews.get("review_status") if reviews.get("available") else None,
            "reviews_total": reviews.get("cases_total", 0) if reviews.get("available") else 0,
        },
    }


def build_report_data(root: Path | None = None, workspace_id: str | None = None) -> dict[str, Any]:
    entry = get_workspace(workspace_id)
    active = entry["workspace_id"]
    return {
        "generated_at": _now(),
        "workspace_id": active,
        "overview": build_overview(root, active),
        "asset": build_asset_view(root=root, workspace_id=active),
        "tasks": build_tasks_view(root, active),
        "runs": build_runs_view(root, limit=20, workspace_id=active),
        "calibration": build_calibration_view(root, task_ids=_task_ids_for(active), workspace_id=active),
        "data": build_data_view(workspace_id=active),
        "settings": build_settings_view(active),
    }
