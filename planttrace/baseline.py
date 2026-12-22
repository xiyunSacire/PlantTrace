from __future__ import annotations

"""Multi-model baseline runner with failure classification.

Profiles are *non-secret* dicts (see ``configs/llm_profiles.json``); API keys
are read from the environment variables named by each profile.  The runner
always adds the offline ReferenceAgent as a control profile unless disabled.
"""

import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .agents import LLMAgent, LLMConfig
from .core import load_task_with_path, run_task
from .failures import (
    CATEGORY_LABELS,
    classify_exception,
    classify_verification,
    preflight_materials,
    summarize_classifications,
)
from .utils import PROJECT_ROOT, exports_root, iso_now, read_json, read_jsonl, runs_root, write_json


def load_profiles(path: str | Path | None = None) -> list[dict[str, Any]]:
    path = Path(path) if path is not None else PROJECT_ROOT / "configs" / "llm_profiles.json"
    data = read_json(path)
    profiles = data.get("profiles") if isinstance(data, dict) else data
    if not isinstance(profiles, list) or not profiles:
        raise ValueError(f"no LLM profiles found in {path}")
    names: set[str] = set()
    for profile in profiles:
        name = profile.get("name")
        if not name:
            raise ValueError(f"profile missing name in {path}")
        if name in names:
            raise ValueError(f"duplicate profile name: {name}")
        if name == "reference":
            raise ValueError("profile name 'reference' is reserved for the rule baseline")
        names.add(name)
    return profiles


def _usage_from_trajectory(run_dir: Path) -> dict[str, int]:
    prompt = completion = reasoning = total = calls = 0
    path = run_dir / "trajectory.jsonl"
    if path.exists():
        try:
            rows = read_jsonl(path)
        except Exception:
            rows = []
        for row in rows:
            if row.get("tool") != "llm_call":
                continue
            calls += 1
            observation = row.get("observation") or {}
            usage = observation.get("usage") or {}
            if not isinstance(usage, dict):
                continue
            prompt += int(usage.get("prompt_tokens") or 0)
            completion += int(usage.get("completion_tokens") or 0)
            total += int(usage.get("total_tokens") or 0)
            details = usage.get("completion_tokens_details") or {}
            if isinstance(details, dict):
                reasoning += int(details.get("reasoning_tokens") or 0)
    return {
        "llm_calls": calls,
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "reasoning_tokens": reasoning,
        "total_tokens": total,
    }


def _checks(result: dict[str, Any]) -> tuple[int, int]:
    checks = result.get("checks", [])
    return sum(1 for item in checks if item.get("passed")), len(checks)


def _last_finish_reason(run_dir: Path) -> str | None:
    path = run_dir / "trajectory.jsonl"
    if not path.exists():
        return None
    try:
        rows = read_jsonl(path)
    except Exception:
        return None
    for row in reversed(rows):
        if row.get("tool") == "llm_call":
            return (row.get("observation") or {}).get("finish_reason")
    return None


