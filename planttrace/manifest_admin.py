from __future__ import annotations

"""Validation helpers for editing manifests / uploading data through the UI."""

import csv
import io
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from .builder import TASK_TITLES
from .utils import PROJECT_ROOT, resolve_project_path, write_json


REQUIRED_PATH_KEYS = [
    "failure_mode_graph",
    "check_items",
    "logs_dir",
    "maintenance_history",
    "asset_profile",
    "inspection_standard",
    "reports_dir",
    "calendar",
    "incoming_logs",
]

PATH_KINDS = {
    "failure_mode_graph": "file",
    "check_items": "file",
    "logs_dir": "dir",
    "maintenance_history": "file",
    "asset_profile": "file",
    "inspection_standard": "file",
    "reports_dir": "dir",
    "calendar": "file",
    # Optional so a workspace may be built before its next pending-inspection file exists.
    "incoming_logs": "optional_file",
}

REQUIRED_TASK_FIELDS = {
    "weekly_health_diagnosis": ["period", "min_checks_for_risk", "risk_threshold", "stable_threshold"],
    "coverage_gap": ["as_of", "maintenance_window_days"],
    "daily_health_update": ["start_date", "end_date", "health_update_rate"],
    "maintenance_plan": ["period", "as_of", "days", "maintenance_minutes_per_day", "min_coverage"],
    "source_log_qc": ["as_of"],
    "report_version": ["as_of"],
    "audit_countdown": ["as_of"],
    "manager_summary": ["period", "as_of"],
    "maintenance_time_audit": ["period"],
    "report_fact_check": ["period", "as_of"],
    "quality_goal_gap": ["period", "as_of"],
    "remediation_path": ["period", "as_of"],
}

FLOAT_0_1_KEYS = {
    "risk_threshold",
    "stable_threshold",
    "health_update_rate",
    "health_threshold",
    "target_mode_pass_rate",
    "target_overall_pass_rate",
}
INT_MIN_0_KEYS = {"min_checks_for_risk", "maintenance_window_days"}
INT_MIN_1_KEYS = {"days", "maintenance_minutes_per_day", "min_coverage", "focus_mode_count"}
POSITIVE_NUMBER_KEYS = {"slow_avg_duration_sec"}


def _iso_date(value: Any) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _validate_date(value: Any, label: str, errors: list[str]) -> date | None:
    parsed = _iso_date(value)
    if parsed is None:
        errors.append(f"{label} 必须是 YYYY-MM-DD 格式的日期：{value!r}")
    return parsed


def _validate_period(value: Any, label: str, errors: list[str]) -> None:
    if not isinstance(value, dict):
        errors.append(f"{label} 必须是包含 start/end 的对象")
        return
    start = _validate_date(value.get("start"), f"{label}.start", errors)
    end = _validate_date(value.get("end"), f"{label}.end", errors)
    if start and end and start > end:
        errors.append(f"{label}: start 不能晚于 end")


