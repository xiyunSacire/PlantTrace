from __future__ import annotations

"""Multi-turn tool-loop LLM agent.

This is an opt-in alternative to the single-shot ``llm`` agent.  It uses
OpenAI-compatible function calling (``tools`` / ``tool_choice``) so the model
can inspect workspace files, calculate, write outputs, self-check the output
contract, and finish.

Security notes:
* read/list tools are confined to the run workspace;
* write tools only allow ``outputs/`` and the task's ``allowed_modified`` paths;
* ``run_python`` is disabled by default and can be enabled with
  ``PLANTRACE_AGENT_ALLOW_CODE=1``; it runs with ``python -I -`` (isolated
  mode) in the workspace directory with a timeout.  Treat it as untrusted code
  execution: only enable it for data you are willing to run model-written code
  against.
"""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from .agents import LLMAgent, LLMResponseError, SCHEMA_HINTS, TraceRecorder
from .utils import read_json, read_text, sha256_file, write_json


OUTPUT_CONTRACTS: dict[str, list[str]] = {
    "weekly_health_diagnosis": [
        "task_id", "asset_id", "asset_type", "period", "total_checks", "total_passed",
        "overall_pass_rate", "mode_stats", "high_risk_modes", "stable_modes", "recommendations", "summary",
    ],
    "coverage_gap": [
        "task_id", "asset_id", "asset_type", "as_of", "maintenance_window_days", "uncovered_modes",
        "covered_modes", "summary",
    ],
    "daily_health_update": [
        "task_id", "asset_id", "asset_type", "start_date", "end_date", "health_update_rate",
        "daily_results", "final_health", "summary",
    ],
    "maintenance_plan": [
        "task_id", "asset_id", "asset_type", "as_of", "plan_start", "plan_end", "maintenance_minutes_per_day",
        "min_coverage", "high_risk_modes", "days", "covered_high_risk_modes", "summary",
    ],
    "source_log_qc": [
        "task_id", "asset_id", "asset_type", "as_of", "file", "expected_date", "total_rows",
        "valid_rows", "invalid_rows", "valid_inspection_ids", "issues", "summary",
    ],
    "report_version": [
        "task_id", "asset_id", "asset_type", "as_of", "latest_report", "report_date",
        "superseded_reports", "claims", "summary",
    ],
    "audit_countdown": [
        "task_id", "asset_id", "asset_type", "as_of", "audit_date", "audit_title", "days_to_audit",
        "maintenance_days_available", "maintenance_minutes_per_day", "total_maintenance_minutes", "summary",
    ],
    "manager_summary": [
        "task_id", "asset_id", "asset_type", "period", "as_of", "total_checks", "total_passed",
        "overall_pass_rate", "mode_stats", "high_risk_modes", "stable_modes", "uncovered_modes",
        "next_week_focus", "manager_talking_points", "summary",
    ],
    "maintenance_time_audit": [
        "task_id", "asset_id", "asset_type", "period", "total_duration_sec", "total_duration_minutes",
        "avg_duration_per_check_sec", "mode_time", "day_duration", "slow_modes", "slow_and_high_risk",
        "slowest_mode", "fastest_mode", "maintenance_minutes_by_mode", "maintenance_sessions",
        "maintenance_minutes_total", "summary",
    ],
    "report_fact_check": [
        "task_id", "asset_id", "asset_type", "as_of", "period", "latest_report", "report_date",
        "report_claims", "report_predates_period", "fresh_stats", "mode_facts", "high_risk_mode_ids",
        "uncovered_mode_ids", "attention_failure_mode_ids", "mentioned_failure_mode_ids", "neglected_risks",
        "resolved_risks", "summary",
    ],
    "quality_goal_gap": [
        "task_id", "asset_id", "asset_type", "as_of", "period", "target_mode_pass_rate",
        "target_overall_pass_rate", "focus_mode_count", "weighted_pass_rate", "overall_gap",
        "total_weighted_gap", "projected_weighted_pass_rate_if_targets_met", "mode_gaps",
        "focus_modes", "summary",
    ],
    "remediation_path": [
        "task_id", "asset_id", "asset_type", "as_of", "period", "health_threshold",
        "min_checks_for_risk", "risk_threshold", "stable_threshold", "high_risk_mode_ids",
        "prerequisite_gap_ids", "target_failure_mode_ids", "remediation_sequence", "total_targets", "summary",
    ],
}