def run_baseline(
    profiles: list[dict[str, Any]],
    tasks: list[dict[str, Any]] | None = None,
    *,
    include_reference: bool = True,
    session_id: str | None = None,
    runs_dir: str | Path | None = None,
    exports_dir: str | Path | None = None,
    agent_factory: Callable[[dict[str, Any]], Any] | None = None,
    task_paths: dict[str, Path] | None = None,
    print_progress: bool = False,
    retry_failed: bool = False,
) -> dict[str, Any]:
    session_id = session_id or "baseline_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    session_dir = (Path(runs_dir) if runs_dir is not None else runs_root()) / session_id
    out_dir = (Path(exports_dir) if exports_dir is not None else exports_root()) / "baselines" / session_id
    existing_records: dict[tuple[str, str], dict[str, Any]] = {}
    if session_dir.exists():
        if not retry_failed:
            raise FileExistsError(f"baseline session already exists: {session_id} (use retry_failed=True to rerun failures)")
        summary_path = out_dir / "summary.json"
        if summary_path.exists():
            old_summary = read_json(summary_path)
            existing_records = {
                (record["profile"], record["task_id"]): record
                for record in old_summary.get("records", [])
            }
    else:
        session_dir.mkdir(parents=True, exist_ok=False)
    out_dir.mkdir(parents=True, exist_ok=True)

    if tasks is None:
        task_files = sorted((PROJECT_ROOT / "tasks").glob("*.json"))
        loaded = [load_task_with_path(path) for path in task_files]
        tasks = [task for task, _path in loaded]
        task_paths = {task["task_id"]: path for task, path in loaded}
    task_paths = task_paths or {}

    profile_entries: list[dict[str, Any]] = []
    if include_reference:
        profile_entries.append(
            {
                "name": "reference",
                "agent": "reference",
                "provider": "rule",
                "kind": "rule",
                "model": "ReferenceAgent",
                "note": "离线规则基线（对照）",
            }
        )
    profile_entries.extend(profiles)

    records: list[dict[str, Any]] = []
    for profile in profile_entries:
        name = profile["name"]
        is_reference = profile.get("agent") == "reference"
        config: LLMConfig | None = None
        config_error = ""
        if not is_reference and agent_factory is None:
            try:
                config = LLMConfig.from_profile(profile)
            except Exception as exc:  # missing key/model -> environment classification
                config_error = str(exc)
        if print_progress:
            print(f"[baseline] profile={name} model={profile.get('model', 'ReferenceAgent')}")

        for task in tasks:
            task_id = task["task_id"]
            key = (name, task_id)
            if key in existing_records and existing_records[key].get("passed"):
                records.append(existing_records[key])
                if print_progress:
                    print(f"  [kept] {task_id}")
                continue
            old_run_dir = session_dir / name / task_id
            if retry_failed and old_run_dir.exists():
                shutil.rmtree(old_run_dir, ignore_errors=True)
            missing = preflight_materials(task)
            if missing:
                record = _record(
                    task,
                    profile,
                    passed=False,
                    score=None,
                    checks=(0, 0),
                    duration=0.0,
                    failure={"category": "material_missing", "subcategory": "preflight", "detail": "; ".join(missing)},
                    usage=_empty_usage(),
                    run_dir=None,
                    session_dir=session_dir,
                )
                records.append(record)
                if print_progress:
                    print(f"  [material_missing] {task_id}")
                continue
            if config_error:
                record = _record(
                    task,
                    profile,
                    passed=False,
                    score=None,
                    checks=(0, 0),
                    duration=0.0,
                    failure={"category": "environment_error", "subcategory": "llm_config_missing", "detail": config_error},
                    usage=_empty_usage(),
                    run_dir=None,
                    session_dir=session_dir,
                )
                records.append(record)
                if print_progress:
                    print(f"  [config_error] {task_id}")
                continue

            run_dir = session_dir / name / task_id
            started = time.perf_counter()
            result: dict[str, Any] | None = None
            try:
                if is_reference:
                    result = run_task(
                        task,
                        run_dir,
                        agent_name="reference",
                        task_path=task_paths.get(task_id),
                    )
                else:
                    agent = agent_factory(profile) if agent_factory is not None else LLMAgent(config=config)
                    result = run_task(
                        task,
                        run_dir,
                        agent_name="llm",
                        agent=agent,
                        task_path=task_paths.get(task_id),
                    )
            except Exception as exc:
                duration = time.perf_counter() - started
                failure = classify_exception(exc, finish_reason=_last_finish_reason(run_dir))
                if run_dir.exists():
                    try:
                        write_json(
                            run_dir / "baseline_failure.json",
                            {
                                "task_id": task_id,
                                "profile": name,
                                "model": profile.get("model"),
                                "failure": failure,
                                "exception_type": type(exc).__name__,
                                "recorded_at": iso_now(),
                            },
                        )
                    except OSError:
                        pass
                record = _record(
                    task,
                    profile,
                    passed=False,
                    score=None,
                    checks=(0, 0),
                    duration=duration,
                    failure=failure,
                    usage=_usage_from_trajectory(run_dir),
                    run_dir=run_dir,
                    session_dir=session_dir,
                )
                records.append(record)
                if print_progress:
                    print(f"  [{failure['category']}:{failure['subcategory']}] {task_id} - {failure['detail'][:120]}")
                continue

            duration = time.perf_counter() - started
            failure = classify_verification(result)
            record = _record(
                task,
                profile,
                passed=bool(result.get("passed")),
                score=result.get("score"),
                checks=_checks(result),
                duration=duration,
                failure=failure,
                usage=_usage_from_trajectory(run_dir),
                run_dir=run_dir,
                session_dir=session_dir,
            )
            records.append(record)
            if print_progress:
                print(f"  [{'PASS' if record['passed'] else failure['category']}] {task_id} score={record['score']}")

    summary = _build_summary(session_id, session_dir, out_dir, profile_entries, tasks, records)
    write_json(out_dir / "summary.json", summary)
    (out_dir / "baseline.md").write_text(render_markdown(summary), encoding="utf-8")
    return summary


