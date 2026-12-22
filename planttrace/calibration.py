from __future__ import annotations

import copy
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .core import list_tasks, run_task
from .utils import PROJECT_ROOT, read_json, workspace_id_from_snapshot, write_json
from .verify import verify_run


CASE_NAMES = ("positive", "alternative", "wrong", "partial")


def _output(workspace: Path, rel: str) -> dict[str, Any]:
    return read_json(workspace / rel)


def _write_output(workspace: Path, rel: str, data: dict[str, Any]) -> None:
    write_json(workspace / rel, data)


def _mutation(task_type: str, task: dict[str, Any], workspace: Path, case: str) -> None:
    if case == "positive":
        return
    first = task["required_outputs"][0]

    if task_type == "weekly_health_diagnosis":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = str(out.get("summary", "")) + "（已复核）"
            if isinstance(out.get("period"), dict):
                out["period"] = {
                    "start_date": out["period"].get("start", out["period"].get("start_date")),
                    "end_date": out["period"].get("end", out["period"].get("end_date")),
                }
            if out.get("recommendations"):
                out["recommendations"][0]["action"] = str(out["recommendations"][0].get("action", "")) + "并记录异常点检原因。"
        elif case == "wrong":
            out["overall_pass_rate"] = 1.0
            out["high_risk_modes"] = out.get("high_risk_modes", [])[:-1]
            out["recommendations"] = out.get("recommendations", [])[:-1]
        elif case == "partial":
            if out.get("high_risk_modes"):
                out["high_risk_modes"] = out["high_risk_modes"][:-1]
            elif out.get("stable_modes"):
                # Sparse data can legitimately have no high_risk skills. Still remove
                # evidence so this case cannot silently become a no-op.
                out["stable_modes"] = out["stable_modes"][:-1]
            out["recommendations"] = out.get("recommendations", [])[:-1]
        _write_output(workspace, first, out)
        return

    if task_type == "coverage_gap":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = str(out.get("summary", "")) + "（已复核）"
        elif case == "wrong":
            out["uncovered_modes"] = []
            out["covered_modes"] = []
        elif case == "partial":
            if out.get("covered_modes"):
                out["covered_modes"] = out["covered_modes"][1:]
            elif out.get("uncovered_modes"):
                out["uncovered_modes"] = out["uncovered_modes"][1:]
            else:
                out["summary"] = ""
        _write_output(workspace, first, out)
        return

    if task_type == "daily_health_update":
        state_path = workspace / "state/asset_profile.json"
        summary_path = workspace / "outputs/daily_health_summary.json"
        if case == "alternative":
            summary = read_json(summary_path)
            summary["summary"] = str(summary.get("summary", "")) + "（已复核）"
            write_json(summary_path, summary)
        elif case == "wrong":
            state = read_json(state_path)
            health_index = state.get("health_index", {})
            if health_index:
                key = sorted(health_index)[0]
                health_index[key] = round(min(1.0, float(health_index[key]) + 0.1), 6)
            write_json(state_path, state)
        elif case == "partial":
            summary = read_json(summary_path)
            summary["summary"] = ""
            write_json(summary_path, summary)
        return

    if task_type == "maintenance_plan":
        out = _output(workspace, first)
        if case == "alternative":
            for day in out.get("days", []):
                day["items"] = list(reversed(day.get("items", [])))
                for item in day["items"]:
                    item["activity"] = str(item.get("activity", "")) + "（调整顺序）"
        elif case == "wrong":
            out["days"] = []
            out["covered_high_risk_modes"] = []
            out["summary"] = ""
        elif case == "partial":
            weak_ids = [item["failure_mode_id"] for item in out.get("high_risk_modes", [])]
            if weak_ids:
                drop = weak_ids[0]
                for day in out.get("days", []):
                    day["items"] = [item for item in day.get("items", []) if item.get("failure_mode_id") != drop]
                    day["total_minutes"] = sum(int(item.get("minutes", 0)) for item in day.get("items", []))
            elif out.get("days"):
                # With no high_risk skills there is nothing to remove; drop a whole
                # planned day so the partial case still omits required work.
                out["days"] = out["days"][:-1]
        _write_output(workspace, first, out)
        return

    if task_type == "source_log_qc":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = str(out.get("summary", "")) + "（已复核）"
        elif case == "wrong":
            out["issues"] = []
            out["invalid_rows"] = 0
            out["valid_rows"] = out.get("total_rows", 0)
            out["valid_inspection_ids"] = []
        elif case == "partial":
            out["issues"] = out.get("issues", [])[1:]
        _write_output(workspace, first, out)
        return

    if task_type == "report_version":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = str(out.get("summary", "")) + "（已复核）"
            claims = out.get("claims", [])
            if claims:
                # Reformat wording but keep all required keywords so the alternative remains valid.
                out["claims"] = ["；".join(str(claim).rstrip("。") for claim in claims)]
        elif case == "wrong":
            out["latest_report"] = "weekly_equipment_report_2026-10-24.md"
            out["report_date"] = "2026-10-24"
            out["superseded_reports"] = []
        elif case == "partial":
            keywords = task.get("required_claim_keywords") or []
            claims = out.get("claims", [])
            if keywords and claims:
                target_keyword = keywords[-1]
                filtered = [claim for claim in claims if target_keyword not in str(claim)]
                if filtered == claims:
                    filtered = claims[:-1]
                out["claims"] = filtered
            elif claims:
                out["claims"] = claims[:-1]
        _write_output(workspace, first, out)
        return

    if task_type == "audit_countdown":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = str(out.get("summary", "")) + "（已复核）"
        elif case == "wrong":
            out["days_to_audit"] = 999
            out["maintenance_days_available"] = 998
            out["total_maintenance_minutes"] = 998 * int(out.get("maintenance_minutes_per_day", 0))
        elif case == "partial":
            out["audit_title"] = "其他审核/保养"
        _write_output(workspace, first, out)
        return

    if task_type == "manager_summary":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = str(out.get("summary", "")) + "（已复核）"
            out["manager_talking_points"] = [str(item) + "（已复核）" for item in out.get("manager_talking_points", [])]
            out["uncovered_modes"] = list(reversed(out.get("uncovered_modes", [])))
        elif case == "wrong":
            high_risk = out.get("high_risk_modes", [])
            if high_risk:
                drop = high_risk[0]["failure_mode_id"]
                out["high_risk_modes"] = high_risk[1:]
                out["next_week_focus"] = [item for item in out.get("next_week_focus", []) if item.get("failure_mode_id") != drop]
            elif out.get("uncovered_modes"):
                # Sparse windows can have no high_risk skills; omit an uncovered
                # skill instead so "wrong" remains a real negative example.
                out["uncovered_modes"] = out["uncovered_modes"][1:]
            elif out.get("manager_talking_points"):
                out["manager_talking_points"] = out["manager_talking_points"][:-1]
        elif case == "partial":
            if out.get("next_week_focus"):
                out["next_week_focus"] = out["next_week_focus"][1:]
            elif out.get("uncovered_modes"):
                out["uncovered_modes"] = out["uncovered_modes"][1:]
            elif out.get("manager_talking_points"):
                out["manager_talking_points"] = out["manager_talking_points"][:-1]
        _write_output(workspace, first, out)
        return

    if task_type == "maintenance_time_audit":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = "复核后：" + str(out.get("summary", ""))
        elif case == "wrong":
            out["total_duration_sec"] = int(out.get("total_duration_sec", 0)) + 1000
            out["slow_and_high_risk"] = []
        elif case == "partial":
            out["summary"] = ""
        _write_output(workspace, first, out)
        return

    if task_type == "report_fact_check":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = str(out.get("summary", "")) + "（已复核）"
            claims = out.get("report_claims", [])
            if claims:
                out["report_claims"] = ["；".join(str(claim).rstrip("。") for claim in claims)]
        elif case == "wrong":
            out["neglected_risks"] = []
            out["mentioned_failure_mode_ids"] = []
        elif case == "partial":
            out["report_predates_period"] = not bool(out.get("report_predates_period"))
        _write_output(workspace, first, out)
        return

    if task_type == "quality_goal_gap":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = "复核结论：" + str(out.get("summary", ""))
        elif case == "wrong":
            out["weighted_pass_rate"] = 1.0
            out["focus_modes"] = []
        elif case == "partial":
            out["summary"] = ""
        _write_output(workspace, first, out)
        return

    if task_type == "remediation_path":
        out = _output(workspace, first)
        if case == "alternative":
            out["summary"] = str(out.get("summary", "")) + "（已复核）"
        elif case == "wrong":
            sequence = list(out.get("remediation_sequence", []))
            if len(sequence) > 1:
                out["remediation_sequence"] = list(reversed(sequence))
            elif sequence:
                # Reversing a one-item path is a no-op. Drop the item instead.
                out["remediation_sequence"] = []
            else:
                out["total_targets"] = int(out.get("total_targets", 0)) + 1
        elif case == "partial":
            out["summary"] = ""
        _write_output(workspace, first, out)
        return

    raise ValueError(f"unsupported calibration task type: {task_type}")


