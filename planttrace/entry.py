from __future__ import annotations

"""Guided data-entry helpers for the developer-mode Web UI.

The UI collects a small form (period, inspection rows, optional maintenance
rows) and posts it to ``/api/entry``. This module validates the payload against
the workspace failure-mode graph and check-item list, appends logs and
maintenance records, optionally aligns task windows and rebuilds tasks.
"""

import copy
import csv
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .builder import build_from_manifest
from .manifest_admin import validate_manifest
from .utils import resolve_project_path, write_json


MAX_LOGS = 500
MAX_REVIEWS = 200
PERIOD_FAMILIES = {
    "weekly_health_diagnosis",
    "maintenance_plan",
    "manager_summary",
    "maintenance_time_audit",
    "report_fact_check",
    "quality_goal_gap",
    "remediation_path",
}
AS_OF_FAMILIES = {
    "coverage_gap",
    "maintenance_plan",
    "report_version",
    "audit_countdown",
    "manager_summary",
    "report_fact_check",
    "quality_goal_gap",
    "remediation_path",
}
REVIEW_FIELDS = [
    "maintenance_id",
    "asset_id",
    "failure_mode_id",
    "performed_date",
    "action",
    "work_order_id",
    "duration_min",
    "note",
]


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _load_manifest(entry: dict[str, Any]) -> dict[str, Any]:
    with Path(entry["manifest_path"]).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _snapshot(manifest: dict[str, Any]) -> Path:
    return resolve_project_path(manifest["snapshot"])


def _skill_nodes(snapshot: Path, manifest: dict[str, Any]) -> list[dict[str, Any]]:
    graph = json.loads((snapshot / manifest["paths"]["failure_mode_graph"]).read_text(encoding="utf-8"))
    return list(graph.get("nodes", []))


def build_entry_options(entry: dict[str, Any]) -> dict[str, Any]:
    """Return the menus and defaults needed by the guided data-entry form."""
    manifest = _load_manifest(entry)
    paths = manifest["paths"]
    snapshot = _snapshot(manifest)
    nodes = _skill_nodes(snapshot, manifest)
    failure_mode_ids = {node["failure_mode_id"] for node in nodes}
    questions = [
        {
            "check_id": row["check_id"],
            "failure_mode_id": row["failure_mode_id"],
            "failure_mode_name": row.get("failure_mode_name", ""),
            "check_type": row.get("check_type", ""),
            "severity": row.get("severity", ""),
            "max_score": row.get("max_score", "100"),
        }
        for row in _read_csv(snapshot / paths["check_items"])
        if row.get("failure_mode_id") in failure_mode_ids
    ]
    profile = json.loads((snapshot / paths["asset_profile"]).read_text(encoding="utf-8"))
    log_dates: list[str] = []
    log_count = 0
    logs_dir = snapshot / paths["logs_dir"]
    if logs_dir.is_dir():
        for path in sorted(logs_dir.glob("*.jsonl")):
            log_dates.append(path.stem)
            log_count += sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    review_count = 0
    review_path = snapshot / paths["maintenance_history"]
    if review_path.is_file():
        review_count = len(_read_csv(review_path))
    today = date.today()
    default_start = today - timedelta(days=6)
    return {
        "workspace_id": entry["workspace_id"],
        "title": manifest.get("title", entry["workspace_id"]),
        "asset_type": manifest.get("asset_type"),
        "asset_type_label": manifest.get("asset_type_label", manifest.get("asset_type")),
        "asset_id": manifest.get("asset_id"),
        "asset_name": manifest.get("asset_name") or profile.get("asset_name"),
        "license": manifest.get("license"),
        "skills": [
            {
                "failure_mode_id": node["failure_mode_id"],
                "name": node["name"],
                "subsystem": node.get("subsystem", ""),
                "check_type": node.get("check_type", ""),
            }
            for node in nodes
        ],
        "questions": questions,
        "dates_default": {"start": default_start.isoformat(), "end": today.isoformat()},
        "today": today.isoformat(),
        "now": datetime.now().astimezone().replace(microsecond=0).isoformat(),
        "maintenance_actions": ["定期保养", "异常复盘", "更换部件", "其他"],
        "existing": {
            "logs": log_count,
            "reviews": review_count,
            "log_dates": log_dates,
        },
        "notes": "开始日期可为任意过去日期，结束日期不得晚于当前时间；默认近 7 天。录入会追加到当前工作空间的 snapshot；默认同时对齐任务时间窗口并重建 tasks/reference。",
    }