def _tool(name: str, description: str, properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required or [],
            },
        },
    }


BASE_TOOL_DEFINITIONS = [
    _tool(
        "list_dir",
        "列出工作空间内的文件（相对路径）。",
        {"path": {"type": "string", "description": "工作空间内的相对目录，默认 '.'"}},
    ),
    _tool(
        "read_file",
        "读取工作空间内的文本文件，返回内容（过长会截断）。",
        {"path": {"type": "string", "description": "工作空间内的相对文件路径"}},
        ["path"],
    ),
    _tool(
        "write_file",
        "写入文本文件；只允许写入 outputs/ 或任务的 allowed_modified 路径。",
        {"path": {"type": "string"}, "content": {"type": "string"}},
        ["path", "content"],
    ),
    _tool(
        "write_json",
        "写入 JSON 文件（对象或数组）；只允许写入 outputs/ 或任务的 allowed_modified 路径。",
        {"path": {"type": "string"}, "data": {"type": "object"}},
        ["path", "data"],
    ),
    _tool(
        "calculate",
        "安全计算算术表达式（支持 + - * / // % **、括号、abs/round/min/max/int/float）。",
        {"expression": {"type": "string"}},
        ["expression"],
    ),
    _tool(
        "check_outputs",
        "自检：required_outputs 是否都存在、是否为合法 JSON、是否包含任务要求的顶层字段。不读取隐藏参考答案。",
        {},
        [],
    ),
    _tool(
        "finish",
        "完成任务。必须在所有输出都写入工作空间之后调用。",
        {"summary": {"type": "string", "description": "本次完成情况的简要说明"}},
        ["summary"],
    ),
]

RUN_PYTHON_TOOL = _tool(
    "run_python",
    "在隔离模式的 Python 子进程中运行代码（cwd=workspace，超时 20s）；仅当 PLANTRACE_AGENT_ALLOW_CODE=1 时可用。",
    {"code": {"type": "string"}},
    ["code"],
)


_ALLOWED_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "int": int,
    "float": float,
}