def _required_output_bytes(workspace: Path, task: dict[str, Any]) -> dict[str, bytes]:
    snapshot: dict[str, bytes] = {}
    for rel in task.get("required_outputs", []):
        path = workspace / rel
        if path.is_file():
            snapshot[rel] = path.read_bytes()
    return snapshot


def _apply_calibration_case(task: dict[str, Any], workspace: Path, case: str) -> None:
    """Apply a calibration mutation and guarantee it is not a no-op.

    Sparse or degenerate outputs (empty high_risk-skill lists, a one-item learning
    path, etc.) can make a list-based mutation leave the file unchanged. A
    "wrong" or "partial" case that is identical to the positive output would
    silently prove nothing, so fall back to an unambiguous failure marker.
    """
    before = _required_output_bytes(workspace, task)
    _mutation(task["task_type"], task, workspace, case)
    after = _required_output_bytes(workspace, task)
    if case == "positive" or before != after:
        return

    first = task["required_outputs"][0]
    out = _output(workspace, first)
    if case == "alternative":
        summary = out.get("summary")
        if isinstance(summary, str):
            out["summary"] = summary + "（已复核）"
        else:
            out["calibration_note"] = "alternative"
    else:
        out["task_id"] = f"{out.get('task_id', '')}__calibration_{case}"
    _write_output(workspace, first, out)