def _next_unique_id(prefix: str, day: date, seq: int, used: set[str]) -> tuple[str, int]:
    compact = day.strftime("%Y%m%d")
    while True:
        seq += 1
        candidate = f"{prefix}{compact}{seq:03d}"
        if candidate not in used:
            used.add(candidate)
            return candidate, seq


def _append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    needs_newline = False
    if path.exists() and path.stat().st_size > 0:
        needs_newline = not path.read_bytes().endswith(b"\n")
    with path.open("a", encoding="utf-8") as handle:
        if needs_newline:
            handle.write("\n")
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _append_reviews(path: Path, rows: list[dict[str, Any]]) -> None:
    existing_rows: list[dict[str, str]] = []
    header: list[str] = []
    if path.is_file() and path.stat().st_size > 0:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            header = list(reader.fieldnames or [])
            existing_rows = [dict(row) for row in reader]
    if not header:
        header = list(REVIEW_FIELDS)
    for row in rows:
        existing_rows.append({key: str(row.get(key, "")) for key in header})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        for row in existing_rows:
            writer.writerow({key: row.get(key, "") for key in header})


def _validate_payload(
    entry: dict[str, Any],
    manifest: dict[str, Any],
    payload: dict[str, Any],
) -> dict[str, Any]:
    errors: list[str] = []
    workspace_id = payload.get("workspace")
    if workspace_id and workspace_id != entry["workspace_id"]:
        errors.append(f"workspace 不匹配：{workspace_id} != {entry['workspace_id']}")
    asset_id = manifest.get("asset_id")
    requested_asset = payload.get("asset_id")
    if requested_asset and str(requested_asset) != str(asset_id):
        errors.append(f"asset_id 不匹配：{requested_asset} != {asset_id}")
    start = _parse_date(payload.get("start_date"))
    end = _parse_date(payload.get("end_date"))
    if start is None:
        errors.append("start_date 必须是 YYYY-MM-DD")
    if end is None:
        errors.append("end_date 必须是 YYYY-MM-DD")
    today = date.today()
    if start and start > today:
        errors.append(f"start_date 不能晚于当前日期（{today.isoformat()}）")
    if end and end > today:
        errors.append(f"end_date 不能晚于当前日期（{today.isoformat()}）")
    if start and end:
        if end < start:
            errors.append("end_date 不能早于 start_date")

    snapshot = _snapshot(manifest)
    nodes = _skill_nodes(snapshot, manifest)
    failure_mode_ids = {node["failure_mode_id"] for node in nodes}
    check_rows = _read_csv(snapshot / manifest["paths"]["check_items"])
    q_skill = {row["check_id"]: row for row in check_rows}

    logs_payload = payload.get("logs", [])
    reviews_payload = payload.get("reviews", [])
    if not isinstance(logs_payload, list):
        errors.append("logs 必须是数组")
        logs_payload = []
    if not isinstance(reviews_payload, list):
        errors.append("reviews 必须是数组")
        reviews_payload = []
    if len(logs_payload) > MAX_LOGS:
        errors.append(f"logs 最多 {MAX_LOGS} 条")
    if len(reviews_payload) > MAX_REVIEWS:
        errors.append(f"reviews 最多 {MAX_REVIEWS} 条")
    if not logs_payload and not reviews_payload:
        errors.append("至少录入一条点检记录或保养/复检记录")

    clean_logs: list[dict[str, Any]] = []
    for index, item in enumerate(logs_payload):
        label = f"logs[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{label} 必须是对象")
            continue
        day = _parse_date(item.get("date"))
        if day is None:
            errors.append(f"{label}.date 必须是 YYYY-MM-DD")
        elif start and end and not (start <= day <= end):
            errors.append(f"{label}.date 超出本次录入范围：{item.get('date')}")
        failure_mode_id = item.get("failure_mode_id")
        if failure_mode_id not in failure_mode_ids:
            errors.append(f"{label}.failure_mode_id 不存在：{failure_mode_id}")
        check_id = item.get("check_id")
        question = q_skill.get(check_id)
        if question is None:
            errors.append(f"{label}.check_id 不存在于点检项清单：{check_id}")
        elif failure_mode_id in failure_mode_ids and str(question.get("failure_mode_id")) != str(failure_mode_id):
            errors.append(f"{label}: 点检项 {check_id} 属于 {question.get('failure_mode_id')}，与所选故障模式 {failure_mode_id} 不一致")
        passed = item.get("passed")
        if not isinstance(passed, bool):
            errors.append(f"{label}.passed 必须是布尔值 true/false")
        try:
            time_spent = int(float(item.get("duration_sec")))
        except (TypeError, ValueError):
            time_spent = -1
            errors.append(f"{label}.duration_sec 必须是正整数（秒）")
        if time_spent != -1 and not (1 <= time_spent <= 3600):
            errors.append(f"{label}.duration_sec 需在 1..3600 秒之间")
        try:
            attempt = int(item.get("attempt", 1))
        except (TypeError, ValueError):
            attempt = -1
            errors.append(f"{label}.attempt 必须是整数")
        if attempt != -1 and attempt < 1:
            errors.append(f"{label}.attempt 必须 >= 1")
        if day and failure_mode_id in failure_mode_ids and question is not None and isinstance(passed, bool) and time_spent != -1:
            max_score = float(question.get("max_score") or 1.0)
            clean_logs.append(
                {
                    "date": day.isoformat(),
                    "check_id": check_id,
                    "failure_mode_id": failure_mode_id,
                    "passed": passed,
                    "score": max_score if passed else 0.0,
                    "max_score": max_score,
                    "duration_sec": time_spent,
                    "attempt": max(1, attempt),
                    "shift": str(item.get("shift") or "早班").strip() or "早班",
                }
            )

    clean_reviews: list[dict[str, Any]] = []
    for index, item in enumerate(reviews_payload):
        label = f"reviews[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{label} 必须是对象")
            continue
        day = _parse_date(item.get("date"))
        if day is None:
            errors.append(f"{label}.date 必须是 YYYY-MM-DD")
        elif start and end and not (start <= day <= end):
            errors.append(f"{label}.date 超出本次录入范围：{item.get('date')}")
        failure_mode_id = item.get("failure_mode_id")
        if failure_mode_id not in failure_mode_ids:
            errors.append(f"{label}.failure_mode_id 不存在：{failure_mode_id}")
        action = str(item.get("action") or "").strip()
        if not action:
            errors.append(f"{label}.action 不能为空")
        try:
            duration = int(float(item.get("duration_min")))
        except (TypeError, ValueError):
            duration = -1
            errors.append(f"{label}.duration_min 必须是正整数（分钟）")
        if duration != -1 and not (1 <= duration <= 600):
            errors.append(f"{label}.duration_min 需在 1..600 分钟之间")
        if day and failure_mode_id in failure_mode_ids and action and duration != -1:
            clean_reviews.append(
                {
                    "date": day.isoformat(),
                    "failure_mode_id": failure_mode_id,
                    "action": action,
                    "duration_min": duration,
                    "note": str(item.get("note") or "manual entry"),
                }
            )

    if errors:
        raise ValueError("；".join(errors[:12]))
    source = str(payload.get("source") or "ui_entry").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}", source):
        raise ValueError("source 必须为 1–48 位字母、数字、下划线、点或连字符。")
    work_order_prefix = str(payload.get("work_order_prefix") or "WO-UI").strip()
    maintenance_prefix = str(payload.get("maintenance_work_order_prefix") or "WO-M-UI").strip()
    for field, value in (("work_order_prefix", work_order_prefix), ("maintenance_work_order_prefix", maintenance_prefix)):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}", value):
            raise ValueError(f"{field} 必须为 1–48 位字母、数字、下划线、点或连字符。")
    return {
        "start": start,
        "end": end,
        "logs": clean_logs,
        "reviews": clean_reviews,
        "align_manifest": bool(payload.get("align_manifest", True)),
        "rebuild": bool(payload.get("rebuild", True)),
        "person": str(asset_id),
        "source": source,
        "work_order_prefix": work_order_prefix,
        "maintenance_work_order_prefix": maintenance_prefix,
    }


