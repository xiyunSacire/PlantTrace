from __future__ import annotations

from pathlib import Path
from typing import Any

from .utils import PROJECT_ROOT, iso_now, read_json, read_jsonl, resolve_project_path, sha256_file, write_json


def _close(a: Any, b: Any, tol: float = 1e-6) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return False


def _as_int(value: Any, default: int = -1) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _close_optional(a: Any, b: Any, tol: float = 1e-6) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return _close(a, b, tol)


def _canonical_period(value: Any) -> Any:
    """Accept both {start,end} and {start_date,end_date} representations."""
    if isinstance(value, dict):
        return {
            "start": value.get("start", value.get("start_date")),
            "end": value.get("end", value.get("end_date")),
        }
    return value


def _add(checks: list[dict[str, Any]], name: str, ok: bool, detail: str = "") -> None:
    checks.append({"name": name, "passed": bool(ok), "detail": detail})


def _compare_update_list(actual: list[dict[str, Any]], expected: list[dict[str, Any]]) -> tuple[bool, str]:
    if len(actual) != len(expected):
        return False, f"length {len(actual)} != {len(expected)}"
    actual_by_id = {item.get("failure_mode_id"): item for item in actual}
    for exp in expected:
        sid = exp["failure_mode_id"]
        got = actual_by_id.get(sid)
        if got is None:
            return False, f"missing skill {sid}"
        for key in ("checks", "passed"):
            if int(got.get(key, -1)) != int(exp[key]):
                return False, f"{sid}.{key}: {got.get(key)} != {exp[key]}"
        for key in ("observed_pass_rate", "health_before", "health_after"):
            if not _close(got.get(key), exp[key], 1e-5):
                return False, f"{sid}.{key}: {got.get(key)} != {exp[key]}"
    return True, ""


def verify_run(run_dir: Path, task: dict[str, Any] | None = None) -> dict[str, Any]:
    run_dir = Path(run_dir)
    workspace = run_dir / "workspace"
    meta = read_json(run_dir / "run_meta.json")
    if task is None:
        from .core import load_task_for_meta

        task = load_task_for_meta(meta, run_dir)

    checks: list[dict[str, Any]] = []

    # ---- generic checks ----
    _add(checks, "run_meta exists", (run_dir / "run_meta.json").exists())
    _add(checks, "workspace exists", workspace.is_dir())
    trace_path = run_dir / "trajectory.jsonl"
    trace_rows = read_jsonl(trace_path) if trace_path.exists() else []
    _add(checks, "trajectory exists with steps", len(trace_rows) >= 3, f"steps={len(trace_rows)}")

    allowed_modified = set(task.get("allowed_modified", []))
    bad_inputs: list[str] = []
    for rel, expected_hash in meta.get("snapshot_files", {}).items():
        if rel in allowed_modified:
            continue
        path = workspace / rel
        if not path.exists():
            bad_inputs.append(f"missing:{rel}")
        elif sha256_file(path) != expected_hash:
            bad_inputs.append(f"changed:{rel}")
    _add(checks, "input files unchanged", not bad_inputs, "; ".join(bad_inputs[:5]))

    expected_path = resolve_project_path(task["reference"])
    expected = read_json(expected_path) if expected_path.exists() else None
    _add(checks, "hidden reference exists", expected is not None, str(expected_path))

    if expected is None:
        result = {
            "task_id": task["task_id"],
            "run_id": meta.get("run_id"),
            "verified_at": iso_now(),
            "passed": False,
            "score": 0.0,
            "checks": checks,
        }
        write_json(run_dir / "verification.json", result)
        return result

    # ---- task-specific checks ----
    if task["task_type"] == "weekly_health_diagnosis":
        _verify_weekly(checks, workspace, task, expected)
    elif task["task_type"] == "coverage_gap":
        _verify_coverage(checks, workspace, task, expected)
    elif task["task_type"] == "daily_health_update":
        _verify_daily(checks, workspace, task, expected)
    elif task["task_type"] == "maintenance_plan":
        _verify_maintenance_plan(checks, workspace, task, expected)
    elif task["task_type"] == "source_log_qc":
        _verify_anomaly(checks, workspace, task, expected)
    elif task["task_type"] == "report_version":
        _verify_report_version(checks, workspace, task, expected)
    elif task["task_type"] == "audit_countdown":
        _verify_audit_countdown(checks, workspace, task, expected)
    elif task["task_type"] == "manager_summary":
        _verify_manager_summary(checks, workspace, task, expected)
    elif task["task_type"] == "maintenance_time_audit":
        _verify_maintenance_time_audit(checks, workspace, task, expected)
    elif task["task_type"] == "report_fact_check":
        _verify_report_fact_check(checks, workspace, task, expected)
    elif task["task_type"] == "quality_goal_gap":
        _verify_quality_goal_gap(checks, workspace, task, expected)
    elif task["task_type"] == "remediation_path":
        _verify_remediation_path(checks, workspace, task, expected)
    else:
        _add(checks, "supported task type", False, task["task_type"])

    passed = all(item["passed"] for item in checks)
    result = {
        "task_id": task["task_id"],
        "run_id": meta.get("run_id"),
        "verified_at": iso_now(),
        "passed": passed,
        "score": sum(1 for item in checks if item["passed"]) / max(1, len(checks)),
        "checks": checks,
    }
    write_json(run_dir / "verification.json", result)
    return result


