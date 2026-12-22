from __future__ import annotations

"""Failure classification for baseline runs.

Categories follow the P1 requirement:

* ``material_missing``      - a context file / snapshot / hidden reference needed by the task is absent
* ``environment_error``     - configuration, IO or harness/verification failure
* ``agent_execution_error`` - the LLM agent failed while running (HTTP error, timeout, bad JSON, ...)
* ``validation_failed``     - the agent produced output but one or more hidden checks failed
* ``passed``                - all checks passed
"""

import re
from typing import Any

from .utils import resolve_project_path


CATEGORY_LABELS = {
    "passed": "通过",
    "material_missing": "材料缺失",
    "environment_error": "环境或评分故障",
    "agent_execution_error": "Agent 执行错误",
    "validation_failed": "Agent 输出未通过验证",
}


def preflight_materials(task: dict[str, Any]) -> list[str]:
    """Return issues that make a task un-runnable regardless of the agent."""
    missing: list[str] = []
    snapshot = resolve_project_path(task.get("workspace", ""))
    if not snapshot.is_dir():
        missing.append(f"snapshot missing: {task.get('workspace')}")
    else:
        for rel in task.get("context_files", []):
            if not (snapshot / rel).exists():
                missing.append(f"context missing: {rel}")
    reference = task.get("reference")
    if not reference or not resolve_project_path(reference).exists():
        missing.append(f"reference missing: {reference}")
    return missing


def classify_exception(exc: BaseException, finish_reason: str | None = None) -> dict[str, str]:
    from .agents import LLMConfigError, LLMResponseError

    message = str(exc)[:1000]
    if isinstance(exc, LLMConfigError):
        return {"category": "environment_error", "subcategory": "llm_config_missing", "detail": message}
    if isinstance(exc, LLMResponseError):
        match = re.search(r"LLM HTTP (\d{3})", message)
        if match:
            code = match.group(1)
            if code in {"401", "403"}:
                subcategory = "llm_auth_or_quota"
            elif code == "404":
                subcategory = "llm_model_not_found"
            elif code == "429":
                subcategory = "llm_rate_limited"
            elif code.startswith("5"):
                subcategory = "llm_server_error"
            else:
                subcategory = "llm_http_error"
            return {"category": "agent_execution_error", "subcategory": subcategory, "detail": message}
        lowered = message.lower()
        if "timed out" in lowered or "timeout" in lowered:
            return {"category": "agent_execution_error", "subcategory": "llm_timeout", "detail": message}
        if (
            "not json" in lowered
            or "not valid json" in lowered
            or "json must be an object" in lowered
            or "empty content" in lowered
        ):
            if finish_reason == "length":
                return {
                    "category": "agent_execution_error",
                    "subcategory": "llm_output_truncated",
                    "detail": "finish_reason=length; " + message,
                }
            return {"category": "agent_execution_error", "subcategory": "llm_output_parse_error", "detail": message}
        return {"category": "agent_execution_error", "subcategory": "llm_response_error", "detail": message}
    if isinstance(exc, TimeoutError):
        return {"category": "agent_execution_error", "subcategory": "timeout", "detail": message}
    if isinstance(exc, OSError):
        return {"category": "environment_error", "subcategory": "io_error", "detail": message}
    return {"category": "environment_error", "subcategory": "harness_error", "detail": message}


def classify_verification(result: dict[str, Any]) -> dict[str, str]:
    if result.get("passed"):
        return {"category": "passed", "subcategory": "", "detail": ""}
    failed = [item.get("name", "") for item in result.get("checks", []) if not item.get("passed")]
    detail = f"{len(failed)} failed check(s): " + "; ".join(failed[:5])
    return {"category": "validation_failed", "subcategory": "checks_failed", "detail": detail}


def summarize_classifications(records: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for record in records:
        category = record.get("failure", {}).get("category", "unknown")
        counts[category] = counts.get(category, 0) + 1
    return counts