def align_manifest_dates(manifest: dict[str, Any], start: date, end: date) -> dict[str, Any]:
    """Public helper: return a copy with task time windows aligned to ``start..end``."""
    return _aligned_manifest(manifest, start, end)


def _aligned_manifest(manifest: dict[str, Any], start: date, end: date) -> dict[str, Any]:
    updated = copy.deepcopy(manifest)
    start_value = start.isoformat()
    end_value = end.isoformat()
    for family, cfg in updated.get("tasks", {}).items():
        if not isinstance(cfg, dict) or not cfg.get("enabled", True):
            continue
        if family in PERIOD_FAMILIES and isinstance(cfg.get("period"), dict):
            cfg["period"] = {"start": start_value, "end": end_value}
        if family in AS_OF_FAMILIES:
            cfg["as_of"] = end_value
        if family == "daily_health_update":
            cfg["start_date"] = start_value
            cfg["end_date"] = end_value
    return updated


def apply_entry(entry: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and append logs/reviews, optionally align manifest and rebuild tasks."""
    if not isinstance(payload, dict):
        raise ValueError("请求体必须是 JSON 对象")
    manifest = _load_manifest(entry)
    cleaned = _validate_payload(entry, manifest, payload)
    start: date = cleaned["start"]
    end: date = cleaned["end"]
    snapshot = _snapshot(manifest)
    paths = manifest["paths"]
    manifest_path = Path(entry["manifest_path"])
    asset_id = str(manifest["asset_id"])

    aligned = manifest
    if cleaned["align_manifest"]:
        aligned = _aligned_manifest(manifest, start, end)
        errors = validate_manifest(aligned, manifest_path)
        if errors:
            raise ValueError("对齐后的 manifest 校验失败：" + "；".join(errors[:6]))

    # generate unique ids and rows
    used_inspection_ids: set[str] = set()
    logs_dir = snapshot / paths["logs_dir"]
    if logs_dir.is_dir():
        for path in logs_dir.glob("*.jsonl"):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("inspection_id"):
                    used_inspection_ids.add(str(row["inspection_id"]))
    used_maintenance_ids: set[str] = set()
    review_path = snapshot / paths["maintenance_history"]
    if review_path.is_file():
        for row in _read_csv(review_path):
            if row.get("maintenance_id"):
                used_maintenance_ids.add(str(row["maintenance_id"]))

    log_sequences: dict[date, int] = defaultdict(int)
    new_logs_by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    new_inspection_ids: list[str] = []
    for item in cleaned["logs"]:
        day = date.fromisoformat(item["date"])
        inspection_id, log_sequences[day] = _next_unique_id("EI", day, log_sequences[day], used_inspection_ids)
        row = {
            "inspection_id": inspection_id,
            "asset_id": asset_id,
            "date": item["date"],
            "check_id": item["check_id"],
            "failure_mode_id": item["failure_mode_id"],
            "passed": item["passed"],
            "score": item["score"],
            "max_score": item["max_score"],
            "duration_sec": item["duration_sec"],
            "attempt": item["attempt"],
            "shift": item.get("shift") or "早班",
            "work_order_id": f"{cleaned['work_order_prefix']}-{inspection_id}",
            "source": cleaned["source"],
        }
        new_logs_by_date[item["date"]].append(row)
        new_inspection_ids.append(inspection_id)

    review_sequences: dict[date, int] = defaultdict(int)
    new_reviews: list[dict[str, Any]] = []
    new_maintenance_ids: list[str] = []
    for item in cleaned["reviews"]:
        day = date.fromisoformat(item["date"])
        maintenance_id, review_sequences[day] = _next_unique_id("EM", day, review_sequences[day], used_maintenance_ids)
        new_reviews.append(
            {
                "maintenance_id": maintenance_id,
                "asset_id": asset_id,
                "failure_mode_id": item["failure_mode_id"],
                "performed_date": item["date"],
                "action": item["action"],
                "work_order_id": f"{cleaned['maintenance_work_order_prefix']}-{maintenance_id}",
                "duration_min": item["duration_min"],
                "note": item["note"],
            }
        )
        new_maintenance_ids.append(maintenance_id)

    # write data; manifest is saved only after validation succeeded above
    for day_value in sorted(new_logs_by_date):
        _append_jsonl(logs_dir / f"{day_value}.jsonl", new_logs_by_date[day_value])
    if new_reviews:
        _append_reviews(review_path, new_reviews)
    if cleaned["align_manifest"]:
        write_json(manifest_path, aligned)

    rebuilt: list[str] = []
    if cleaned["rebuild"]:
        from .builder import build_from_manifest

        built = build_from_manifest(
            manifest_path,
            tasks_dir=entry["tasks_dir"],
            reference_dir=entry["reference_dir"],
        )
        rebuilt = list(built["tasks"])

    dates = sorted({item["date"] for item in cleaned["logs"]} | {item["date"] for item in cleaned["reviews"]})
    return {
        "ok": True,
        "workspace_id": entry["workspace_id"],
        "asset_id": asset_id,
        "logs_added": len(new_inspection_ids),
        "reviews_added": len(new_maintenance_ids),
        "dates": dates,
        "inspection_ids": new_inspection_ids,
        "maintenance_ids": new_maintenance_ids,
        "manifest_aligned": cleaned["align_manifest"],
        "tasks_rebuilt": len(rebuilt),
        "summary": (
            f"已写入 {len(new_inspection_ids)} 条点检记录、{len(new_maintenance_ids)} 条保养/复检记录"
            + ("；任务时间窗口已对齐" if cleaned["align_manifest"] else "")
            + (f"，并重建 {len(rebuilt)} 个任务" if rebuilt else "")
            + "。"
        ),
    }