def safe_calculate(expression: str) -> float | int:
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("expression is required")
    if len(expression) > 2000:
        raise ValueError("expression is too long")
    tree = ast.parse(expression, mode="eval")

    def evaluate(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            left = evaluate(node.left)
            right = evaluate(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise ValueError("division by zero")
                return left / right
            if isinstance(node.op, ast.FloorDiv):
                if right == 0:
                    raise ValueError("division by zero")
                return left // right
            if isinstance(node.op, ast.Mod):
                if right == 0:
                    raise ValueError("division by zero")
                return left % right
            if isinstance(node.op, ast.Pow):
                if abs(right) > 1000:
                    raise ValueError("exponent too large")
                return left ** right
            raise ValueError("disallowed operator")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _ALLOWED_FUNCS:
            if node.keywords:
                raise ValueError("keyword arguments are not allowed")
            args = [evaluate(arg) for arg in node.args]
            return _ALLOWED_FUNCS[node.func.id](*args)
        raise ValueError(f"disallowed expression element: {type(node).__name__}")

    return evaluate(tree)


class ToolLoopLLMAgent(LLMAgent):
    name = "llm_loop"

    def __init__(
        self,
        config: Any | None = None,
        client: Any | None = None,
        max_steps: int | None = None,
        allow_code: bool | None = None,
    ) -> None:
        super().__init__(config=config, client=client)
        if max_steps is None:
            try:
                max_steps = int(os.environ.get("PLANTRACE_AGENT_LOOP_MAX_STEPS", "24"))
            except ValueError:
                max_steps = 24
        self.max_steps = max(1, int(max_steps))
        if allow_code is None:
            allow_code = os.environ.get("PLANTRACE_AGENT_ALLOW_CODE", "0").lower() in {"1", "true", "yes"}
        self.allow_code = bool(allow_code)
        self.task: dict[str, Any] = {}
        self.workspace: Path = Path(".")

    # ---------- main loop ----------
    def run(self, task: dict[str, Any], workspace: Path, run_dir: Path, recorder: TraceRecorder) -> None:
        self.task = task
        self.workspace = Path(workspace)
        self.run_dir = Path(run_dir)
        self._llm_call_index = 0

        schema_hint = SCHEMA_HINTS.get(task["task_type"], "")
        required_outputs = task.get("required_outputs", [])
        allowed_modified = task.get("allowed_modified", [])
        system = (
            "你是 PlantTrace 的设备健康分析 Agent，通过工具读取工作空间、计算并写出任务输出。"
            "规则：只根据工作空间文件与任务指令点检，不得编造数据；先用 list_dir/read_file 查看文件；"
            "可用 calculate 做算术；写文件只允许 outputs/ 和任务 allowed_modified 声明的路径；"
            "写完后调用 check_outputs 自检，再调用 finish；finish 之前必须已把全部 required_outputs 写入工作空间。"
            "不要在普通文本里直接给出最终答案而跳过工具。"
        )
        user = (
            f"任务 ID：{task['task_id']}\n"
            f"任务类型：{task['task_type']}\n"
            f"asset_id：{task['asset_id']}\n"
            f"asset_type：{task['asset_type']}\n"
            f"asset_type_label：{task.get('asset_type_label', task['asset_type'])}\n"
            f"任务指令：\n{task['instruction']}\n\n"
            f"必读上下文文件（用 read_file 读取）：\n{json.dumps(task.get('context_files', []), ensure_ascii=False)}\n\n"
            f"必须写出的输出：\n{json.dumps(required_outputs, ensure_ascii=False)}\n"
            f"允许修改的输入文件：\n{json.dumps(allowed_modified, ensure_ascii=False)}\n\n"
            f"输出 schema：\n{schema_hint}\n\n"
            "可用工具：list_dir、read_file、write_file、write_json、calculate、check_outputs、finish"
            + ("、run_python" if self.allow_code else "")
            + "。完成后调用 finish。"
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

        for step in range(self.max_steps):
            response = self._loop_chat(messages, recorder)
            content = response.get("content") or ""
            tool_calls = response.get("tool_calls") or []
            if not tool_calls:
                parsed = self._try_json(content)
                if parsed is not None and len(required_outputs) == 1 and str(required_outputs[0]).startswith("outputs/"):
                    self._write_json(workspace, required_outputs[0], parsed, recorder)
                    return
                if content.strip():
                    messages.append({"role": "assistant", "content": content})
                    messages.append(
                        {
                            "role": "user",
                            "content": "请继续使用工具：读取所需文件、用 calculate 计算、用 write_json/write_file 写入输出、用 check_outputs 自检，最后调用 finish。不要只在文本里回答。",
                        }
                    )
                    continue
                raise LLMResponseError("LLM returned empty content")

            messages.append({"role": "assistant", "content": content, "tool_calls": tool_calls})
            finished = False
            for index, call in enumerate(tool_calls):
                if not isinstance(call, dict):
                    continue
                call_id = call.get("id") or f"call_{step}_{index}"
                function = call.get("function") if isinstance(call.get("function"), dict) else {}
                name = str(function.get("name") or call.get("name") or "")
                raw_args = function.get("arguments", call.get("arguments", {}))
                observation: dict[str, Any] | None = None
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args or "{}")
                    except json.JSONDecodeError as exc:
                        args = None
                        observation = {"error": f"invalid JSON arguments: {exc}"}
                else:
                    args = raw_args
                if observation is None:
                    if not isinstance(args, dict):
                        observation = {"error": "tool arguments must be a JSON object"}
                    else:
                        try:
                            observation = self._execute_tool(name, args, recorder)
                        except Exception as exc:  # tool execution error is an observation, not a crash
                            observation = {"error": f"{type(exc).__name__}: {exc}"[:500]}
                            recorder.log(name or "unknown_tool", args, observation)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "content": json.dumps(observation, ensure_ascii=False)[:20000],
                    }
                )
                if name == "finish" and observation.get("finished"):
                    finished = True
            if finished:
                return
        raise LLMResponseError(f"LLM tool loop exceeded max steps ({self.max_steps})")

    # ---------- LLM call ----------
    def _loop_chat(self, messages: list[dict[str, Any]], recorder: TraceRecorder) -> dict[str, Any]:
        task = self.task
        self._llm_call_index += 1
        tools = list(BASE_TOOL_DEFINITIONS) + ([RUN_PYTHON_TOOL] if self.allow_code else [])
        try:
            response = self.client.chat(messages, tools=tools, tool_choice="auto")
        except Exception as exc:
            recorder.log(
                "llm_call",
                {"model": self.config.model, "task_id": task["task_id"], "task_type": task["task_type"], "mode": "tool_loop"},
                {"error": str(exc)[:500]},
            )
            raise
        if not isinstance(response, dict):
            raise LLMResponseError(f"LLM response format unexpected: {response!r}"[:500])
        content = response.get("content") or ""
        tool_calls = response.get("tool_calls") or []
        raw_rel = f"llm_raw/{self._llm_call_index:03d}_{task['task_id']}.json"
        if self.run_dir is not None:
            raw_path = self.run_dir / raw_rel
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            raw_path.write_text(
                json.dumps(
                    {
                        "content": content,
                        "tool_calls": tool_calls,
                        "finish_reason": response.get("finish_reason"),
                        "usage": response.get("usage"),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        recorder.log(
            "llm_call",
            {"model": self.config.model, "task_id": task["task_id"], "task_type": task["task_type"], "mode": "tool_loop"},
            {
                "chars": len(content),
                "tool_names": [
                    (call.get("function") or {}).get("name", "")
                    for call in tool_calls
                    if isinstance(call, dict)
                ],
                "usage": response.get("usage"),
                "finish_reason": response.get("finish_reason"),
                "raw_path": raw_rel,
            },
        )
        return response

    def _try_json(self, content: str) -> dict[str, Any] | None:
        try:
            return self._parse_json(content)
        except LLMResponseError:
            return None

    # ---------- path sandbox ----------
    def _resolve_in_workspace(self, rel: Any) -> Path:
        if not isinstance(rel, str) or not rel.strip():
            raise ValueError("path is required")
        path = Path(rel)
        if path.is_absolute():
            raise ValueError("absolute paths are not allowed")
        resolved = (self.workspace / path).resolve()
        if not resolved.is_relative_to(self.workspace.resolve()):
            raise ValueError("path escapes the workspace")
        return resolved

    def _resolve_write_path(self, rel: Any) -> Path:
        resolved = self._resolve_in_workspace(rel)
        outputs = (self.workspace / "outputs").resolve()
        if resolved == outputs or resolved.is_relative_to(outputs):
            return resolved
        allowed = {
            (self.workspace / item).resolve()
            for item in self.task.get("allowed_modified", [])
        }
        if resolved in allowed:
            return resolved
        raise ValueError("writes are only allowed under outputs/ or allowed_modified paths")

    # ---------- tools ----------
    def _execute_tool(self, name: str, args: dict[str, Any], recorder: TraceRecorder) -> dict[str, Any]:
        if name == "list_dir":
            rel = args.get("path", ".")
            directory = self._resolve_in_workspace(rel)
            if not directory.is_dir():
                return {"error": f"not a directory: {rel}"}
            entries = []
            for path in sorted(directory.rglob("*")):
                if len(entries) >= 200:
                    break
                if any(part.startswith(".") for part in path.relative_to(self.workspace).parts):
                    continue
                entries.append(
                    {
                        "path": path.relative_to(self.workspace).as_posix(),
                        "type": "dir" if path.is_dir() else "file",
                        "bytes": path.stat().st_size if path.is_file() else None,
                    }
                )
            recorder.log("list_dir", {"path": rel}, {"entries": len(entries)})
            return {"path": rel, "entries": entries, "truncated": len(entries) >= 200}

        if name == "read_file":
            rel = args.get("path")
            path = self._resolve_in_workspace(rel)
            if not path.exists() or not path.is_file():
                recorder.log("read_file", {"path": rel}, {"exists": False})
                return {"exists": False, "path": rel}
            try:
                text = read_text(path)
            except UnicodeDecodeError:
                return {"error": f"not a UTF-8 text file: {rel}"}
            limit = 20000
            recorder.log(
                "read_file",
                {"path": rel},
                {"bytes": path.stat().st_size, "sha256": sha256_file(path), "truncated": len(text) > limit},
            )
            return {
                "path": rel,
                "bytes": path.stat().st_size,
                "truncated": len(text) > limit,
                "content": text[:limit],
            }

        if name == "write_file":
            rel = args.get("path")
            content = args.get("content", "")
            if not isinstance(content, str):
                raise ValueError("content must be a string")
            path = self._resolve_write_path(rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            recorder.log("write_file", {"path": rel}, {"bytes": path.stat().st_size, "sha256": sha256_file(path)})
            return {"written": rel, "bytes": path.stat().st_size}

        if name == "write_json":
            rel = args.get("path")
            data = args.get("data")
            if not isinstance(data, (dict, list)):
                raise ValueError("data must be a JSON object or array")
            path = self._resolve_write_path(rel)
            write_json(path, data)
            recorder.log("write_json", {"path": rel}, {"bytes": path.stat().st_size, "sha256": sha256_file(path)})
            return {"written": rel, "bytes": path.stat().st_size}

        if name == "calculate":
            expression = args.get("expression", "")
            result = safe_calculate(expression)
            recorder.log("calculate", {"expression": expression}, {"result": result})
            return {"expression": expression, "result": result}

        if name == "check_outputs":
            result = self._check_outputs()
            recorder.log("check_outputs", {}, result)
            return result

        if name == "run_python":
            code = args.get("code", "")
            if not self.allow_code:
                observation = {"error": "run_python is disabled; set PLANTRACE_AGENT_ALLOW_CODE=1 to enable"}
                recorder.log("run_python", {"code": str(code)[:200]}, {"disabled": True})
                return observation
            if not isinstance(code, str) or len(code) > 20000:
                raise ValueError("code must be a string of at most 20000 characters")
            env = {
                "PYTHONIOENCODING": "utf-8",
                "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                "PATH": os.environ.get("PATH", ""),
            }
            try:
                completed = subprocess.run(
                    [sys.executable, "-I", "-"],
                    input=code.encode("utf-8"),
                    cwd=str(self.workspace),
                    capture_output=True,
                    timeout=20,
                    env=env,
                )
                stdout = completed.stdout.decode("utf-8", errors="replace")[:4000]
                stderr = completed.stderr.decode("utf-8", errors="replace")[:4000]
                returncode = completed.returncode
            except subprocess.TimeoutExpired:
                stdout, stderr, returncode = "", "timeout after 20 seconds", -1
            observation = {"stdout": stdout, "stderr": stderr, "returncode": returncode}
            recorder.log("run_python", {"code": code[:1000]}, observation)
            return observation

        if name == "finish":
            summary = str(args.get("summary", ""))[:1000]
            recorder.log("finish", {"summary": summary}, {"finished": True})
            return {"finished": True, "summary": summary}

        recorder.log(name or "unknown_tool", args, {"error": "unknown tool"})
        return {"error": f"unknown tool: {name}"}

    def _check_outputs(self) -> dict[str, Any]:
        problems: list[str] = []
        outputs = self.task.get("required_outputs", [])
        for rel in outputs:
            path = self.workspace / rel
            if not path.exists():
                problems.append(f"missing output: {rel}")
                continue
            if path.suffix == ".json":
                try:
                    read_json(path)
                except Exception as exc:
                    problems.append(f"invalid JSON {rel}: {exc}")
        task_type = self.task.get("task_type")
        contract_rel = (
            "outputs/daily_health_summary.json"
            if task_type == "daily_health_update"
            else (outputs[0] if outputs else None)
        )
        contract_keys = OUTPUT_CONTRACTS.get(task_type, [])
        if contract_rel:
            path = self.workspace / contract_rel
            if path.exists() and path.suffix == ".json":
                try:
                    data = read_json(path)
                except Exception:
                    data = None
                if isinstance(data, dict):
                    missing = [key for key in contract_keys if key not in data]
                    if missing:
                        problems.append(f"{contract_rel} missing keys: {', '.join(missing)}")
        if task_type == "daily_health_update" and not (self.workspace / "state/asset_profile.json").exists():
            problems.append("missing output: state/asset_profile.json")
        return {
            "ok": not problems,
            "problems": problems,
            "checked_outputs": len(outputs),
            "expected_top_level_keys": contract_keys,
        }