def _verify_weekly(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "weekly output exists", False, str(path))
        return
    _add(checks, "weekly output exists", True)
    out = read_json(path)
    _add(checks, "task_id matches", out.get("task_id") == expected["task_id"])
    _add(checks, "asset_id matches", out.get("asset_id") == expected["asset_id"])
    _add(checks, "asset_type matches", out.get("asset_type") == expected["asset_type"])
    _add(checks, "period matches", _canonical_period(out.get("period")) == expected["period"])
    _add(checks, "total_checks", out.get("total_checks") == expected["total_checks"])
    _add(checks, "total_passed", out.get("total_passed") == expected["total_passed"])
    _add(checks, "overall_pass_rate", _close(out.get("overall_pass_rate"), expected["overall_pass_rate"], 1e-4))

    # mode_stats: compare by failure_mode_id
    actual_stats = {item.get("failure_mode_id"): item for item in out.get("mode_stats", [])}
    stat_ok = True
    stat_detail = ""
    for exp in expected["mode_stats"]:
        got = actual_stats.get(exp["failure_mode_id"])
        if got is None:
            stat_ok = False
            stat_detail = f"missing {exp['failure_mode_id']}"
            break
        if int(got.get("checks", -1)) != exp["checks"] or int(got.get("passed", -1)) != exp["passed"]:
            stat_ok = False
            stat_detail = f"{exp['failure_mode_id']} counts"
            break
        if not _close(got.get("pass_rate"), exp["pass_rate"], 1e-4) or int(got.get("failed_count", -1)) != exp["failed_count"]:
            stat_ok = False
            stat_detail = f"{exp['failure_mode_id']} pass_rate/errors"
            break
    _add(checks, "mode_stats match", stat_ok and len(actual_stats) == len(expected["mode_stats"]), stat_detail)

    actual_weak = out.get("high_risk_modes", [])
    weak_ok = len(actual_weak) == len(expected["high_risk_modes"])
    weak_detail = ""
    if weak_ok:
        for got, exp in zip(actual_weak, expected["high_risk_modes"]):
            if got.get("failure_mode_id") != exp["failure_mode_id"]:
                weak_ok = False
                weak_detail = f"order/id {got.get('failure_mode_id')} != {exp['failure_mode_id']}"
                break
            for key in ("checks", "passed", "failed_count"):
                if int(got.get(key, -1)) != exp[key]:
                    weak_ok = False
                    weak_detail = f"{exp['failure_mode_id']}.{key}"
                    break
            if not weak_ok:
                break
            if not _close(got.get("pass_rate"), exp["pass_rate"], 1e-4):
                weak_ok = False
                weak_detail = f"{exp['failure_mode_id']}.pass_rate"
                break
            if got.get("evidence_dates") != exp["evidence_dates"]:
                weak_ok = False
                weak_detail = f"{exp['failure_mode_id']}.evidence_dates"
                break
            if not str(got.get("reason", "")).strip():
                weak_ok = False
                weak_detail = f"{exp['failure_mode_id']}.reason"
                break
    else:
        weak_detail = f"count {len(actual_weak)} != {len(expected['high_risk_modes'])}"
    _add(checks, "high_risk_modes match expected order", weak_ok, weak_detail)

    actual_strong = out.get("stable_modes", [])
    strong_ok = len(actual_strong) == len(expected["stable_modes"])
    strong_detail = ""
    if strong_ok:
        for got, exp in zip(actual_strong, expected["stable_modes"]):
            if got.get("failure_mode_id") != exp["failure_mode_id"]:
                strong_ok = False
                strong_detail = f"order/id {got.get('failure_mode_id')} != {exp['failure_mode_id']}"
                break
            for key in ("checks", "passed"):
                if int(got.get(key, -1)) != exp[key]:
                    strong_ok = False
                    strong_detail = f"{exp['failure_mode_id']}.{key}"
                    break
            if not strong_ok:
                break
            if not _close(got.get("pass_rate"), exp["pass_rate"], 1e-4):
                strong_ok = False
                strong_detail = f"{exp['failure_mode_id']}.pass_rate"
                break
    else:
        strong_detail = f"count {len(actual_strong)} != {len(expected['stable_modes'])}"
    _add(checks, "stable_modes match expected order", strong_ok, strong_detail)

    recs = out.get("recommendations", [])
    rec_by_id = {item.get("failure_mode_id"): item for item in recs if isinstance(item, dict)}
    rec_ok = True
    for exp in expected["high_risk_modes"]:
        item = rec_by_id.get(exp["failure_mode_id"])
        if item is None or not str(item.get("action", "")).strip():
            rec_ok = False
            break
    _add(checks, "recommendations cover high_risk skills", rec_ok)
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_coverage(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "coverage output exists", False, str(path))
        return
    _add(checks, "coverage output exists", True)
    out = read_json(path)
    _add(checks, "task_id matches", out.get("task_id") == expected["task_id"])
    _add(checks, "asset_id matches", out.get("asset_id") == expected["asset_id"])
    _add(checks, "as_of matches", out.get("as_of") == expected["as_of"])
    _add(checks, "maintenance_window_days matches", int(out.get("maintenance_window_days", -1)) == expected["maintenance_window_days"])

    actual = out.get("uncovered_modes", [])
    ok = len(actual) == len(expected["uncovered_modes"])
    detail = ""
    if ok:
        for got, exp in zip(actual, expected["uncovered_modes"]):
            for key in ("failure_mode_id", "last_performed", "days_since_maintenance", "priority"):
                if got.get(key) != exp[key]:
                    ok = False
                    detail = f"{exp['failure_mode_id']}.{key}: {got.get(key)} != {exp[key]}"
                    break
            if not ok:
                break
    else:
        detail = f"count {len(actual)} != {len(expected['uncovered_modes'])}"
    _add(checks, "uncovered_modes match expected order", ok, detail)

    actual_covered = {item.get("failure_mode_id"): item for item in out.get("covered_modes", [])}
    expected_covered = {item["failure_mode_id"]: item for item in expected["covered_modes"]}
    ok_covered = set(actual_covered) == set(expected_covered)
    detail = ""
    if ok_covered:
        for sid, exp in expected_covered.items():
            got = actual_covered[sid]
            for key in ("last_performed", "days_since_maintenance"):
                if got.get(key) != exp[key]:
                    ok_covered = False
                    detail = f"{sid}.{key}"
                    break
            if not ok_covered:
                break
    else:
        detail = f"ids {sorted(actual_covered)} != {sorted(expected_covered)}"
    _add(checks, "covered_modes match expected set", ok_covered, detail)
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_daily(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    summary_path = workspace / "outputs/daily_health_summary.json"
    final_path = workspace / "state/asset_profile.json"
    _add(checks, "daily summary exists", summary_path.exists())
    _add(checks, "final profile exists", final_path.exists())
    if not summary_path.exists() or not final_path.exists():
        return

    summary = read_json(summary_path)
    final = read_json(final_path)
    _add(checks, "summary non-empty", bool(str(summary.get("summary", "")).strip()))
    _add(checks, "health_update_rate matches", _close(summary.get("health_update_rate"), expected["health_update_rate"], 1e-9))
    _add(checks, "summary end_date matches", summary.get("end_date") == expected["end_date"])

    daily_results = summary.get("daily_results", [])
    _add(checks, "daily_results count", len(daily_results) == len(expected["days"]))
    ok_daily = len(daily_results) == len(expected["days"])
    detail = ""
    if ok_daily:
        for got, d in zip(daily_results, expected["days"]):
            if got.get("date") != d:
                ok_daily = False
                detail = f"date {got.get('date')} != {d}"
                break
            if not _compare_health_index(got.get("health_index", {}), expected["daily_health"][d]):
                ok_daily = False
                detail = f"{d} summary health_index"
                break
    _add(checks, "daily summary health_index matches", ok_daily, detail)

    # final profile
    _add(checks, "final profile last_updated", final.get("last_updated") == expected["end_date"])
    _add(checks, "final health_index matches", _compare_health_index(final.get("health_index", {}), expected["final_health"]))
    history = final.get("history", [])
    _add(checks, "final history count", len(history) == len(expected["days"]))
    hist_ok = len(history) == len(expected["days"])
    hist_detail = ""
    if hist_ok:
        for entry, d in zip(history, expected["days"]):
            if entry.get("date") != d:
                hist_ok = False
                hist_detail = f"history date {entry.get('date')} != {d}"
                break
            ok, detail = _compare_update_list(entry.get("updates", []), expected["daily_updates"][d])
            if not ok:
                hist_ok = False
                hist_detail = f"{d}: {detail}"
                break
    _add(checks, "history updates match", hist_ok, hist_detail)

    # daily state files
    daily_ok = True
    daily_detail = ""
    for d in expected["days"]:
        p = workspace / f"outputs/daily/state_{d}.json"
        if not p.exists():
            daily_ok = False
            daily_detail = f"missing {p.name}"
            break
        state = read_json(p)
        if state.get("last_updated") != d:
            daily_ok = False
            daily_detail = f"{d} last_updated"
            break
        if not _compare_health_index(state.get("health_index", {}), expected["daily_health"][d]):
            daily_ok = False
            daily_detail = f"{d} health_index"
            break
    _add(checks, "daily state files match", daily_ok, daily_detail)


def _compare_health_index(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    if set(actual) != set(expected):
        return False
    return all(_close(actual[key], expected[key], 1e-5) for key in expected)


def _verify_maintenance_plan(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "maintenance_plan output exists", False, str(path))
        return
    _add(checks, "maintenance_plan output exists", True)
    out = read_json(path)
    for field in ("task_id", "asset_id", "asset_type", "as_of", "plan_start", "plan_end", "maintenance_minutes_per_day", "min_coverage"):
        _add(checks, f"{field} matches", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    actual_weak = [item.get("failure_mode_id") for item in out.get("high_risk_modes", [])]
    _add(checks, "high_risk_modes set matches", set(actual_weak) == set(expected["high_risk_modes"]), f"{actual_weak} != {expected['high_risk_modes']}")

    weak_set = set(expected["high_risk_modes"])
    maintenance_minutes_per_day = int(expected["maintenance_minutes_per_day"])
    min_coverage = int(expected["min_coverage"])
    actual_days = out.get("days", [])
    days_ok = len(actual_days) == len(expected["days"])
    detail = ""
    counts: dict[str, int] = {sid: 0 for sid in weak_set}
    if days_ok:
        for day, exp_day in zip(actual_days, expected["days"]):
            if day.get("date") != exp_day:
                days_ok = False
                detail = f"date {day.get('date')} != {exp_day}"
                break
            items = day.get("items", [])
            total = 0
            for item in items:
                sid = item.get("failure_mode_id")
                if sid not in weak_set:
                    days_ok = False
                    detail = f"{exp_day}: non-high_risk skill {sid}"
                    break
                try:
                    minutes = int(item.get("minutes", 0))
                except (TypeError, ValueError):
                    minutes = 0
                if minutes <= 0 or not str(item.get("activity", "")).strip():
                    days_ok = False
                    detail = f"{exp_day}: invalid item"
                    break
                total += minutes
                counts[sid] = counts.get(sid, 0) + 1
            if not days_ok:
                break
            if total > maintenance_minutes_per_day:
                days_ok = False
                detail = f"{exp_day}: {total} minutes > {maintenance_minutes_per_day}"
                break
            if day.get("total_minutes") != total:
                days_ok = False
                detail = f"{exp_day}: total_minutes {day.get('total_minutes')} != {total}"
                break
    else:
        detail = f"days {len(actual_days)} != {len(expected['days'])}"
    _add(checks, "plan days and time budget valid", days_ok, detail)

    coverage_ok = bool(weak_set) and all(counts.get(sid, 0) >= min_coverage for sid in weak_set)
    _add(checks, "each high_risk skill covered enough", coverage_ok, str(counts))
    covered = {item.get("failure_mode_id"): item for item in out.get("covered_high_risk_modes", [])}
    covered_ok = weak_set.issubset(set(covered)) and all(
        int(covered[sid].get("sessions", 0)) >= min_coverage for sid in weak_set
    )
    _add(checks, "covered_high_risk_modes matches", covered_ok)
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_anomaly(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "anomaly output exists", False, str(path))
        return
    _add(checks, "anomaly output exists", True)
    out = read_json(path)
    for field in ("task_id", "asset_id", "asset_type", "as_of", "file", "expected_date"):
        _add(checks, f"{field} matches", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    for field in ("total_rows", "valid_rows", "invalid_rows"):
        _add(checks, f"{field} matches", int(out.get(field, -1)) == int(expected[field]))
    _add(checks, "valid_inspection_ids match", out.get("valid_inspection_ids") == expected["valid_inspection_ids"])

    def issue_key(item: dict[str, Any]) -> tuple[Any, ...]:
        return (item.get("line"), item.get("issue"), item.get("field"), item.get("inspection_id"))

    actual_issues = sorted(out.get("issues", []), key=issue_key)
    expected_issues = sorted(expected["issues"], key=issue_key)
    _add(checks, "issues match", [issue_key(item) for item in actual_issues] == [issue_key(item) for item in expected_issues])
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_report_version(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "report_version output exists", False, str(path))
        return
    _add(checks, "report_version output exists", True)
    out = read_json(path)
    for field in ("task_id", "asset_id", "asset_type", "as_of", "latest_report", "report_date"):
        _add(checks, f"{field} matches", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    _add(checks, "superseded_reports match", out.get("superseded_reports") == expected["superseded_reports"])
    claims = out.get("claims", [])
    joined = " ".join(str(item) for item in claims)
    keywords = expected.get("required_claim_keywords", [])
    keywords_ok = bool(claims) and all(keyword in joined for keyword in keywords)
    _add(checks, "claims contain required keywords", keywords_ok, f"claims={claims}")
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_audit_countdown(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "audit_countdown output exists", False, str(path))
        return
    _add(checks, "audit_countdown output exists", True)
    out = read_json(path)
    for field in (
        "task_id",
        "asset_id",
        "asset_type",
        "as_of",
        "audit_date",
        "audit_title",
        "days_to_audit",
        "maintenance_days_available",
        "maintenance_minutes_per_day",
        "total_maintenance_minutes",
    ):
        _add(checks, f"{field} matches", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_manager_summary(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "manager_summary output exists", False, str(path))
        return
    _add(checks, "manager_summary output exists", True)
    out = read_json(path)
    for field in ("task_id", "asset_id", "asset_type", "as_of"):
        _add(checks, f"{field} matches", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    _add(checks, "period matches", _canonical_period(out.get("period")) == expected["period"])
    _add(checks, "total_checks matches", out.get("total_checks") == expected["total_checks"])
    _add(checks, "total_passed matches", out.get("total_passed") == expected["total_passed"])
    _add(checks, "overall_pass_rate matches", _close(out.get("overall_pass_rate"), expected["overall_pass_rate"], 1e-4))
    actual_weak = [item.get("failure_mode_id") for item in out.get("high_risk_modes", [])]
    _add(checks, "high_risk skills match", actual_weak == expected["high_risk_mode_ids"])
    actual_strong = [item.get("failure_mode_id") for item in out.get("stable_modes", [])]
    _add(checks, "stable skills match", actual_strong == expected["stable_mode_ids"])
    actual_uncovered = [item.get("failure_mode_id") for item in out.get("uncovered_modes", [])]
    _add(checks, "uncovered skills match", set(actual_uncovered) == set(expected["uncovered_mode_ids"]))
    focus_ids = {item.get("failure_mode_id") for item in out.get("next_week_focus", [])}
    required_focus = set(expected["high_risk_mode_ids"]) | set(expected["uncovered_mode_ids"])
    _add(checks, "next_week_focus covers high_risk and uncovered", required_focus.issubset(focus_ids))
    talking = out.get("manager_talking_points", [])
    _add(checks, "manager_talking_points present", len(talking) >= 3 and all(str(item).strip() for item in talking))
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_maintenance_time_audit(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "maintenance_time_audit output exists", False, str(path))
        return
    _add(checks, "maintenance_time_audit output exists", True)
    out = read_json(path)
    for field in ("task_id", "asset_id", "asset_type", "period"):
        _add(checks, f"{field} matches", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    for field in ("total_checks", "total_passed"):
        _add(checks, f"{field} matches", _as_int(out.get(field)) == int(expected[field]))
    for field, tol in (("overall_pass_rate", 1e-4), ("total_duration_minutes", 1e-6), ("avg_duration_per_check_sec", 1e-6)):
        _add(checks, f"{field} matches", _close(out.get(field), expected[field], tol))
    _add(checks, "total_duration_sec matches", _as_int(out.get("total_duration_sec")) == int(expected["total_duration_sec"]))

    actual_skills = {
        item.get("failure_mode_id"): item for item in out.get("mode_time", []) if isinstance(item, dict)
    }
    expected_skills = {item["failure_mode_id"]: item for item in expected["mode_time"]}
    ok = set(actual_skills) == set(expected_skills)
    detail = ""
    if ok:
        for sid, exp in expected_skills.items():
            got = actual_skills[sid]
            for key in ("checks", "passed", "total_duration_sec"):
                if _as_int(got.get(key)) != int(exp[key]):
                    ok = False
                    detail = f"{sid}.{key}"
                    break
            if not ok:
                break
            for key, tol in (("pass_rate", 1e-4), ("avg_duration_sec", 1e-6), ("time_share", 1e-4)):
                if not _close(got.get(key), exp[key], tol):
                    ok = False
                    detail = f"{sid}.{key}"
                    break
            if not ok:
                break
            if not _close_optional(got.get("seconds_per_pass"), exp["seconds_per_pass"], 1e-6):
                ok = False
                detail = f"{sid}.seconds_per_pass"
                break
    else:
        detail = f"ids {sorted(actual_skills)} != {sorted(expected_skills)}"
    _add(checks, "mode_time matches", ok, detail)

    actual_days = out.get("day_duration", [])
    expected_days = expected["day_duration"]
    ok_days = len(actual_days) == len(expected_days)
    detail = ""
    if ok_days:
        for got, exp in zip(actual_days, expected_days):
            if not isinstance(got, dict) or got.get("date") != exp["date"]:
                ok_days = False
                detail = f"date {got.get('date') if isinstance(got, dict) else got} != {exp['date']}"
                break
            for key in ("checks", "passed", "total_duration_sec"):
                if _as_int(got.get(key)) != int(exp[key]):
                    ok_days = False
                    detail = f"{exp['date']}.{key}"
                    break
            if not ok_days:
                break
            for key, tol in (("pass_rate", 1e-4), ("avg_duration_sec", 1e-6)):
                if not _close(got.get(key), exp[key], tol):
                    ok_days = False
                    detail = f"{exp['date']}.{key}"
                    break
            if not ok_days:
                break
    else:
        detail = f"days {len(actual_days)} != {len(expected_days)}"
    _add(checks, "day_duration matches", ok_days, detail)

    _add(checks, "slow_modes match", out.get("slow_modes") == expected["slow_modes"])
    _add(checks, "slow_and_high_risk match", out.get("slow_and_high_risk") == expected["slow_and_high_risk"])
    for key in ("slowest_mode", "fastest_mode"):
        got = out.get(key) or {}
        exp = expected[key] or {}
        _add(
            checks,
            f"{key} matches",
            got.get("failure_mode_id") == exp.get("failure_mode_id") and _close(got.get("avg_duration_sec"), exp.get("avg_duration_sec"), 1e-6),
            f"{got} != {exp}",
        )
    _add(
        checks,
        "maintenance_minutes_by_mode matches",
        out.get("maintenance_minutes_by_mode") == expected["maintenance_minutes_by_mode"],
    )
    _add(checks, "maintenance_minutes_total matches", _as_int(out.get("maintenance_minutes_total")) == int(expected["maintenance_minutes_total"]))
    _add(checks, "maintenance_sessions matches", _as_int(out.get("maintenance_sessions")) == int(expected["maintenance_sessions"]))
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_report_fact_check(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "report_fact_check output exists", False, str(path))
        return
    _add(checks, "report_fact_check output exists", True)
    out = read_json(path)
    for field in ("task_id", "asset_id", "asset_type", "as_of", "period", "latest_report", "report_date"):
        _add(checks, f"{field} matches", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    _add(
        checks,
        "maintenance_window_days matches",
        _as_int(out.get("maintenance_window_days")) == int(expected["maintenance_window_days"]),
    )
    _add(
        checks,
        "report_predates_period matches",
        out.get("report_predates_period") is expected["report_predates_period"],
    )
    claims = out.get("report_claims", [])
    joined = " ".join(str(item) for item in claims)
    keywords = expected.get("required_claim_keywords", [])
    _add(
        checks,
        "report_claims contain required keywords",
        bool(claims) and all(keyword in joined for keyword in keywords),
        f"claims={claims}",
    )
    fresh = out.get("fresh_stats", {}) if isinstance(out.get("fresh_stats"), dict) else {}
    exp_fresh = expected["fresh_stats"]
    fresh_ok = (
        _as_int(fresh.get("total_checks")) == int(exp_fresh["total_checks"])
        and _as_int(fresh.get("total_passed")) == int(exp_fresh["total_passed"])
        and _close(fresh.get("overall_pass_rate"), exp_fresh["overall_pass_rate"], 1e-4)
    )
    _add(checks, "fresh_stats match", fresh_ok)

    actual_facts = {
        item.get("failure_mode_id"): item for item in out.get("mode_facts", []) if isinstance(item, dict)
    }
    expected_facts = {item["failure_mode_id"]: item for item in expected["mode_facts"]}
    ok = set(actual_facts) == set(expected_facts)
    detail = ""
    if ok:
        for sid, exp in expected_facts.items():
            got = actual_facts[sid]
            if not _close(got.get("pass_rate"), exp["pass_rate"], 1e-4):
                ok = False
                detail = f"{sid}.pass_rate"
                break
            for key in ("high_risk", "uncovered", "mentioned_in_report", "attention"):
                if bool(got.get(key)) is not bool(exp[key]):
                    ok = False
                    detail = f"{sid}.{key}"
                    break
            if not ok:
                break
    else:
        detail = f"ids {sorted(actual_facts)} != {sorted(expected_facts)}"
    _add(checks, "mode_facts match", ok, detail)

    for field in (
        "high_risk_mode_ids",
        "uncovered_mode_ids",
        "attention_failure_mode_ids",
        "mentioned_failure_mode_ids",
        "neglected_risks",
        "resolved_risks",
    ):
        _add(checks, f"{field} match", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_quality_goal_gap(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "quality_goal_gap output exists", False, str(path))
        return
    _add(checks, "quality_goal_gap output exists", True)
    out = read_json(path)
    for field in ("task_id", "asset_id", "asset_type", "as_of", "period"):
        _add(checks, f"{field} matches", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    _add(checks, "target_mode_pass_rate matches", _close(out.get("target_mode_pass_rate"), expected["target_mode_pass_rate"], 1e-9))
    _add(checks, "target_overall_pass_rate matches", _close(out.get("target_overall_pass_rate"), expected["target_overall_pass_rate"], 1e-9))
    _add(checks, "focus_mode_count matches", _as_int(out.get("focus_mode_count")) == int(expected["focus_mode_count"]))
    for field in ("weighted_pass_rate", "overall_gap", "total_weighted_gap"):
        _add(checks, f"{field} matches", _close(out.get(field), expected[field], 1e-4))
    _add(
        checks,
        "projected_weighted_pass_rate_if_targets_met matches",
        _close(out.get("projected_weighted_pass_rate_if_targets_met"), expected["projected_weighted_pass_rate_if_targets_met"], 1e-4),
    )

    actual_gaps = {
        item.get("failure_mode_id"): item for item in out.get("mode_gaps", []) if isinstance(item, dict)
    }
    expected_gaps = {item["failure_mode_id"]: item for item in expected["mode_gaps"]}
    ok = set(actual_gaps) == set(expected_gaps)
    detail = ""
    if ok:
        for sid, exp in expected_gaps.items():
            got = actual_gaps[sid]
            for key in ("checks", "passed", "extra_passes_needed", "priority_rank"):
                if _as_int(got.get(key)) != int(exp[key]):
                    ok = False
                    detail = f"{sid}.{key}"
                    break
            if not ok:
                break
            for key, tol in (
                ("criticality", 1e-9),
                ("pass_rate", 1e-4),
                ("health_index", 1e-9),
                ("gap", 1e-4),
                ("weighted_gap", 1e-4),
            ):
                if not _close(got.get(key), exp[key], tol):
                    ok = False
                    detail = f"{sid}.{key}"
                    break
            if not ok:
                break
    else:
        detail = f"ids {sorted(actual_gaps)} != {sorted(expected_gaps)}"
    _add(checks, "mode_gaps match", ok, detail)
    actual_order = [
        item.get("failure_mode_id") for item in out.get("mode_gaps", []) if isinstance(item, dict)
    ]
    _add(
        checks,
        "mode_gaps ordered by priority",
        actual_order == [item["failure_mode_id"] for item in expected["mode_gaps"]],
        f"{actual_order} != {[item['failure_mode_id'] for item in expected['mode_gaps']]}",
    )
    _add(checks, "focus_modes match", out.get("focus_modes") == expected["focus_modes"])
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))


def _verify_remediation_path(checks: list[dict[str, Any]], workspace: Path, task: dict[str, Any], expected: dict[str, Any]) -> None:
    path = workspace / task["required_outputs"][0]
    if not path.exists():
        _add(checks, "remediation_path output exists", False, str(path))
        return
    _add(checks, "remediation_path output exists", True)
    out = read_json(path)
    for field in ("task_id", "asset_id", "asset_type", "as_of", "period"):
        _add(checks, f"{field} matches", out.get(field) == expected[field], f"{out.get(field)} != {expected[field]}")
    for field in ("health_threshold", "risk_threshold", "stable_threshold"):
        _add(checks, f"{field} matches", _close(out.get(field), expected[field], 1e-9))
    _add(checks, "min_checks_for_risk matches", _as_int(out.get("min_checks_for_risk")) == int(expected["min_checks_for_risk"]))
    _add(checks, "high_risk_mode_ids match", out.get("high_risk_mode_ids") == expected["high_risk_mode_ids"])
    _add(checks, "prerequisite_gap_ids match", out.get("prerequisite_gap_ids") == expected["prerequisite_gap_ids"])
    _add(checks, "target_failure_mode_ids match", out.get("target_failure_mode_ids") == expected["target_failure_mode_ids"])
    _add(checks, "total_targets matches", _as_int(out.get("total_targets")) == int(expected["total_targets"]))

    actual_seq = out.get("remediation_sequence", [])
    expected_seq = expected["remediation_sequence"]
    ok = len(actual_seq) == len(expected_seq)
    detail = ""
    if ok:
        for got, exp in zip(actual_seq, expected_seq):
            if not isinstance(got, dict):
                ok = False
                detail = "non-object item"
                break
            for key in ("order", "failure_mode_id", "reason", "prerequisites", "blocked_by"):
                if got.get(key) != exp[key]:
                    ok = False
                    detail = f"{exp['failure_mode_id']}.{key}: {got.get(key)} != {exp[key]}"
                    break
            if not ok:
                break
            for key, tol in (("health_index", 1e-9), ("pass_rate", 1e-4), ("criticality", 1e-9)):
                if not _close(got.get(key), exp[key], tol):
                    ok = False
                    detail = f"{exp['failure_mode_id']}.{key}"
                    break
            if not ok:
                break
    else:
        detail = f"sequence length {len(actual_seq)} != {len(expected_seq)}"
    _add(checks, "remediation_sequence matches", ok, detail)
    _add(checks, "summary non-empty", bool(str(out.get("summary", "")).strip()))
