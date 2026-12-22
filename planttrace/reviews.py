from __future__ import annotations

"""Manual review records for real model failures + replay against the verifier."""

import shutil
from pathlib import Path
from typing import Any

from .core import load_task, run_task
from .failures import CATEGORY_LABELS
from .utils import PROJECT_ROOT, read_json, write_json
from .verify import verify_run


REVIEWS_DIR = PROJECT_ROOT / "reviews"
REVIEWS_FILE = REVIEWS_DIR / "failure_reviews.json"

HUMAN_LABEL_LABELS = {
    "model_error": "模型真实错误",
    "instruction_gap": "指令不充分（已/可修复）",
    "output_truncated": "输出被截断",
    "output_parse_error": "输出解析/结构失败",
    "environment_or_verifier": "环境或评分故障",
}

RESOLUTION_LABELS = {
    "fixed_prompt": "已补提示词",
    "fixed_config": "已调整模型/配置参数",
    "kept_as_failure_sample": "保留为失败样例",
    "needs_verifier_review": "需复核验证器",
}


def load_reviews(path: str | Path | None = None) -> dict[str, Any]:
    path = Path(path) if path is not None else REVIEWS_FILE
    data = read_json(path)
    if not isinstance(data, dict):
        raise ValueError("failure_reviews.json must be an object")
    return data


def summarize_cases(cases: list[dict[str, Any]]) -> dict[str, Any]:
    by_category: dict[str, int] = {}
    by_label: dict[str, int] = {}
    by_resolution: dict[str, int] = {}
    replayable = 0
    for case in cases:
        category = str(case.get("category", "unknown"))
        by_category[category] = by_category.get(category, 0) + 1
        label = str(case.get("human_label", "unknown"))
        by_label[label] = by_label.get(label, 0) + 1
        resolution = str(case.get("resolution", "unknown"))
        by_resolution[resolution] = by_resolution.get(resolution, 0) + 1
        if case.get("replayable"):
            replayable += 1
    return {
        "cases_total": len(cases),
        "replayable_total": replayable,
        "by_category": by_category,
        "by_human_label": by_label,
        "by_resolution": by_resolution,
    }


def validate_reviews(report: dict[str, Any], base_dir: str | Path | None = None) -> list[str]:
    errors: list[str] = []
    base = Path(base_dir) if base_dir is not None else REVIEWS_DIR
    if not isinstance(report, dict):
        return ["failure_reviews.json 顶层必须是对象"]
    for key in ("schema_version", "cases", "summary"):
        if key not in report:
            errors.append(f"缺少顶层字段：{key}")
    cases = report.get("cases")
    if not isinstance(cases, list) or not cases:
        return errors + ["cases 必须是非空数组"]
    seen_ids: set[str] = set()
    for index, case in enumerate(cases):
        prefix = f"cases[{index}]"
        if not isinstance(case, dict):
            errors.append(f"{prefix} 必须是对象")
            continue
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            errors.append(f"{prefix}.case_id 必须是非空字符串")
        elif case_id in seen_ids:
            errors.append(f"case_id 重复：{case_id}")
        else:
            seen_ids.add(case_id)
            prefix = f"{case_id}"
        for key in ("session", "profile", "task_id", "task_type", "category", "human_label", "resolution", "review_status"):
            if not str(case.get(key, "") or "").strip():
                errors.append(f"{prefix}.{key} 不能为空")
        category = case.get("category")
        if category not in CATEGORY_LABELS:
            errors.append(f"{prefix}.category 非法：{category}（可选：{', '.join(CATEGORY_LABELS)}）")
        if case.get("human_label") not in HUMAN_LABEL_LABELS:
            errors.append(f"{prefix}.human_label 非法：{case.get('human_label')}")
        if case.get("resolution") not in RESOLUTION_LABELS:
            errors.append(f"{prefix}.resolution 非法：{case.get('resolution')}")
        failed_checks = case.get("failed_checks")
        if not isinstance(failed_checks, list):
            errors.append(f"{prefix}.failed_checks 必须是数组")
        elif category == "validation_failed" and not failed_checks:
            errors.append(f"{prefix}: validation_failed 案例必须有 failed_checks")
        task_id = case.get("task_id")
        if isinstance(task_id, str) and task_id:
            try:
                task = load_task(task_id)
            except FileNotFoundError:
                errors.append(f"{prefix}: task 不存在：{task_id}")
            else:
                if task.get("task_type") != case.get("task_type"):
                    errors.append(f"{prefix}: task_type {case.get('task_type')} != {task.get('task_type')}")
        if case.get("replayable"):
            fixture = case.get("fixture")
            if not isinstance(fixture, str) or not fixture:
                errors.append(f"{prefix}: replayable 案例需要 fixture")
            else:
                fixture_path = (base / fixture).resolve()
                if not fixture_path.is_relative_to(base.resolve()):
                    errors.append(f"{prefix}: fixture 越界：{fixture}")
                elif not fixture_path.is_file():
                    errors.append(f"{prefix}: fixture 不存在：{fixture}")
                else:
                    try:
                        data = read_json(fixture_path)
                    except Exception as exc:
                        errors.append(f"{prefix}: fixture 不是合法 JSON：{exc}")
                    else:
                        if not isinstance(data, dict):
                            errors.append(f"{prefix}: fixture JSON 顶层必须是对象")
        else:
            fixture = case.get("fixture")
            if fixture:
                fixture_path = (base / fixture).resolve()
                if not fixture_path.is_file():
                    errors.append(f"{prefix}: fixture 不存在：{fixture}")
    review_status = report.get("review_status")
    if review_status not in {"pending_user_confirmation", "confirmed"}:
        errors.append(f"review_status 非法：{review_status}")
    if review_status == "confirmed":
        for key in ("confirmed_at", "confirmed_by"):
            if not str(report.get(key, "") or "").strip():
                errors.append(f"已确认的复核记录缺少 {key}")
        if any(case.get("review_status") != "confirmed" for case in cases if isinstance(case, dict)):
            errors.append("顶层 review_status 为 confirmed，但仍有案例未确认")
    for index, case in enumerate(cases):
        if isinstance(case, dict) and case.get("review_status") not in {"pending_user_confirmation", "confirmed"}:
            errors.append(f"cases[{index}].review_status 非法：{case.get('review_status')}")
    summary = report.get("summary")
    if isinstance(summary, dict):
        expected = summarize_cases(cases)
        for key in ("cases_total", "replayable_total", "by_category", "by_human_label", "by_resolution"):
            if summary.get(key) != expected[key]:
                errors.append(f"summary.{key} 与 cases 不一致：{summary.get(key)} != {expected[key]}")
    elif "summary" in report:
        errors.append("summary 必须是对象")
    return errors