def _empty_usage() -> dict[str, int]:
    return {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0, "total_tokens": 0}


def _record(
    task: dict[str, Any],
    profile: dict[str, Any],
    *,
    passed: bool,
    score: Any,
    checks: tuple[int, int],
    duration: float,
    failure: dict[str, str],
    usage: dict[str, int],
    run_dir: Path | None,
    session_dir: Path,
) -> dict[str, Any]:
    run_key = ""
    if run_dir is not None and run_dir.exists():
        try:
            run_key = run_dir.relative_to(session_dir).as_posix()
        except ValueError:
            run_key = str(run_dir)
    return {
        "task_id": task["task_id"],
        "task_type": task.get("task_type"),
        "title": task.get("title"),
        "profile": profile["name"],
        "model": profile.get("model", "ReferenceAgent"),
        "provider": profile.get("provider"),
        "passed": passed,
        "score": score,
        "checks_passed": checks[0],
        "checks_total": checks[1],
        "duration_sec": round(duration, 2),
        "failure": failure,
        "usage": usage,
        "run_key": run_key,
    }


def _build_summary(
    session_id: str,
    session_dir: Path,
    out_dir: Path,
    profile_entries: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    profile_summaries: list[dict[str, Any]] = []
    for profile in profile_entries:
        name = profile["name"]
        rows = [record for record in records if record["profile"] == name]
        passed = sum(1 for record in rows if record["passed"])
        tokens = {
            key: sum(int(record["usage"].get(key, 0)) for record in rows)
            for key in ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens")
        }
        calls = sum(int(record["usage"].get("llm_calls", 0)) for record in rows)
        durations = [record["duration_sec"] for record in rows]
        profile_summaries.append(
            {
                "name": name,
                "model": profile.get("model", "ReferenceAgent"),
                "provider": profile.get("provider"),
                "kind": profile.get("kind"),
                "note": profile.get("note"),
                "tasks_total": len(rows),
                "passed": passed,
                "failed": len(rows) - passed,
                "pass_rate": round(passed / len(rows), 4) if rows else 0.0,
                "failure_counts": summarize_classifications(rows),
                "llm_calls": calls,
                "tokens": tokens,
                "avg_duration_sec": round(sum(durations) / len(durations), 2) if durations else 0.0,
                "max_duration_sec": round(max(durations), 2) if durations else 0.0,
            }
        )
    task_entries: list[dict[str, Any]] = []
    for task in tasks:
        results: dict[str, Any] = {}
        for profile in profile_entries:
            name = profile["name"]
            match = next(
                (record for record in records if record["profile"] == name and record["task_id"] == task["task_id"]),
                None,
            )
            results[name] = {
                "passed": bool(match and match["passed"]),
                "score": match.get("score") if match else None,
                "failure_category": match["failure"]["category"] if match else "unknown",
                "failure_subcategory": match["failure"].get("subcategory", "") if match else "",
                "duration_sec": match["duration_sec"] if match else None,
            }
        task_entries.append(
            {
                "task_id": task["task_id"],
                "task_type": task.get("task_type"),
                "title": task.get("title"),
                "results": results,
            }
        )
    return {
        "session": session_id,
        "generated_at": iso_now(),
        "runs_dir": str(session_dir),
        "export_dir": str(out_dir),
        "tasks_total": len(tasks),
        "profiles": profile_summaries,
        "tasks": task_entries,
        "records": records,
        "classification_labels": CATEGORY_LABELS,
        "totals": {
            "runs": len(records),
            "passed": sum(1 for record in records if record["passed"]),
            "failed": sum(1 for record in records if not record["passed"]),
            "by_category": summarize_classifications(records),
        },
    }


def render_markdown(summary: dict[str, Any]) -> str:
    lines: list[str] = [
        "# PlantTrace 多模型基线",
        "",
        f"- 会话：`{summary['session']}`",
        f"- 生成时间：{summary['generated_at']}",
        f"- 任务数：{summary['tasks_total']}；运行数：{summary['totals']['runs']}",
        "- 失败分类：材料缺失 / 环境或评分故障 / Agent 执行错误 / Agent 输出未通过验证 / 通过",
        "",
        "## 通过率与 token 消耗",
        "",
        "| profile | model | passed / total | pass_rate | llm_calls | prompt_tokens | completion_tokens | reasoning_tokens | avg_duration_s |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    profiles = summary.get("profiles", [])
    for profile in profiles:
        tokens = profile.get("tokens", {})
        lines.append(
            f"| {profile['name']} | {profile.get('model')} | {profile['passed']} / {profile['tasks_total']} | "
            f"{profile['pass_rate'] * 100:.1f}% | {profile.get('llm_calls', 0)} | {tokens.get('prompt_tokens', 0)} | "
            f"{tokens.get('completion_tokens', 0)} | {tokens.get('reasoning_tokens', 0)} | {profile.get('avg_duration_sec', 0)} |"
        )

    labels = summary.get("classification_labels", {})
    lines += ["", "## 失败分类统计", "", "| profile | category | count |", "|---|---|---:|"]
    for profile in profiles:
        for category, count in sorted(profile.get("failure_counts", {}).items()):
            lines.append(f"| {profile['name']} | {labels.get(category, category)} | {count} |")
    lines += ["", "说明：`通过` 也计入统计；`材料缺失` 在运行前预检；`环境或评分故障` 包含配置缺失、IO 或 harness 异常。", ""]

    lines += ["## 每个任务结果", ""]
    names = [profile["name"] for profile in profiles]
    lines.append("| task | title | " + " | ".join(names) + " |")
    lines.append("|---|---|" + "|".join("---" for _ in names) + "|")
    for task in summary.get("tasks", []):
        cells = []
        for name in names:
            result = task["results"].get(name, {})
            if result.get("passed"):
                cells.append(f"PASS ({result.get('score')})")
            else:
                cells.append(f"FAIL: {result.get('failure_category')} ({result.get('score')})")
        lines.append(f"| {task['task_id']} | {task.get('title', '')} | " + " | ".join(cells) + " |")

    failures = [record for record in summary.get("records", []) if not record.get("passed")]
    lines += ["", "## 失败明细", ""]
    if failures:
        lines.append("| profile | task | category | subcategory | detail |")
        lines.append("|---|---|---|---|---|")
        for record in failures:
            failure = record.get("failure", {})
            detail = str(failure.get("detail", "")).replace("|", "\\|").replace("\n", " ")[:200]
            lines.append(
                f"| {record['profile']} | {record['task_id']} | {labels.get(failure.get('category', ''), failure.get('category'))} | "
                f"{failure.get('subcategory', '')} | {detail} |"
            )
    else:
        lines.append("无失败记录。")
    lines.append("")
    return "\n".join(lines)