def _validate_number(
    value: Any,
    label: str,
    errors: list[str],
    *,
    integer: bool = False,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | int | None:
    if isinstance(value, bool):
        errors.append(f"{label} 必须是数字：{value!r}")
        return None
    try:
        number = int(value) if integer else float(value)
    except (TypeError, ValueError):
        errors.append(f"{label} 必须是{'整数' if integer else '数字'}：{value!r}")
        return None
    if integer and float(value) != float(number):
        errors.append(f"{label} 必须是整数：{value!r}")
        return None
    if minimum is not None and number < minimum:
        errors.append(f"{label} 不能小于 {minimum}：{value!r}")
    if maximum is not None and number > maximum:
        errors.append(f"{label} 不能大于 {maximum}：{value!r}")
    return number


def _validate_relative_path(
    value: Any,
    snapshot: Path,
    label: str,
    errors: list[str],
    kind: str,
) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{label} 必须是非空字符串")
        return None
    candidate = Path(value)
    if candidate.is_absolute() or candidate.drive or candidate.root:
        errors.append(f"{label} 必须是相对 snapshot 的路径，不能使用绝对路径：{value}")
        return None
    target = (snapshot / candidate).resolve()
    if not target.is_relative_to(snapshot.resolve()):
        errors.append(f"{label} 越界：必须位于 snapshot 内：{value}")
        return None
    if kind == "file" and not target.is_file():
        errors.append(f"{label} 文件不存在：{value}")
    elif kind == "optional_file" and not target.is_file():
        # Missing optional files are allowed; enabled tasks that need them are
        # checked separately below.
        pass
    elif kind == "dir" and not target.is_dir():
        errors.append(f"{label} 目录不存在：{value}")
    return target


def _validate_task_params(
    family: str,
    cfg: dict[str, Any],
    label: str,
    errors: list[str],
    snapshot: Path,
) -> None:
    for key in REQUIRED_TASK_FIELDS.get(family, []):
        if key not in cfg:
            errors.append(f"{label} 缺少参数：{key}")
    if "period" in cfg:
        _validate_period(cfg.get("period"), f"{label}.period", errors)
    for key in ("as_of", "start_date", "end_date", "expected_date"):
        if key in cfg:
            _validate_date(cfg.get(key), f"{label}.{key}", errors)
    for key in FLOAT_0_1_KEYS:
        if key in cfg:
            _validate_number(cfg.get(key), f"{label}.{key}", errors, minimum=0, maximum=1)
    for key in INT_MIN_0_KEYS:
        if key in cfg:
            _validate_number(cfg.get(key), f"{label}.{key}", errors, integer=True, minimum=0)
    for key in INT_MIN_1_KEYS:
        if key in cfg:
            _validate_number(cfg.get(key), f"{label}.{key}", errors, integer=True, minimum=1)
    for key in POSITIVE_NUMBER_KEYS:
        if key in cfg:
            _validate_number(cfg.get(key), f"{label}.{key}", errors, minimum=0.000001)
    if "risk_threshold" in cfg and "stable_threshold" in cfg:
        try:
            if float(cfg["risk_threshold"]) > float(cfg["stable_threshold"]):
                errors.append(f"{label}: risk_threshold 不能大于 stable_threshold")
        except (TypeError, ValueError):
            pass
    keywords = cfg.get("required_claim_keywords")
    if keywords is not None:
        if not isinstance(keywords, list) or any(not isinstance(item, str) for item in keywords):
            errors.append(f"{label}.required_claim_keywords 必须是字符串数组")
    if family == "source_log_qc":
        input_file = cfg.get("input_file")
        if input_file is not None:
            target = _validate_relative_path(input_file, snapshot, f"{label}.input_file", errors, "optional_file")
            if cfg.get("enabled", True) and target is not None and not target.is_file():
                errors.append(f"{label}.input_file 文件不存在：{input_file}")


def validate_manifest(manifest: Any, manifest_path: str | Path) -> list[str]:
    errors: list[str] = []
    if not isinstance(manifest, dict):
        return ["manifest 必须是 JSON 对象"]
    manifest_path = Path(manifest_path)
    for key in ("workspace_id", "asset_id", "asset_type", "snapshot", "paths", "tasks"):
        if key not in manifest:
            errors.append(f"缺少字段：{key}")
    workspace_id = manifest.get("workspace_id")
    if not isinstance(workspace_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", workspace_id or ""):
        errors.append("workspace_id 只能包含字母、数字、下划线、点、连字符")
    for key in ("asset_id", "asset_type"):
        value = manifest.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{key} 必须是非空字符串")
    snapshot_path: Path | None = None
    snapshot = manifest.get("snapshot")
    if not isinstance(snapshot, str) or not snapshot.strip():
        errors.append("snapshot 必须是非空字符串")
    else:
        snapshot_path = resolve_project_path(snapshot)
        if not snapshot_path.is_dir():
            errors.append(f"snapshot 目录不存在：{snapshot}")
        elif not snapshot_path.resolve().is_relative_to(PROJECT_ROOT.resolve()):
            errors.append("snapshot 必须位于项目目录内")
    paths = manifest.get("paths")
    if not isinstance(paths, dict):
        errors.append("paths 必须是对象")
    else:
        for key in REQUIRED_PATH_KEYS:
            if key not in paths:
                errors.append(f"paths 缺少字段：{key}")
            elif not isinstance(paths[key], str) or not paths[key].strip():
                errors.append(f"paths.{key} 必须是非空字符串")
            elif snapshot_path is not None:
                _validate_relative_path(
                    paths[key],
                    snapshot_path,
                    f"paths.{key}",
                    errors,
                    PATH_KINDS.get(key, "file"),
                )
    tasks = manifest.get("tasks")
    if not isinstance(tasks, dict) or not tasks:
        errors.append("tasks 必须是非空对象")
    else:
        seen_ids: set[str] = set()
        for family, cfg in tasks.items():
            if family not in TASK_TITLES:
                errors.append(f"未知任务类型：{family}（可用：{', '.join(TASK_TITLES)}）")
                continue
            if not isinstance(cfg, dict):
                errors.append(f"tasks.{family} 必须是对象")
                continue
            enabled = cfg.get("enabled", True)
            if not isinstance(enabled, bool):
                errors.append(f"tasks.{family}.enabled 必须是布尔值")
                enabled = True
            task_id = cfg.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                errors.append(f"tasks.{family}.task_id 必须是非空字符串")
            elif not re.fullmatch(r"[A-Za-z0-9_.-]+", task_id):
                errors.append(f"tasks.{family}.task_id 只能包含字母、数字、下划线、点、连字符")
            elif task_id in seen_ids:
                errors.append(f"tasks.{family}.task_id 重复：{task_id}")
            else:
                seen_ids.add(task_id)
            if enabled:
                if not str(task_id or "").strip():
                    errors.append(f"启用的任务 {family} 需要 task_id")
                elif snapshot_path is not None:
                    _validate_task_params(family, cfg, f"tasks.{family}", errors, snapshot_path)
    # If source_log_qc is enabled, its input must exist even when input_file is
    # not overridden in the manifest.
    if snapshot_path is not None and isinstance(tasks, dict):
        anomaly = tasks.get("source_log_qc")
        if isinstance(anomaly, dict) and anomaly.get("enabled", True):
            input_rel = anomaly.get("input_file") or (paths.get("incoming_logs") if isinstance(paths, dict) else None)
            if input_rel:
                target = (snapshot_path / str(input_rel)).resolve()
                if not target.is_relative_to(snapshot_path.resolve()) or not target.is_file():
                    errors.append(f"source_log_qc 输入文件不存在或越界：{input_rel}")
    license_value = manifest.get("license")
    if license_value is not None and not isinstance(license_value, str):
        errors.append("license 必须是字符串")
    return errors


def save_manifest(manifest: dict[str, Any], manifest_path: str | Path) -> Path:
    path = Path(manifest_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, manifest)
    return path


def _validate_text_file(rel: str, content: str) -> tuple[int | None, list[str]]:
    """Validate uploaded file content by its destination path. Returns (rows, errors)."""
    suffix = Path(rel).suffix.lower()
    if suffix == ".json":
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            return None, [f"JSON 解析失败：{exc}"]
        if not isinstance(data, (dict, list)):
            return None, ["JSON 顶层必须是对象或数组"]
        return None, []
    if suffix == ".jsonl":
        rows = 0
        for line_no, line in enumerate(content.splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                return None, [f"第 {line_no} 行 JSONL 解析失败：{exc}"]
            if not isinstance(row, dict):
                return None, [f"第 {line_no} 行必须是 JSON 对象"]
            rows += 1
        if rows == 0:
            return None, ["JSONL 文件至少需要一行"]
        return rows, []
    if suffix == ".csv":
        reader = csv.reader(io.StringIO(content))
        rows = list(reader)
        if not rows or not rows[0]:
            return None, ["CSV 缺少表头"]
        header = [item.strip() for item in rows[0]]
        if rel.endswith("check_items.csv"):
            for key in ("check_id", "failure_mode_id", "failure_mode_name", "check_type", "severity", "max_score", "source"):
                if key not in header:
                    return None, [f"check_items.csv 缺少列：{key}"]
        elif rel.endswith("maintenance_history.csv"):
            for key in ("maintenance_id", "asset_id", "failure_mode_id", "performed_date", "action", "work_order_id"):
                if key not in header:
                    return None, [f"maintenance_history.csv 缺少列：{key}"]
        return len(rows) - 1, []
    if suffix in {".md", ".txt"}:
        if not content.strip():
            return None, ["文本内容不能为空"]
        return None, []
    return None, [f"不支持的文件类型：{suffix or '(无后缀)'}"]


def validate_upload(snapshot: Path, filename: str, content: str) -> tuple[Path | None, int | None, list[str]]:
    """Validate a UI data upload and return (target_path, rows, errors).

    Only snapshot input files used by PlantTrace tasks are writable:
    logs/*.jsonl, incoming/*.jsonl, maintenance_history.csv, check_items.csv,
    asset_profile.json, failure_mode_graph.json, inspection_standard/*.md, calendar/*.md,
    reports/*.md.
    """
    if not isinstance(filename, str) or not filename.strip():
        return None, None, ["filename 不能为空"]
    if not isinstance(content, str):
        return None, None, ["content 必须是文本"]
    if len(content.encode("utf-8")) > 4 * 1024 * 1024:
        return None, None, ["上传内容超过 4 MB 限制"]
    candidate = Path(filename)
    if candidate.is_absolute():
        return None, None, ["不允许绝对路径"]
    rel = candidate.as_posix()
    allowed = False
    if rel.startswith("logs/") and rel.endswith(".jsonl"):
        allowed = True
    elif rel.startswith("incoming/") and rel.endswith(".jsonl"):
        allowed = True
    elif rel in {"maintenance_history.csv", "check_items.csv", "asset_profile.json", "failure_mode_graph.json"}:
        allowed = True
    elif rel.startswith("inspection_standard/") and rel.endswith(".md"):
        allowed = True
    elif rel.startswith("calendar/") and rel.endswith(".md"):
        allowed = True
    elif rel.startswith("reports/") and rel.endswith(".md"):
        allowed = True
    if not allowed:
        return None, None, [
            "只允许上传：logs/*.jsonl、incoming/*.jsonl、maintenance_history.csv、check_items.csv、"
            "asset_profile.json、failure_mode_graph.json、inspection_standard/*.md、calendar/*.md、reports/*.md"
        ]
    snapshot = Path(snapshot).resolve()
    target = (snapshot / rel).resolve()
    if not target.is_relative_to(snapshot) or target == snapshot:
        return None, None, ["路径越界：文件必须位于工作空间快照内"]
    rows, errors = _validate_text_file(rel, content)
    if errors:
        return None, None, errors
    return target, rows, []


def write_upload(target: Path, content: str) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target.stat().st_size