def replay_case(case: dict[str, Any], work_dir: str | Path, base_dir: str | Path | None = None) -> dict[str, Any]:
    """Re-run ReferenceAgent for the task, overwrite with the stored failing output, re-verify.

    The verifier must still reject the historical output with the recorded failed checks.
    """
    case_id = str(case.get("case_id") or "")
    if not case.get("replayable"):
        return {"case_id": case_id, "skipped": True, "reason": "not replayable"}
    base = Path(base_dir) if base_dir is not None else REVIEWS_DIR
    fixture_path = (base / str(case["fixture"])).resolve()
    if not fixture_path.is_relative_to(base.resolve()) or not fixture_path.is_file():
        raise FileNotFoundError(f"fixture not found: {case.get('fixture')}")
    task = load_task(case["task_id"])
    required_outputs = task.get("required_outputs", [])
    if len(required_outputs) != 1:
        return {"case_id": case_id, "skipped": True, "reason": "replay currently supports single-output tasks only"}
    fixture_output = read_json(fixture_path)
    if not isinstance(fixture_output, dict):
        return {"case_id": case_id, "skipped": True, "reason": "fixture output must be an object"}
    run_dir = Path(work_dir) / case_id
    if run_dir.exists():
        shutil.rmtree(run_dir)
    baseline_result = run_task(task, run_dir, agent_name="reference")
    if not baseline_result.get("passed"):
        return {
            "case_id": case_id,
            "error": "reference baseline run failed before replay",
            "reference_passed": False,
        }
    write_json(run_dir / "workspace" / required_outputs[0], fixture_output)
    verification = verify_run(run_dir, task)
    actual_failed = [c["name"] for c in verification.get("checks", []) if not c.get("passed")]
    expected_failed = list(case.get("failed_checks", []))
    missing = [name for name in expected_failed if name not in actual_failed]
    unexpected = [name for name in actual_failed if name not in expected_failed]
    return {
        "case_id": case_id,
        "task_id": task["task_id"],
        "replayed": True,
        "passed": bool(verification.get("passed")),
        "score": verification.get("score"),
        "failed_checks": actual_failed,
        "expected_failed_checks": expected_failed,
        "missing_failed_checks": missing,
        "unexpected_failed_checks": unexpected,
        "match": (not verification.get("passed")) and not missing and not unexpected,
    }


def replay_all(
    report: dict[str, Any] | None = None,
    work_dir: str | Path | None = None,
    cleanup: bool = True,
) -> list[dict[str, Any]]:
    report = report if report is not None else load_reviews()
    root = Path(work_dir) if work_dir is not None else (PROJECT_ROOT / "runs" / "_review_replay")
    root.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    try:
        for case in report.get("cases", []):
            if case.get("replayable"):
                results.append(replay_case(case, root))
    finally:
        if cleanup:
            shutil.rmtree(root, ignore_errors=True)
    return results