def run_calibration(
    tasks: list[dict[str, Any]] | None = None,
    workspace_id: str | None = None,
) -> dict[str, Any]:
    tasks = tasks or list_tasks()
    if workspace_id is None:
        for task in tasks:
            workspace_id = task.get("workspace_id") or workspace_id_from_snapshot(task.get("workspace"))
            if workspace_id:
                break
    root = PROJECT_ROOT / "runs" / "_calibration" / uuid.uuid4().hex[:8]
    root.mkdir(parents=True, exist_ok=True)
    first_task = tasks[0] if tasks else {}
    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "workspace_id": workspace_id,
        "calibration_id": root.name,
        "session": root.name,
        "run_id": root.name,
        "license": first_task.get("license"),
        "provenance": first_task.get("provenance"),
        "source": first_task.get("source"),
        "cases": ["positive", "alternative", "wrong", "partial"],
        "tasks": [],
    }
    try:
        for task in tasks:
            base_dir = root / task["task_id"] / "base"
            run_task(task, base_dir, agent_name="reference")
            task_report: dict[str, Any] = {
                "task_id": task["task_id"],
                "task_type": task["task_type"],
                "workspace_id": task.get("workspace_id") or workspace_id,
                "cases": {},
            }
            for case in CASE_NAMES:
                case_dir = root / task["task_id"] / case
                shutil.copytree(base_dir, case_dir)
                _apply_calibration_case(task, case_dir / "workspace", case)
                result = verify_run(case_dir, task)
                task_report["cases"][case] = {
                    "passed": result["passed"],
                    "score": result["score"],
                    "failed_checks": [c["name"] for c in result["checks"] if not c["passed"]],
                }
            report["tasks"].append(task_report)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return report


def write_calibration_report(report: dict[str, Any], path: Path | None = None) -> Path:
    path = Path(path) if path else PROJECT_ROOT / "exports" / "calibration" / "calibration_report.json"
    write_json(path, report)
    return path
