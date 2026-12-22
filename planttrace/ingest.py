from __future__ import annotations

"""Factory data ingestion framework (CSV / JSONL -> snapshot records).

The standard format is intentionally small and versionable:

- logs: date, failure_mode_id, check_id, passed, duration_sec, optional shift/attempt
- maintenance: date, failure_mode_id, action, duration_min, optional note

Records are validated against the workspace's failure-mode graph and check
items, then appended through the same entry path as UI entry. The ingestion
does not claim a real factory connection: callers must supply authorised files
or API payloads. The standard field mapping is minimal; a factory-specific ETL
adapter can normalise into this schema before calling this module.
"""

import csv
import io
import json
from pathlib import Path
from typing import Any

from .entry import MAX_LOGS, MAX_REVIEWS, apply_entry
from .utils import read_json

KINDS = ("logs", "maintenance")
FORMATS = ("csv", "jsonl", "json")
MAX_INGEST_RECORDS = MAX_LOGS


def _parse_bool(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y", "pass", "passed"}:
        return True
    if text in {"false", "0", "no", "n", "fail", "failed"}:
        return False
    return value


def _records_from_json(text: str) -> list[dict[str, Any]]:
    stripped = text.lstrip("\ufeff").strip()
    if not stripped:
        return []
    if stripped.startswith("["):
        data = json.loads(stripped)
        if not isinstance(data, list):
            raise ValueError("JSON 顶层必须是数组")
        return data
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(stripped.splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSONL 第 {line_number} 行解析失败：{exc}") from None
        if not isinstance(item, dict):
            raise ValueError(f"JSONL 第 {line_number} 行必须是对象")
        records.append(item)
    return records


def _records_from_csv(text: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("CSV 缺少表头")
    return [dict(row) for row in reader]


def parse_ingest(text: str, fmt: str, kind: str) -> list[dict[str, Any]]:
    fmt = str(fmt or "").lower()
    kind = str(kind or "").lower()
    if kind not in KINDS:
        raise ValueError("kind 必须是 logs 或 maintenance")
    if fmt not in FORMATS:
        raise ValueError("format 必须是 csv、jsonl 或 json")
    if fmt == "csv":
        records = _records_from_csv(text)
    else:
        records = _records_from_json(text)
    if not records:
        raise ValueError("接入文件没有记录")
    if len(records) > MAX_INGEST_RECORDS:
        raise ValueError(f"单次最多接入 {MAX_INGEST_RECORDS} 条记录（请分批）")
    return records


def _normalise_records(kind: str, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalised: list[dict[str, Any]] = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"records[{index}] 必须是对象")
        date_value = record.get("date")
        if date_value in (None, ""):
            raise ValueError(f"records[{index}].date 不能为空")
        mode_id = record.get("failure_mode_id")
        if mode_id in (None, ""):
            raise ValueError(f"records[{index}].failure_mode_id 不能为空")
        if kind == "logs":
            if record.get("check_id") in (None, ""):
                raise ValueError(f"records[{index}].check_id 不能为空")
            if record.get("passed") in (None, ""):
                raise ValueError(f"records[{index}].passed 不能为空")
            item: dict[str, Any] = {
                "date": str(date_value),
                "failure_mode_id": str(mode_id),
                "check_id": str(record.get("check_id")),
                "passed": _parse_bool(record.get("passed")),
                "duration_sec": record.get("duration_sec"),
            }
            if record.get("attempt") not in (None, ""):
                item["attempt"] = record.get("attempt")
            if record.get("shift") not in (None, ""):
                item["shift"] = str(record.get("shift"))
        else:
            if record.get("action") in (None, ""):
                raise ValueError(f"records[{index}].action 不能为空")
            if record.get("duration_min") in (None, ""):
                raise ValueError(f"records[{index}].duration_min 不能为空")
            item = {
                "date": str(date_value),
                "failure_mode_id": str(mode_id),
                "action": str(record.get("action")),
                "duration_min": record.get("duration_min"),
                "note": str(record.get("note") or "factory ingestion"),
            }
        normalised.append(item)
    return normalised


def ingest_records(
    entry: dict[str, Any],
    kind: str,
    records: list[dict[str, Any]],
    *,
    align_manifest: bool = False,
    rebuild: bool = True,
) -> dict[str, Any]:
    kind = str(kind or "").lower()
    if kind not in KINDS:
        raise ValueError("kind 必须是 logs 或 maintenance")
    if not isinstance(records, list) or not records:
        raise ValueError("至少需要一条记录")
    if len(records) > MAX_INGEST_RECORDS:
        raise ValueError(f"单次最多接入 {MAX_INGEST_RECORDS} 条记录（请分批）")
    manifest = read_json(entry["manifest_path"])
    asset_id = str(manifest.get("asset_id"))
    for index, record in enumerate(records):
        if isinstance(record, dict) and record.get("asset_id") not in (None, "") and str(record["asset_id"]) != asset_id:
            raise ValueError(f"records[{index}].asset_id 不匹配：{record['asset_id']} != {asset_id}")
    normalised = _normalise_records(kind, records)
    dates = sorted({str(item["date"]) for item in normalised})
    payload: dict[str, Any] = {
        "workspace": entry["workspace_id"],
        "asset_id": asset_id,
        "start_date": dates[0],
        "end_date": dates[-1],
        "align_manifest": bool(align_manifest),
        "rebuild": bool(rebuild),
        "source": "factory_ingest",
        "work_order_prefix": "WO-FACTORY",
        "maintenance_work_order_prefix": "WO-M-FACTORY",
    }
    payload["logs" if kind == "logs" else "reviews"] = normalised
    result = apply_entry(entry, payload)
    return {
        **result,
        "kind": kind,
        "format": "records",
        "records_received": len(records),
        "source": "factory_ingest",
    }


def ingest_text(
    entry: dict[str, Any],
    kind: str,
    fmt: str,
    text: str,
    *,
    align_manifest: bool = False,
    rebuild: bool = True,
) -> dict[str, Any]:
    records = parse_ingest(text, fmt, kind)
    result = ingest_records(entry, kind, records, align_manifest=align_manifest, rebuild=rebuild)
    result["format"] = str(fmt).lower()
    return result


def ingest_file(
    entry: dict[str, Any],
    path: str | Path,
    kind: str,
    fmt: str | None = None,
    *,
    align_manifest: bool = False,
    rebuild: bool = True,
) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"file not found: {file_path}")
    if fmt is None:
        suffix = file_path.suffix.lower()
        fmt = "csv" if suffix == ".csv" else "jsonl"
    text = file_path.read_text(encoding="utf-8-sig")
    result = ingest_text(entry, kind, fmt, text, align_manifest=align_manifest, rebuild=rebuild)
    result["file"] = str(file_path)
    return result
