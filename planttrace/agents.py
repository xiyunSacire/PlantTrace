from __future__ import annotations

import copy
import json
import math
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .utils import append_jsonl, iso_now, read_json, read_jsonl, read_text, sha256_file, write_json


class TraceRecorder:
    """Append-only trajectory recorder. It records tool calls, not hidden chain-of-thought."""

    def __init__(self, path: Path, task_id: str, agent_name: str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("", encoding="utf-8")
        self.task_id = task_id
        self.agent_name = agent_name
        self.step = 0
        self.meta_path = self.path.with_name("trajectory_meta.json")
        write_json(
            self.meta_path,
            {
                "task_id": task_id,
                "agent": agent_name,
                "format": "planttrace-trace-v0.1",
                "started_at": iso_now(),
                "steps": 0,
            },
        )

    def log(self, tool: str, args: dict[str, Any] | None = None, observation: dict[str, Any] | None = None) -> None:
        self.step += 1
        append_jsonl(
            self.path,
            {
                "step": self.step,
                "time": iso_now(),
                "tool": tool,
                "args": args or {},
                "observation": observation or {},
            },
        )

    def close(self) -> None:
        meta = read_json(self.meta_path)
        meta["steps"] = self.step
        meta["finished_at"] = iso_now()
        write_json(self.meta_path, meta)


class ReferenceAgent:
    """Deterministic baseline used to validate the demo pipeline.

    It is deliberately simple and offline.  A real contest entry can replace this
    class with an LLM/agent runner while keeping the same task, trace and verifier
    contracts.
    """

    name = "reference"

    def run(self, task: dict[str, Any], workspace: Path, run_dir: Path, recorder: TraceRecorder) -> None:
        task_type = task["task_type"]
        if task_type == "weekly_health_diagnosis":
            self._weekly_health_diagnosis(task, workspace, recorder)
        elif task_type == "coverage_gap":
            self._coverage_gap(task, workspace, recorder)
        elif task_type == "daily_health_update":
            self._daily_health_update(task, workspace, recorder)
        elif task_type == "maintenance_plan":
            self._maintenance_plan(task, workspace, recorder)
        elif task_type == "source_log_qc":
            self._source_log_qc(task, workspace, recorder)
        elif task_type == "report_version":
            self._report_version(task, workspace, recorder)
        elif task_type == "audit_countdown":
            self._audit_countdown(task, workspace, recorder)
        elif task_type == "manager_summary":
            self._manager_summary(task, workspace, recorder)
        elif task_type == "maintenance_time_audit":
            self._maintenance_time_audit(task, workspace, recorder)
        elif task_type == "report_fact_check":
            self._report_fact_check(task, workspace, recorder)
        elif task_type == "quality_goal_gap":
            self._quality_goal_gap(task, workspace, recorder)
        elif task_type == "remediation_path":
            self._remediation_path(task, workspace, recorder)
        else:
            raise ValueError(f"unsupported task_type: {task_type}")

    # ---------- task paths ----------
    @staticmethod
    def _paths(task: dict[str, Any]) -> dict[str, str]:
        paths = {
            "failure_mode_graph": "failure_mode_graph.json",
            "check_items": "check_items.csv",
            "logs_dir": "logs",
            "maintenance_history": "maintenance_history.csv",
            "asset_profile": "asset_profile.json",
            "inspection_standard": "inspection_standard/cnc_inspection_standard.md",
            "reports_dir": "reports",
            "calendar": "calendar/maintenance_calendar.md",
            "incoming_logs": "incoming/raw_logs_2026-12-22.jsonl",
        }
        paths.update(task.get("data_paths", {}))
        return paths

    # ---------- file helpers ----------
    def _read_json(self, workspace: Path, rel: str, recorder: TraceRecorder) -> Any:
        path = workspace / rel
        data = read_json(path)
        recorder.log("read_file", {"path": rel}, {"bytes": path.stat().st_size, "sha256": sha256_file(path)})
        return data

    def _read_text(self, workspace: Path, rel: str, recorder: TraceRecorder) -> str:
        path = workspace / rel
        text = read_text(path)
        recorder.log("read_file", {"path": rel}, {"bytes": path.stat().st_size, "sha256": sha256_file(path)})
        return text

    def _read_csv(self, workspace: Path, rel: str, recorder: TraceRecorder) -> list[dict[str, str]]:
        import csv

        path = workspace / rel
        with path.open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        recorder.log("read_file", {"path": rel}, {"bytes": path.stat().st_size, "sha256": sha256_file(path), "rows": len(rows)})
        return rows

    def _read_logs(
        self,
        workspace: Path,
        dates: list[str],
        recorder: TraceRecorder,
        logs_dir: str = "logs",
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for d in dates:
            rel = f"{logs_dir.rstrip('/')}/{d}.jsonl"
            path = workspace / rel
            if not path.exists():
                recorder.log("read_file", {"path": rel}, {"exists": False})
                continue
            part = read_jsonl(path)
            recorder.log("read_file", {"path": rel}, {"bytes": path.stat().st_size, "sha256": sha256_file(path), "rows": len(part)})
            rows.extend(part)
        return rows

    def _write_json(self, workspace: Path, rel: str, data: Any, recorder: TraceRecorder) -> Path:
        path = workspace / rel
        write_json(path, data)
        recorder.log("write_file", {"path": rel}, {"bytes": path.stat().st_size, "sha256": sha256_file(path)})
        return path

    @staticmethod
    def _date_range(start: str, end: str) -> list[str]:
        cur = date.fromisoformat(start)
        last = date.fromisoformat(end)
        if cur > last:
            return []
        result = []
        while cur <= last:
            result.append(cur.isoformat())
            cur += timedelta(days=1)
        return result

    @staticmethod
    def _skill_nodes(graph: dict[str, Any]) -> list[dict[str, Any]]:
        return list(graph["nodes"])

    # ---------- task 1 ----------
    def _weekly_health_diagnosis(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        check_rows = self._read_csv(workspace, paths["check_items"], recorder)
        q_skill = {row["check_id"]: row["failure_mode_id"] for row in check_rows}

        period = task["period"]
        dates = self._date_range(period["start"], period["end"])
        logs = self._read_logs(workspace, dates, recorder, paths["logs_dir"])

        for row in logs:
            qid = row.get("check_id")
            if qid in q_skill and q_skill[qid] != row.get("failure_mode_id"):
                raise ValueError(f"check_items mismatch for {qid}")

        stats = []
        high_risk = []
        stable = []
        min_checks_for_risk = int(task.get("min_checks_for_risk", 8))
        risk_threshold = float(task.get("risk_threshold", 0.70))
        stable_threshold = float(task.get("stable_threshold", 0.80))
        for node in nodes:
            sid = node["failure_mode_id"]
            name = node["name"]
            rows = [row for row in logs if row.get("failure_mode_id") == sid]
            checks = len(rows)
            passed = sum(1 for row in rows if bool(row.get("passed")))
            failed_count = checks - passed
            acc_raw = (passed / checks) if checks else 0.0
            acc_out = round(acc_raw, 4)
            stat = {
                "failure_mode_id": sid,
                "failure_mode_name": name,
                "checks": checks,
                "passed": passed,
                "pass_rate": acc_out,
                "failed_count": failed_count,
            }
            stats.append(stat)
            if checks >= min_checks_for_risk and acc_raw < risk_threshold:
                high_risk.append(
                    {
                        **stat,
                        "evidence_dates": sorted({row["date"] for row in rows if not bool(row.get("passed"))}),
                        "reason": f"通过率 {acc_raw * 100:.1f}%，低于 {risk_threshold * 100:.0f}% 且点检 {checks} 次。",
                    }
                )
            if acc_raw >= stable_threshold:
                stable.append(
                    {
                        "failure_mode_id": sid,
                        "failure_mode_name": name,
                        "checks": checks,
                        "passed": passed,
                        "pass_rate": acc_out,
                    }
                )

        high_risk.sort(key=lambda x: (x["pass_rate"], -x["failed_count"], x["failure_mode_id"]))
        stable.sort(key=lambda x: (-x["pass_rate"], x["failure_mode_id"]))

        total_checks = len(logs)
        total_passed = sum(1 for row in logs if bool(row.get("passed")))
        overall = round(total_passed / total_checks, 4) if total_checks else 0.0
        recommendations = [
            {
                "failure_mode_id": item["failure_mode_id"],
                "action": f"先复检{item['failure_mode_name']}的未通过点检项，再安排专项检修并复核。",
            }
            for item in high_risk
        ]
        weak_names = "、".join(item["failure_mode_name"] for item in high_risk) or "无"
        summary = (
            f"本周期共完成 {total_checks} 次点检，整体通过率 {overall * 100:.2f}%。"
            f"高风险故障模式为：{weak_names}。"
        )
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "period": period,
            "total_checks": total_checks,
            "total_passed": total_passed,
            "overall_pass_rate": overall,
            "mode_stats": stats,
            "high_risk_modes": high_risk,
            "stable_modes": stable,
            "recommendations": recommendations,
            "summary": summary,
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log("compute", {"task_type": "weekly_health_diagnosis"}, {"high_risk_modes": len(high_risk), "checks": total_checks})

    # ---------- task 2 ----------
    def _coverage_gap(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        self._read_text(workspace, paths["inspection_standard"], recorder)
        maintenance_rows = self._read_csv(workspace, paths["maintenance_history"], recorder)

        as_of = date.fromisoformat(task["as_of"])
        window = int(task["maintenance_window_days"])
        cutoff = as_of - timedelta(days=window)

        last_performed: dict[str, str] = {}
        for row in maintenance_rows:
            sid = row["failure_mode_id"]
            reviewed = row["performed_date"]
            if sid not in last_performed or reviewed > last_performed[sid]:
                last_performed[sid] = reviewed

        uncovered = []
        covered = []
        for node in nodes:
            sid = node["failure_mode_id"]
            name = node["name"]
            last = last_performed.get(sid)
            days = (as_of - date.fromisoformat(last)).days if last else None
            if last and date.fromisoformat(last) >= cutoff:
                covered.append(
                    {
                        "failure_mode_id": sid,
                        "failure_mode_name": name,
                        "last_performed": last,
                        "days_since_maintenance": days,
                    }
                )
            else:
                if last is None or days is None or days >= 21:
                    priority = "high"
                elif days >= window:
                    priority = "medium"
                else:
                    priority = "low"
                uncovered.append(
                    {
                        "failure_mode_id": sid,
                        "failure_mode_name": name,
                        "last_performed": last,
                        "days_since_maintenance": days,
                        "priority": priority,
                    }
                )

        def uncovered_key(item: dict[str, Any]) -> tuple[int, int, str]:
            rank = {"high": 0, "medium": 1, "low": 2}[item["priority"]]
            days = item["days_since_maintenance"]
            return (rank, -(days if days is not None else 10**9), item["failure_mode_id"])

        uncovered.sort(key=uncovered_key)
        covered.sort(key=lambda x: x["failure_mode_id"])
        names = "、".join(item["failure_mode_name"] for item in uncovered) or "无"
        summary = (
            f"截至 {task['as_of']}，最近 {window} 天内有保养/复检记录的故障模式 {len(covered)} 个，"
            f"未覆盖点检项 {len(uncovered)} 个：{names}。"
        )
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "maintenance_window_days": window,
            "uncovered_modes": uncovered,
            "covered_modes": covered,
            "summary": summary,
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log("compute", {"task_type": "coverage_gap"}, {"uncovered": len(uncovered), "covered": len(covered)})

    # ---------- task 3 ----------
    def _daily_health_update(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        profile = self._read_json(workspace, paths["asset_profile"], recorder)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        start = task["start_date"]
        end = task["end_date"]
        dates = self._date_range(start, end)
        health_update_rate = float(task["health_update_rate"])
        health_index = {str(k): float(v) for k, v in profile["health_index"].items()}
        history = copy.deepcopy(profile.get("history", []))
        daily_results = []

        for d in dates:
            logs = self._read_logs(workspace, [d], recorder, paths["logs_dir"])
            updates = []
            for node in nodes:
                sid = node["failure_mode_id"]
                rows = [row for row in logs if row.get("failure_mode_id") == sid]
                checks = len(rows)
                if checks == 0:
                    continue
                passed = sum(1 for row in rows if bool(row.get("passed")))
                observed = round(passed / checks, 6)
                before = health_index.get(sid, 0.0)
                after = round(max(0.0, min(1.0, before + health_update_rate * (observed - before))), 6)
                health_index[sid] = after
                updates.append(
                    {
                        "failure_mode_id": sid,
                        "checks": checks,
                        "passed": passed,
                        "observed_pass_rate": observed,
                        "health_before": round(before, 6),
                        "health_after": after,
                    }
                )
            history.append({"date": d, "updates": updates})
            snapshot = {
                **profile,
                "last_updated": d,
                "health_index": {k: health_index[k] for k in sorted(health_index)},
                "history": copy.deepcopy(history),
            }
            self._write_json(workspace, f"outputs/daily/state_{d}.json", snapshot, recorder)
            daily_results.append(
                {
                    "date": d,
                    "health_index": {k: health_index[k] for k in sorted(health_index)},
                    "updates": copy.deepcopy(updates),
                }
            )

        final_state = {
            **profile,
            "last_updated": end,
            "health_index": {k: health_index[k] for k in sorted(health_index)},
            "history": history,
        }
        self._write_json(workspace, "state/asset_profile.json", final_state, recorder)
        summary = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "start_date": start,
            "end_date": end,
            "health_update_rate": health_update_rate,
            "daily_results": daily_results,
            "final_health": {k: health_index[k] for k in sorted(health_index)},
            "summary": (
                f"完成 {len(dates)} 天状态更新，最终平均健康指数 "
                f"{sum(health_index.values()) / max(1, len(health_index)):.3f}。"
            ),
        }
        self._write_json(workspace, "outputs/daily_health_summary.json", summary, recorder)
        recorder.log("compute", {"task_type": "daily_health_update"}, {"days": len(dates)})

    # ---------- shared computation ----------
    @staticmethod
    def _mode_stats(
        nodes: list[dict[str, Any]],
        logs: list[dict[str, Any]],
        min_checks_for_risk: int,
        risk_threshold: float,
        stable_threshold: float,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        stats: list[dict[str, Any]] = []
        high_risk: list[dict[str, Any]] = []
        stable: list[dict[str, Any]] = []
        for node in nodes:
            sid = node["failure_mode_id"]
            name = node["name"]
            rows = [row for row in logs if row.get("failure_mode_id") == sid]
            checks = len(rows)
            passed = sum(1 for row in rows if bool(row.get("passed")))
            failed_count = checks - passed
            acc_raw = (passed / checks) if checks else 0.0
            acc_out = round(acc_raw, 4)
            stat = {
                "failure_mode_id": sid,
                "failure_mode_name": name,
                "checks": checks,
                "passed": passed,
                "pass_rate": acc_out,
                "failed_count": failed_count,
            }
            stats.append(stat)
            if checks >= min_checks_for_risk and acc_raw < risk_threshold:
                high_risk.append(
                    {
                        **stat,
                        "evidence_dates": sorted({row["date"] for row in rows if not bool(row.get("passed"))}),
                        "reason": f"通过率 {acc_raw * 100:.1f}%，低于 {risk_threshold * 100:.0f}% 且点检 {checks} 次。",
                    }
                )
            if acc_raw >= stable_threshold:
                stable.append(
                    {
                        "failure_mode_id": sid,
                        "failure_mode_name": name,
                        "checks": checks,
                        "passed": passed,
                        "pass_rate": acc_out,
                    }
                )
        high_risk.sort(key=lambda item: (item["pass_rate"], -item["failed_count"], item["failure_mode_id"]))
        stable.sort(key=lambda item: (-item["pass_rate"], item["failure_mode_id"]))
        return stats, high_risk, stable

    def _coverage_lists(
        self,
        nodes: list[dict[str, Any]],
        maintenance_rows: list[dict[str, str]],
        as_of: str,
        window: int,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        as_of_date = date.fromisoformat(as_of)
        cutoff = as_of_date - timedelta(days=window)
        last_performed: dict[str, str] = {}
        for row in maintenance_rows:
            sid = row["failure_mode_id"]
            reviewed = row["performed_date"]
            if sid not in last_performed or reviewed > last_performed[sid]:
                last_performed[sid] = reviewed
        uncovered: list[dict[str, Any]] = []
        covered: list[dict[str, Any]] = []
        for node in nodes:
            sid = node["failure_mode_id"]
            name = node["name"]
            last = last_performed.get(sid)
            days = (as_of_date - date.fromisoformat(last)).days if last else None
            if last and date.fromisoformat(last) >= cutoff:
                covered.append(
                    {
                        "failure_mode_id": sid,
                        "failure_mode_name": name,
                        "last_performed": last,
                        "days_since_maintenance": days,
                    }
                )
            else:
                if last is None or days is None or days >= 21:
                    priority = "high"
                elif days >= window:
                    priority = "medium"
                else:
                    priority = "low"
                uncovered.append(
                    {
                        "failure_mode_id": sid,
                        "failure_mode_name": name,
                        "last_performed": last,
                        "days_since_maintenance": days,
                        "priority": priority,
                    }
                )
        uncovered.sort(
            key=lambda item: (
                {"high": 0, "medium": 1, "low": 2}[item["priority"]],
                -(item["days_since_maintenance"] if item["days_since_maintenance"] is not None else 10**9),
                item["failure_mode_id"],
            )
        )
        covered.sort(key=lambda item: item["failure_mode_id"])
        return uncovered, covered

    # ---------- task 4: review plan ----------
    def _maintenance_plan(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        period = task["period"]
        dates = self._date_range(period["start"], period["end"])
        logs = self._read_logs(workspace, dates, recorder, paths["logs_dir"])
        _stats, high_risk, _strong = self._mode_stats(
            nodes,
            logs,
            int(task.get("min_checks_for_risk", 8)),
            float(task.get("risk_threshold", 0.70)),
            float(task.get("stable_threshold", 0.80)),
        )
        as_of = date.fromisoformat(task["as_of"])
        days_n = int(task["days"])
        maintenance_minutes_per_day = int(task["maintenance_minutes_per_day"])
        min_coverage = int(task["min_coverage"])
        plan_dates = [(as_of + timedelta(days=i + 1)).isoformat() for i in range(days_n)]

        if high_risk:
            required_slots = len(high_risk) * min_coverage
            items_per_day = max(1, (required_slots + days_n - 1) // days_n)
            if maintenance_minutes_per_day >= 20:
                items_per_day = max(items_per_day, 2)
            items_per_day = min(items_per_day, max(1, maintenance_minutes_per_day // 5))
            total_slots = days_n * items_per_day
            queue = [high_risk[i % len(high_risk)] for i in range(total_slots)]
        else:
            items_per_day = 0
            queue = []

        day_outputs: list[dict[str, Any]] = []
        coverage: dict[str, dict[str, Any]] = {
            item["failure_mode_id"]: {
                "failure_mode_id": item["failure_mode_id"],
                "failure_mode_name": item["failure_mode_name"],
                "sessions": 0,
                "total_minutes": 0,
            }
            for item in high_risk
        }
        cursor = 0
        for d in plan_dates:
            items = []
            if items_per_day:
                base_minutes = maintenance_minutes_per_day // items_per_day
                remainder = maintenance_minutes_per_day - base_minutes * items_per_day
                for idx in range(items_per_day):
                    skill = queue[cursor % len(queue)]
                    cursor += 1
                    minutes = base_minutes + (remainder if idx == 0 else 0)
                    item = {
                        "failure_mode_id": skill["failure_mode_id"],
                        "failure_mode_name": skill["failure_mode_name"],
                        "minutes": minutes,
                        "activity": f"{skill['failure_mode_name']}专项检修与异常复盘",
                    }
                    items.append(item)
                    coverage[skill["failure_mode_id"]]["sessions"] += 1
                    coverage[skill["failure_mode_id"]]["total_minutes"] += minutes
            day_outputs.append(
                {
                    "date": d,
                    "total_minutes": sum(item["minutes"] for item in items),
                    "items": items,
                }
            )
        weak_ids = [item["failure_mode_id"] for item in high_risk]
        names = "、".join(item["failure_mode_name"] for item in high_risk) or "无"
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "plan_start": plan_dates[0] if plan_dates else None,
            "plan_end": plan_dates[-1] if plan_dates else None,
            "maintenance_minutes_per_day": maintenance_minutes_per_day,
            "min_coverage": min_coverage,
            "high_risk_modes": [{"failure_mode_id": item["failure_mode_id"], "failure_mode_name": item["failure_mode_name"], "pass_rate": item["pass_rate"]} for item in high_risk],
            "days": day_outputs,
            "covered_high_risk_modes": [coverage[sid] for sid in weak_ids],
            "summary": (
                f"从 {plan_dates[0] if plan_dates else task['as_of']} 开始安排 {days_n} 天保养/复检，每天不超过 {maintenance_minutes_per_day} 分钟，"
                f"重点覆盖：{names}。"
            ),
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log("compute", {"task_type": "maintenance_plan"}, {"high_risk_modes": len(high_risk), "days": days_n})

    # ---------- task 5: anomaly report ----------
    def _source_log_qc(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        failure_mode_ids = {node["failure_mode_id"] for node in nodes}
        check_rows = self._read_csv(workspace, paths["check_items"], recorder)
        q_skill = {row["check_id"]: row["failure_mode_id"] for row in check_rows}
        input_file = task.get("input_file") or paths["incoming_logs"]
        raw = self._read_text(workspace, input_file, recorder)
        expected_date = task.get("expected_date") or task["as_of"]
        required = [
            "inspection_id",
            "asset_id",
            "date",
            "check_id",
            "failure_mode_id",
            "passed",
            "score",
            "max_score",
            "duration_sec",
            "attempt",
            "shift",
            "work_order_id",
            "source",
        ]

        issues: list[dict[str, Any]] = []
        valid_inspection_ids: list[str] = []
        seen: set[str] = set()
        seen_work_orders: set[str] = set()
        total_rows = 0
        for line_no, line in enumerate(raw.splitlines(), 1):
            if not line.strip():
                continue
            total_rows += 1
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                issues.append({"line": line_no, "inspection_id": None, "issue": "invalid_json", "field": None, "detail": str(exc)})
                continue
            missing = next((field for field in required if field not in row), None)
            if missing:
                issues.append({"line": line_no, "inspection_id": row.get("inspection_id"), "issue": "missing_field", "field": missing, "detail": f"missing required field: {missing}"})
                continue
            if row.get("asset_id") != task["asset_id"]:
                issues.append({"line": line_no, "inspection_id": row.get("inspection_id"), "issue": "asset_mismatch", "field": "asset_id", "detail": f"expected {task['asset_id']}"})
                continue
            try:
                parsed_date = date.fromisoformat(str(row["date"]))
            except ValueError:
                issues.append({"line": line_no, "inspection_id": row.get("inspection_id"), "issue": "invalid_date", "field": "date", "detail": str(row.get("date"))})
                continue
            if not isinstance(row.get("passed"), bool):
                issues.append({"line": line_no, "inspection_id": row.get("inspection_id"), "issue": "invalid_passed", "field": "passed", "detail": repr(row.get("passed"))})
                continue
            qid = row.get("check_id")
            if qid not in q_skill:
                issues.append({"line": line_no, "inspection_id": row.get("inspection_id"), "issue": "unknown_check", "field": "check_id", "detail": str(qid)})
                continue
            sid = row.get("failure_mode_id")
            if sid not in failure_mode_ids:
                issues.append({"line": line_no, "inspection_id": row.get("inspection_id"), "issue": "unknown_mode", "field": "failure_mode_id", "detail": str(sid)})
                continue
            if q_skill[qid] != sid:
                issues.append({"line": line_no, "inspection_id": row.get("inspection_id"), "issue": "mode_mismatch", "field": "failure_mode_id", "detail": f"{qid} belongs to {q_skill[qid]}"})
                continue
            inspection_id = row["inspection_id"]
            if inspection_id in seen:
                issues.append({"line": line_no, "inspection_id": inspection_id, "issue": "duplicate_inspection_id", "field": "inspection_id", "detail": "inspection_id already seen"})
                continue
            work_order_id = str(row.get("work_order_id"))
            if work_order_id in seen_work_orders:
                issues.append({"line": line_no, "inspection_id": inspection_id, "issue": "duplicate_work_order_id", "field": "work_order_id", "detail": "work_order_id already seen"})
                continue
            if parsed_date.isoformat() != expected_date:
                issues.append({"line": line_no, "inspection_id": inspection_id, "issue": "date_mismatch", "field": "date", "detail": f"expected {expected_date}"})
                continue
            seen.add(inspection_id)
            seen_work_orders.add(work_order_id)
            valid_inspection_ids.append(inspection_id)

        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "file": input_file,
            "expected_date": expected_date,
            "total_rows": total_rows,
            "valid_rows": len(valid_inspection_ids),
            "invalid_rows": total_rows - len(valid_inspection_ids),
            "valid_inspection_ids": valid_inspection_ids,
            "issues": issues,
            "summary": (
                f"共检查 {total_rows} 行，有效 {len(valid_inspection_ids)} 行，异常 {total_rows - len(valid_inspection_ids)} 行；"
                f"异常类型包括：{', '.join(sorted({item['issue'] for item in issues})) or '无'}。"
            ),
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log("compute", {"task_type": "source_log_qc"}, {"total_rows": total_rows, "invalid_rows": len(issues)})

    # ---------- task 6: report version ----------
    def _report_version(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        reports_dir = paths["reports_dir"].rstrip("/")
        directory = workspace / reports_dir
        files = sorted(p.name for p in directory.iterdir() if p.is_file())
        recorder.log("list_dir", {"path": reports_dir}, {"files": files})
        as_of = date.fromisoformat(task["as_of"])
        candidates: list[tuple[date, str]] = []
        for name in files:
            match = re.fullmatch(r"weekly_equipment_report_(\d{4}-\d{2}-\d{2})\.md", name)
            if match:
                report_date = date.fromisoformat(match.group(1))
                if report_date <= as_of:
                    candidates.append((report_date, name))
        if not candidates:
            raise ValueError(f"no report found on or before {task['as_of']} under {reports_dir}")
        candidates.sort()
        latest_date, latest_name = candidates[-1]
        latest_text = self._read_text(workspace, f"{reports_dir}/{latest_name}", recorder)
        claims = []
        for line in latest_text.splitlines():
            stripped = line.strip()
            if stripped.startswith("- "):
                claims.append(stripped[2:].strip())
        superseded = [name for d, name in candidates if name != latest_name]
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "latest_report": latest_name,
            "report_date": latest_date.isoformat(),
            "superseded_reports": superseded,
            "claims": claims,
            "summary": f"截至 {task['as_of']}，最新历史设备周报是 {latest_name}（{latest_date.isoformat()}），其要点 {len(claims)} 条。",
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log("compute", {"task_type": "report_version"}, {"latest_report": latest_name, "claims": len(claims)})

    # ---------- task 7: exam countdown ----------
    def _audit_countdown(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        calendar_text = self._read_text(workspace, paths["calendar"], recorder)
        profile = self._read_json(workspace, paths["asset_profile"], recorder)
        pattern = re.compile(r"^\s*-\s*(\d{4}-\d{2}-\d{2})[：:]\s*(.+?)\s*$", re.MULTILINE)
        events = []
        for match in pattern.finditer(calendar_text):
            title = match.group(2).strip().rstrip("。")
            events.append((date.fromisoformat(match.group(1)), title))
        if not events:
            raise ValueError("no audit or maintenance event found in calendar")
        audit_date, audit_title = next(
            (item for item in events if ("审核" in item[1] or "保养" in item[1])),
            events[0],
        )
        as_of = date.fromisoformat(task["as_of"])
        days_to_audit = (audit_date - as_of).days
        study_days = max(0, days_to_audit - 1)
        maintenance_minutes_per_day = int(profile.get("preferred_maintenance_minutes_per_day", 0))
        total_minutes = study_days * maintenance_minutes_per_day
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "audit_date": audit_date.isoformat(),
            "audit_title": audit_title,
            "days_to_audit": days_to_audit,
            "maintenance_days_available": study_days,
            "maintenance_minutes_per_day": maintenance_minutes_per_day,
            "total_maintenance_minutes": total_minutes,
            "summary": (
                f"距离《{audit_title}》还有 {days_to_audit} 天；从 {task['as_of']} 之后到审核/保养前一天共有 {study_days} 个可保养日，"
                f"按每天 {maintenance_minutes_per_day} 分钟计算，共 {total_minutes} 分钟。"
            ),
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log("compute", {"task_type": "audit_countdown"}, {"days_to_audit": days_to_audit, "study_days": study_days})

    # ---------- task 8: parent summary ----------
    def _manager_summary(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        self._read_csv(workspace, paths["check_items"], recorder)
        period = task["period"]
        dates = self._date_range(period["start"], period["end"])
        logs = self._read_logs(workspace, dates, recorder, paths["logs_dir"])
        maintenance_rows = self._read_csv(workspace, paths["maintenance_history"], recorder)
        stats, high_risk, stable = self._mode_stats(
            nodes,
            logs,
            int(task.get("min_checks_for_risk", 8)),
            float(task.get("risk_threshold", 0.70)),
            float(task.get("stable_threshold", 0.80)),
        )
        uncovered, covered = self._coverage_lists(
            nodes,
            maintenance_rows,
            task["as_of"],
            int(task.get("maintenance_window_days", 14)),
        )
        total_checks = len(logs)
        total_passed = sum(1 for row in logs if bool(row.get("passed")))
        overall = round(total_passed / total_checks, 4) if total_checks else 0.0
        weak_ids = {item["failure_mode_id"] for item in high_risk}
        focus = [
            {"failure_mode_id": item["failure_mode_id"], "failure_mode_name": item["failure_mode_name"], "reason": f"本周通过率 {item['pass_rate'] * 100:.1f}%"}
            for item in high_risk
        ]
        for item in uncovered:
            if item["failure_mode_id"] not in weak_ids:
                focus.append(
                    {
                        "failure_mode_id": item["failure_mode_id"],
                        "failure_mode_name": item["failure_mode_name"],
                        "reason": f"最近 {item['days_since_maintenance']} 天未保养/复检" if item["days_since_maintenance"] is not None else "从未保养/复检",
                    }
                )
        weak_names = "、".join(item["failure_mode_name"] for item in high_risk) or "无"
        strong_names = "、".join(item["failure_mode_name"] for item in stable) or "暂无"
        uncovered_names = "、".join(item["failure_mode_name"] for item in uncovered) or "无"
        talking = [
            f"本周共完成 {total_checks} 次点检，整体通过率 {overall * 100:.1f}%。",
            f"需要重点关注的故障模式：{weak_names}。",
            f"最近 {int(task.get('maintenance_window_days', 14))} 天未保养/复检的故障模式：{uncovered_names}。",
            f"目前表现较好的故障模式：{strong_names}。",
        ]
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "period": period,
            "as_of": task["as_of"],
            "total_checks": total_checks,
            "total_passed": total_passed,
            "overall_pass_rate": overall,
            "mode_stats": stats,
            "high_risk_modes": [{"failure_mode_id": item["failure_mode_id"], "failure_mode_name": item["failure_mode_name"], "pass_rate": item["pass_rate"], "checks": item["checks"], "failed_count": item["failed_count"]} for item in high_risk],
            "stable_modes": stable,
            "uncovered_modes": uncovered,
            "next_week_focus": focus,
            "manager_talking_points": talking,
            "summary": f"本周{task.get('asset_type_label', task['asset_type'])}点检完成 {total_checks} 次，整体通过率 {overall * 100:.1f}%。高风险故障模式为 {weak_names}；近期未覆盖故障模式为 {uncovered_names}。",
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log("compute", {"task_type": "manager_summary"}, {"high_risk": len(high_risk), "uncovered": len(uncovered)})

    # ---------- task 9: time audit ----------
    @staticmethod
    def _seconds(value: Any) -> int:
        try:
            return int(float(value or 0))
        except (TypeError, ValueError):
            return 0

    def _maintenance_time_audit(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        self._read_csv(workspace, paths["check_items"], recorder)
        period = task["period"]
        dates = self._date_range(period["start"], period["end"])
        logs = self._read_logs(workspace, dates, recorder, paths["logs_dir"])
        maintenance_rows = self._read_csv(workspace, paths["maintenance_history"], recorder)

        total_time_all = sum(self._seconds(row.get("duration_sec")) for row in logs)
        mode_time: list[dict[str, Any]] = []
        raw_pass_rate: dict[str, float] = {}
        for node in nodes:
            sid = node["failure_mode_id"]
            rows = [row for row in logs if row.get("failure_mode_id") == sid]
            checks = len(rows)
            passed = sum(1 for row in rows if bool(row.get("passed")))
            total_time = sum(self._seconds(row.get("duration_sec")) for row in rows)
            acc_raw = (passed / checks) if checks else 0.0
            raw_pass_rate[sid] = acc_raw
            mode_time.append(
                {
                    "failure_mode_id": sid,
                    "failure_mode_name": node["name"],
                    "checks": checks,
                    "passed": passed,
                    "pass_rate": round(acc_raw, 4),
                    "total_duration_sec": total_time,
                    "avg_duration_sec": round(total_time / checks, 1) if checks else 0.0,
                    "seconds_per_pass": round(total_time / passed, 1) if passed else None,
                    "time_share": round(total_time / total_time_all, 4) if total_time_all else 0.0,
                }
            )
        day_duration: list[dict[str, Any]] = []
        for d in dates:
            rows = [row for row in logs if row.get("date") == d]
            checks = len(rows)
            passed = sum(1 for row in rows if bool(row.get("passed")))
            total_time = sum(self._seconds(row.get("duration_sec")) for row in rows)
            day_duration.append(
                {
                    "date": d,
                    "checks": checks,
                    "passed": passed,
                    "pass_rate": round(passed / checks, 4) if checks else 0.0,
                    "total_duration_sec": total_time,
                    "avg_duration_sec": round(total_time / checks, 1) if checks else 0.0,
                }
            )

        total_checks = len(logs)
        total_passed = sum(1 for row in logs if bool(row.get("passed")))
        overall = round(total_passed / total_checks, 4) if total_checks else 0.0
        slow_avg = float(task.get("slow_avg_duration_sec", 90))
        weak_min = int(task.get("min_checks_for_risk", 8))
        risk_threshold = float(task.get("risk_threshold", 0.70))
        slow_entries = sorted(
            (item for item in mode_time if item["avg_duration_sec"] >= slow_avg),
            key=lambda item: (-item["avg_duration_sec"], item["failure_mode_id"]),
        )
        slow_modes = [item["failure_mode_id"] for item in slow_entries]
        slow_and_high_risk = [
            item["failure_mode_id"]
            for item in slow_entries
            if item["checks"] >= weak_min and raw_pass_rate[item["failure_mode_id"]] < risk_threshold
        ]
        slowest = min(mode_time, key=lambda item: (-item["avg_duration_sec"], item["failure_mode_id"])) if mode_time else None
        fastest = min(mode_time, key=lambda item: (item["avg_duration_sec"], item["failure_mode_id"])) if mode_time else None
        maintenance_minutes_by_mode = {node["failure_mode_id"]: 0 for node in nodes}
        for row in maintenance_rows:
            sid = row.get("failure_mode_id")
            if sid in maintenance_minutes_by_mode:
                maintenance_minutes_by_mode[sid] += self._seconds(row.get("duration_min"))
        maintenance_minutes_total = sum(maintenance_minutes_by_mode.values())
        total_minutes = round(total_time_all / 60, 1)
        avg_per_attempt = round(total_time_all / total_checks, 1) if total_checks else 0.0

        def brief(item: dict[str, Any] | None) -> dict[str, Any] | None:
            if item is None:
                return None
            return {"failure_mode_id": item["failure_mode_id"], "failure_mode_name": item["failure_mode_name"], "avg_duration_sec": item["avg_duration_sec"]}

        slowest_name = slowest["failure_mode_name"] if slowest else "无"
        slowest_avg = slowest["avg_duration_sec"] if slowest else 0.0
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "period": period,
            "total_checks": total_checks,
            "total_passed": total_passed,
            "overall_pass_rate": overall,
            "total_duration_sec": total_time_all,
            "total_duration_minutes": total_minutes,
            "avg_duration_per_check_sec": avg_per_attempt,
            "mode_time": mode_time,
            "day_duration": day_duration,
            "slow_modes": slow_modes,
            "slow_and_high_risk": slow_and_high_risk,
            "slowest_mode": brief(slowest),
            "fastest_mode": brief(fastest),
            "maintenance_minutes_by_mode": maintenance_minutes_by_mode,
            "maintenance_sessions": len(maintenance_rows),
            "maintenance_minutes_total": maintenance_minutes_total,
            "summary": (
                f"本周期共完成 {total_checks} 次点检，累计用时 {total_minutes} 分钟，平均每次点检 {avg_per_attempt} 秒；"
                f"用时最长的故障模式是{slowest_name}（平均 {slowest_avg} 秒）。"
            ),
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log(
            "compute",
            {"task_type": "maintenance_time_audit"},
            {"total_duration_sec": total_time_all, "slow_modes": slow_modes},
        )

    # ---------- task 10: report fact check ----------
    def _report_fact_check(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        self._read_csv(workspace, paths["check_items"], recorder)
        period = task["period"]
        dates = self._date_range(period["start"], period["end"])
        logs = self._read_logs(workspace, dates, recorder, paths["logs_dir"])
        maintenance_rows = self._read_csv(workspace, paths["maintenance_history"], recorder)

        reports_dir = paths["reports_dir"].rstrip("/")
        directory = workspace / reports_dir
        files = sorted(p.name for p in directory.iterdir() if p.is_file())
        recorder.log("list_dir", {"path": reports_dir}, {"files": files})
        as_of = date.fromisoformat(task["as_of"])
        candidates: list[tuple[date, str]] = []
        for name in files:
            match = re.fullmatch(r"weekly_equipment_report_(\d{4}-\d{2}-\d{2})\.md", name)
            if match:
                report_date = date.fromisoformat(match.group(1))
                if report_date <= as_of:
                    candidates.append((report_date, name))
        if not candidates:
            raise ValueError(f"no report found on or before {task['as_of']} under {reports_dir}")
        candidates.sort()
        latest_date, latest_name = candidates[-1]
        latest_text = self._read_text(workspace, f"{reports_dir}/{latest_name}", recorder)
        claims = [
            line.strip()[2:].strip()
            for line in latest_text.splitlines()
            if line.strip().startswith("- ")
        ]

        stats, high_risk, _strong = self._mode_stats(
            nodes,
            logs,
            int(task.get("min_checks_for_risk", 8)),
            float(task.get("risk_threshold", 0.70)),
            float(task.get("stable_threshold", 0.80)),
        )
        uncovered, _covered = self._coverage_lists(
            nodes,
            maintenance_rows,
            task["as_of"],
            int(task.get("maintenance_window_days", 14)),
        )
        weak_ids = {item["failure_mode_id"] for item in high_risk}
        uncovered_ids = {item["failure_mode_id"] for item in uncovered}
        stat_by_id = {item["failure_mode_id"]: item for item in stats}
        joined = " ".join(claims)
        mode_facts = []
        mentioned_ids: set[str] = set()
        attention_ids: set[str] = set()
        for node in nodes:
            sid = node["failure_mode_id"]
            is_weak = sid in weak_ids
            is_uncovered = sid in uncovered_ids
            mentioned = node["name"] in joined
            if mentioned:
                mentioned_ids.add(sid)
            if is_weak or is_uncovered:
                attention_ids.add(sid)
            mode_facts.append(
                {
                    "failure_mode_id": sid,
                    "failure_mode_name": node["name"],
                    "pass_rate": stat_by_id[sid]["pass_rate"],
                    "high_risk": is_weak,
                    "uncovered": is_uncovered,
                    "mentioned_in_report": mentioned,
                    "attention": is_weak or is_uncovered,
                }
            )
        total_checks = len(logs)
        total_passed = sum(1 for row in logs if bool(row.get("passed")))
        overall = round(total_passed / total_checks, 4) if total_checks else 0.0
        neglected = sorted(attention_ids - mentioned_ids)
        resolved = sorted(mentioned_ids - attention_ids)
        report_predates = latest_date.isoformat() < period["start"]
        weak_names = "、".join(node["name"] for node in nodes if node["failure_mode_id"] in weak_ids) or "无"
        uncovered_names = "、".join(node["name"] for node in nodes if node["failure_mode_id"] in uncovered_ids) or "无"
        neglected_names = "、".join(node["name"] for node in nodes if node["failure_mode_id"] in set(neglected)) or "无"
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "period": period,
            "maintenance_window_days": int(task.get("maintenance_window_days", 14)),
            "latest_report": latest_name,
            "report_date": latest_date.isoformat(),
            "report_claims": claims,
            "report_predates_period": report_predates,
            "fresh_stats": {
                "total_checks": total_checks,
                "total_passed": total_passed,
                "overall_pass_rate": overall,
            },
            "mode_facts": mode_facts,
            "high_risk_mode_ids": sorted(weak_ids),
            "uncovered_mode_ids": sorted(uncovered_ids),
            "attention_failure_mode_ids": sorted(attention_ids),
            "mentioned_failure_mode_ids": sorted(mentioned_ids),
            "neglected_risks": neglected,
            "resolved_risks": resolved,
            "summary": (
                f"截至 {task['as_of']}，最新历史设备周报为 {latest_name}（{latest_date.isoformat()}）"
                f"{'，其内容早于本期统计时段' if report_predates else ''}。"
                f"本期高风险故障模式：{weak_names}；未保养/复检故障模式：{uncovered_names}；"
                f"报告未覆盖的风险点：{neglected_names}。"
            ),
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log(
            "compute",
            {"task_type": "report_fact_check"},
            {"latest_report": latest_name, "neglected_risks": neglected},
        )

    # ---------- task 11: goal gap ----------
    def _quality_goal_gap(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        self._read_csv(workspace, paths["check_items"], recorder)
        period = task["period"]
        dates = self._date_range(period["start"], period["end"])
        logs = self._read_logs(workspace, dates, recorder, paths["logs_dir"])
        profile = self._read_json(workspace, paths["asset_profile"], recorder)
        health_index = {str(k): float(v) for k, v in profile.get("health_index", {}).items()}
        stats, _weak, _strong = self._mode_stats(
            nodes,
            logs,
            int(task.get("min_checks_for_risk", 8)),
            float(task.get("risk_threshold", 0.70)),
            float(task.get("stable_threshold", 0.80)),
        )
        target_skill = float(task.get("target_mode_pass_rate", 0.80))
        target_overall = float(task.get("target_overall_pass_rate", 0.85))
        focus_mode_count = int(task.get("focus_mode_count", 3))
        node_by_id = {node["failure_mode_id"]: node for node in nodes}

        gaps: list[dict[str, Any]] = []
        for stat in stats:
            sid = stat["failure_mode_id"]
            node = node_by_id[sid]
            weight = float(node.get("criticality", 0.0))
            pass_rate = float(stat["pass_rate"])
            gap = round(max(0.0, target_skill - pass_rate), 4)
            weighted_gap = round(weight * gap, 4)
            extra = math.ceil(round(gap * stat["checks"], 6)) if stat["checks"] else 0
            gaps.append(
                {
                    "failure_mode_id": sid,
                    "failure_mode_name": node["name"],
                    "criticality": weight,
                    "checks": stat["checks"],
                    "passed": stat["passed"],
                    "pass_rate": pass_rate,
                    "health_index": health_index.get(sid, 0.0),
                    "gap": gap,
                    "weighted_gap": weighted_gap,
                    "extra_passes_needed": int(extra),
                }
            )
        gaps.sort(key=lambda item: (-item["weighted_gap"], item["pass_rate"], item["failure_mode_id"]))
        for rank, item in enumerate(gaps, 1):
            item["priority_rank"] = rank
        weighted_pass_rate = round(
            sum(float(node_by_id[stat["failure_mode_id"]].get("criticality", 0.0)) * float(stat["pass_rate"]) for stat in stats),
            4,
        )
        overall_gap = round(max(0.0, target_overall - weighted_pass_rate), 4)
        total_weighted_gap = round(sum(item["weighted_gap"] for item in gaps), 4)
        projected = round(min(1.0, weighted_pass_rate + total_weighted_gap), 4)
        focus_modes = [item["failure_mode_id"] for item in gaps[:focus_mode_count]]
        focus_names = "、".join(item["failure_mode_name"] for item in gaps[:focus_mode_count]) or "无"
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "period": period,
            "target_mode_pass_rate": target_skill,
            "target_overall_pass_rate": target_overall,
            "focus_mode_count": focus_mode_count,
            "weighted_pass_rate": weighted_pass_rate,
            "overall_gap": overall_gap,
            "total_weighted_gap": total_weighted_gap,
            "projected_weighted_pass_rate_if_targets_met": projected,
            "mode_gaps": gaps,
            "focus_modes": focus_modes,
            "summary": (
                f"按点检标准权重计算的当前加权通过率为 {weighted_pass_rate * 100:.2f}%，"
                f"距目标 {target_overall * 100:.0f}% 还差 {overall_gap * 100:.2f} 个百分点；优先补强：{focus_names}。"
            ),
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log(
            "compute",
            {"task_type": "quality_goal_gap"},
            {"weighted_pass_rate": weighted_pass_rate, "focus_modes": focus_modes},
        )

    # ---------- task 12: prerequisite-aware learning path ----------
    def _remediation_path(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        self._read_csv(workspace, paths["check_items"], recorder)
        period = task["period"]
        dates = self._date_range(period["start"], period["end"])
        logs = self._read_logs(workspace, dates, recorder, paths["logs_dir"])
        profile = self._read_json(workspace, paths["asset_profile"], recorder)
        health_index = {str(k): float(v) for k, v in profile.get("health_index", {}).items()}
        threshold = float(task.get("health_threshold", 0.75))
        stats, high_risk, _strong = self._mode_stats(
            nodes,
            logs,
            int(task.get("min_checks_for_risk", 8)),
            float(task.get("risk_threshold", 0.70)),
            float(task.get("stable_threshold", 0.80)),
        )
        node_by_id = {node["failure_mode_id"]: node for node in nodes}
        stat_by_id = {item["failure_mode_id"]: item for item in stats}

        def direct_prereqs(sid: str) -> list[str]:
            return [str(p) for p in node_by_id[sid].get("prerequisites", []) if p in node_by_id]

        ancestor_ids: set[str] = set()
        for item in high_risk:
            stack = list(direct_prereqs(item["failure_mode_id"]))
            seen: set[str] = set()
            while stack:
                prereq = stack.pop()
                if prereq in seen:
                    continue
                seen.add(prereq)
                stack.extend(direct_prereqs(prereq))
            ancestor_ids |= seen
        prerequisite_gaps = sorted(sid for sid in ancestor_ids if health_index.get(sid, 0.0) < threshold)
        weak_ids = [item["failure_mode_id"] for item in high_risk]
        weak_set = set(weak_ids)
        gap_set = set(prerequisite_gaps)
        targets = weak_set | gap_set
        pending = set(targets)
        ordered: list[str] = []
        while pending:
            available = [sid for sid in pending if all(p not in pending for p in direct_prereqs(sid))]
            if not available:
                available = list(pending)
            sid = min(
                available,
                key=lambda value: (
                    -float(node_by_id[value].get("criticality", 0.0)),
                    health_index.get(value, 0.0),
                    value,
                ),
            )
            ordered.append(sid)
            pending.remove(sid)

        sequence = []
        for order, sid in enumerate(ordered, 1):
            node = node_by_id[sid]
            reasons = []
            if sid in weak_set:
                reasons.append("high_risk")
            if sid in gap_set:
                reasons.append("prerequisite_gap")
            sequence.append(
                {
                    "order": order,
                    "failure_mode_id": sid,
                    "failure_mode_name": node["name"],
                    "reason": "+".join(reasons),
                    "health_index": health_index.get(sid, 0.0),
                    "pass_rate": stat_by_id[sid]["pass_rate"],
                    "criticality": float(node.get("criticality", 0.0)),
                    "prerequisites": direct_prereqs(sid),
                    "blocked_by": [p for p in direct_prereqs(sid) if p in targets],
                }
            )
        names = " → ".join(item["failure_mode_name"] for item in sequence) or "无"
        output = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "period": period,
            "health_threshold": threshold,
            "min_checks_for_risk": int(task.get("min_checks_for_risk", 8)),
            "risk_threshold": float(task.get("risk_threshold", 0.70)),
            "stable_threshold": float(task.get("stable_threshold", 0.80)),
            "high_risk_mode_ids": weak_ids,
            "prerequisite_gap_ids": prerequisite_gaps,
            "target_failure_mode_ids": sorted(targets),
            "remediation_sequence": sequence,
            "total_targets": len(targets),
            "summary": (
                f"共需关注 {len(targets)} 个故障模式（高风险 {len(weak_ids)} 个，前置基础缺口 {len(prerequisite_gaps)} 个）。"
                f"建议处置顺序：{names}。"
            ),
        }
        self._write_json(workspace, task["required_outputs"][0], output, recorder)
        recorder.log(
            "compute",
            {"task_type": "remediation_path"},
            {"targets": sorted(targets), "sequence": ordered},
        )


class LLMConfigError(RuntimeError):
    pass


class LLMResponseError(RuntimeError):
    pass


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    temperature: float = 0.0
    max_tokens: int = 4096
    timeout: int = 180
    reasoning_effort: str | None = None
    thinking: str | None = None

    @classmethod
    def from_env(cls) -> "LLMConfig":
        base_url = os.environ.get("PLANTRACE_LLM_BASE_URL", "https://api-inference.modelscope.cn/v1").rstrip("/")
        api_key = (
            os.environ.get("PLANTRACE_LLM_API_KEY")
            or os.environ.get("DEEPSEEK_API_KEY")
            or os.environ.get("MODELSCOPE_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
            or ""
        )
        model = os.environ.get("PLANTRACE_LLM_MODEL", "")
        if not api_key:
            raise LLMConfigError(
                "未找到 LLM API Key。请设置 PLANTRACE_LLM_API_KEY、DEEPSEEK_API_KEY、"
                "MODELSCOPE_API_KEY 或 OPENAI_API_KEY。"
            )
        if not model:
            raise LLMConfigError(
                "未指定 LLM 模型。请设置 PLANTRACE_LLM_MODEL，例如 deepseek-flash 或 Qwen/Qwen3-235B-A22B-Instruct-2507。"
            )
        try:
            temperature = float(os.environ.get("PLANTRACE_LLM_TEMPERATURE", "0"))
            max_tokens = int(os.environ.get("PLANTRACE_LLM_MAX_TOKENS", "4096"))
            timeout = int(os.environ.get("PLANTRACE_LLM_TIMEOUT", "180"))
        except ValueError as exc:
            raise LLMConfigError(f"LLM 环境变量格式错误：{exc}") from exc
        reasoning_effort = os.environ.get("PLANTRACE_LLM_REASONING_EFFORT") or None
        thinking = os.environ.get("PLANTRACE_LLM_THINKING") or None
        if thinking is not None and thinking not in {"enabled", "disabled"}:
            raise LLMConfigError("PLANTRACE_LLM_THINKING 只能是 enabled 或 disabled。")
        return cls(
            base_url=base_url,
            api_key=api_key,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            reasoning_effort=reasoning_effort,
            thinking=thinking,
        )

    @classmethod
    def from_profile(cls, profile: dict[str, Any]) -> "LLMConfig":
        """Build a config from a non-secret profile dict (see configs/llm_profiles.json)."""
        base_url = str(profile.get("base_url") or "https://api-inference.modelscope.cn/v1").rstrip("/")
        key_envs = profile.get("api_key_env") or [
            "PLANTRACE_LLM_API_KEY",
            "DEEPSEEK_API_KEY",
            "MODELSCOPE_API_KEY",
            "OPENAI_API_KEY",
        ]
        if isinstance(key_envs, str):
            key_envs = [key_envs]
        api_key = ""
        for name in key_envs:
            value = os.environ.get(name)
            if value:
                api_key = value
                break
        model = str(profile.get("model") or "")
        if not api_key and profile.get("auth") == "none":
            # Local servers such as Ollama do not require a real API key.
            api_key = str(profile.get("api_key") or "ollama")
        if not api_key:
            raise LLMConfigError(
                "未找到 profile 需要的 API Key。请设置以下任一环境变量：" + "、".join(key_envs)
            )
        if not model:
            raise LLMConfigError("profile 缺少 model 字段。")
        try:
            temperature = float(profile.get("temperature", 0.0))
            max_tokens = int(profile.get("max_tokens", 4096))
            timeout = int(profile.get("timeout", 180))
        except (TypeError, ValueError) as exc:
            raise LLMConfigError(f"profile 数值字段格式错误：{exc}") from exc
        reasoning_effort = profile.get("reasoning_effort") or None
        thinking = profile.get("thinking") or None
        if thinking is not None and thinking not in {"enabled", "disabled"}:
            raise LLMConfigError("profile 的 thinking 只能是 enabled 或 disabled。")
        return cls(
            base_url=base_url,
            api_key=api_key,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            reasoning_effort=reasoning_effort,
            thinking=thinking,
        )


class OpenAICompatibleClient:
    """Minimal standard-library client for OpenAI-compatible chat completions."""

    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | None = None,
    ) -> dict[str, Any]:
        url = self.config.base_url.rstrip("/") + "/chat/completions"
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }
        if self.config.reasoning_effort:
            payload["reasoning_effort"] = self.config.reasoning_effort
        if self.config.thinking:
            payload["thinking"] = {"type": self.config.thinking}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice or "auto"
        if os.environ.get("PLANTRACE_LLM_JSON_MODE", "0").lower() in {"1", "true", "yes"}:
            payload["response_format"] = {"type": "json_object"}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1000]
            raise LLMResponseError(f"LLM HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise LLMResponseError(f"LLM request failed: {exc}") from exc
        try:
            data = json.loads(raw)
            choice = data["choices"][0]
            message = choice["message"]
            content = message.get("content")
            tool_calls = message.get("tool_calls") or []
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise LLMResponseError(f"LLM response format unexpected: {raw[:1000]}") from exc
        if content is None and not tool_calls:
            raise LLMResponseError("LLM returned empty content")
        return {
            "content": content or "",
            "tool_calls": tool_calls,
            "usage": data.get("usage"),
            "finish_reason": choice.get("finish_reason"),
            "response_id": data.get("id"),
        }


SCHEMA_HINTS: dict[str, str] = {
    "daily_health_update": (
        "输出 JSON：每日状态写到 outputs/daily/state_<YYYY-MM-DD>.json（完整画像，含 asset_id、last_updated、health_index、history）；"
        "最终画像覆盖 state/asset_profile.json；"
        "outputs/daily_health_summary.json：{task_id, asset_id, asset_type, start_date, end_date, health_update_rate, "
        "daily_results:[{date, health_index:{failure_mode_id:value}, updates:[{failure_mode_id, checks, passed, observed_pass_rate, "
        "health_before, health_after}]}], final_health:{failure_mode_id:value}, summary}。"
        "EMA：health_after = clamp(health_before + health_update_rate * (observed_pass_rate - health_before), 0, 1) = "
        "clamp(health_before + health_update_rate * (passed/checks - health_before), 0, 1)；无点检的故障模式保持不变。"
        "history 为逐日累积列表，每天追加 {date, updates}；数值保留 6 位小数，observed_pass_rate = round(passed/checks, 6)。"
    ),
    "weekly_health_diagnosis": (
        "输出 JSON：{task_id, asset_id, asset_type, period:{start,end}, total_checks, total_passed, overall_pass_rate, "
        "mode_stats:[{failure_mode_id,failure_mode_name,checks,passed,pass_rate,failed_count}], "
        "high_risk_modes:[{failure_mode_id,failure_mode_name,checks,passed,pass_rate,failed_count,evidence_dates,reason}], "
        "stable_modes:[{failure_mode_id,failure_mode_name,checks,passed,pass_rate}], "
        "recommendations:[{failure_mode_id,action}], summary}"
    ),
    "coverage_gap": (
        "输出 JSON：{task_id, asset_id, asset_type, as_of, maintenance_window_days, "
        "uncovered_modes:[{failure_mode_id,failure_mode_name,last_performed,days_since_maintenance,priority}], "
        "covered_modes:[{failure_mode_id,failure_mode_name,last_performed,days_since_maintenance}], summary}"
    ),
    "maintenance_plan": (
        "输出 JSON：{task_id, asset_id, asset_type, as_of, plan_start, plan_end, maintenance_minutes_per_day, min_coverage, "
        "high_risk_modes:[{failure_mode_id,failure_mode_name,pass_rate}], "
        "days:[{date,total_minutes,items:[{failure_mode_id,failure_mode_name,minutes,activity}]}], "
        "covered_high_risk_modes:[{failure_mode_id,failure_mode_name,sessions,total_minutes}], summary}"
    ),
    "source_log_qc": (
        "输出 JSON：{task_id, asset_id, asset_type, as_of, file, expected_date, total_rows, valid_rows, invalid_rows, "
        "valid_inspection_ids:[...], issues:[{line,inspection_id,issue,field,detail}], summary}。"
        "issue 可选：missing_field、asset_mismatch、invalid_date、invalid_passed、unknown_check、"
        "unknown_mode、mode_mismatch、duplicate_inspection_id、duplicate_work_order_id、date_mismatch。"
    ),
    "report_version": (
        "输出 JSON：{task_id, asset_id, asset_type, as_of, latest_report, report_date, "
        "superseded_reports:[...], claims:[...], summary}"
    ),
    "audit_countdown": (
        "输出 JSON：{task_id, asset_id, asset_type, as_of, audit_date, audit_title, days_to_audit, "
        "maintenance_days_available, maintenance_minutes_per_day, total_maintenance_minutes, summary}"
    ),
    "manager_summary": (
        "输出 JSON：{task_id, asset_id, asset_type, period:{start,end}, as_of, total_checks, total_passed, overall_pass_rate, "
        "mode_stats:[...], high_risk_modes:[{failure_mode_id,failure_mode_name,pass_rate,checks,failed_count}], "
        "stable_modes:[...], uncovered_modes:[...], "
        "next_week_focus:[{failure_mode_id,failure_mode_name,reason}], manager_talking_points:[...], summary}"
    ),
    "maintenance_time_audit": (
        "输出 JSON：{task_id, asset_id, asset_type, period:{start,end}, total_checks, total_passed, overall_pass_rate, "
        "total_duration_sec, total_duration_minutes, avg_duration_per_check_sec, "
        "mode_time:[{failure_mode_id,failure_mode_name,checks,passed,pass_rate,total_duration_sec,avg_duration_sec,seconds_per_pass,time_share}], "
        "day_duration:[{date,checks,passed,pass_rate,total_duration_sec,avg_duration_sec}], "
        "slow_modes:[...], slow_and_high_risk:[...], slowest_mode:{failure_mode_id,failure_mode_name,avg_duration_sec}, "
        "fastest_mode:{failure_mode_id,failure_mode_name,avg_duration_sec}, maintenance_minutes_by_mode:{failure_mode_id:minutes}, "
        "maintenance_sessions, maintenance_minutes_total, summary}"
    ),
    "report_fact_check": (
        "输出 JSON：{task_id, asset_id, asset_type, as_of, period:{start,end}, maintenance_window_days, latest_report, report_date, "
        "report_claims:[...], report_predates_period:bool, fresh_stats:{total_checks,total_passed,overall_pass_rate}, "
        "mode_facts:[{failure_mode_id,failure_mode_name,pass_rate,high_risk,uncovered,mentioned_in_report,attention}], "
        "high_risk_mode_ids:[...], uncovered_mode_ids:[...], attention_failure_mode_ids:[...], mentioned_failure_mode_ids:[...], "
        "neglected_risks:[...], resolved_risks:[...], summary}"
    ),
    "quality_goal_gap": (
        "输出 JSON：{task_id, asset_id, asset_type, as_of, period:{start,end}, target_mode_pass_rate, target_overall_pass_rate, "
        "focus_mode_count, weighted_pass_rate, overall_gap, total_weighted_gap, projected_weighted_pass_rate_if_targets_met, "
        "mode_gaps:[{failure_mode_id,failure_mode_name,criticality,checks,passed,pass_rate,health_index,gap,weighted_gap,extra_passes_needed,priority_rank}], "
        "focus_modes:[...], summary}"
    ),
    "remediation_path": (
        "输出 JSON：{task_id, asset_id, asset_type, as_of, period:{start,end}, health_threshold, min_checks_for_risk, "
        "risk_threshold, stable_threshold, high_risk_mode_ids:[...], prerequisite_gap_ids:[...], target_failure_mode_ids:[...], "
        "remediation_sequence:[{order,failure_mode_id,failure_mode_name,reason,health_index,pass_rate,criticality,prerequisites,blocked_by}], "
        "total_targets, summary}"
    ),
}


class LLMAgent(ReferenceAgent):
    """Real LLM baseline for PlantTrace.

    The agent reads task context with tools, calls an OpenAI-compatible chat
    completions endpoint, and records each read/LLM/write step in the trace.
    It never receives the hidden reference file.
    """

    name = "llm"

    def __init__(self, config: LLMConfig | None = None, client: Any | None = None) -> None:
        self.config = config or LLMConfig.from_env()
        self.client = client or OpenAICompatibleClient(self.config)
        self.run_dir: Path | None = None
        self._llm_call_index = 0

    def run(self, task: dict[str, Any], workspace: Path, run_dir: Path, recorder: TraceRecorder) -> None:
        self.run_dir = Path(run_dir)
        task_type = task["task_type"]
        if task_type == "daily_health_update":
            self._llm_daily_health_update(task, workspace, recorder)
        elif task_type in SCHEMA_HINTS:
            self._llm_single(task, workspace, recorder, SCHEMA_HINTS[task_type])
        else:
            raise ValueError(f"unsupported task_type: {task_type}")

    # ---------- context / LLM helpers ----------
    def _context_text(self, workspace: Path, context_files: list[str], recorder: TraceRecorder) -> str:
        parts: list[str] = []
        for rel in context_files:
            path = workspace / rel
            if not path.exists():
                recorder.log("read_file", {"path": rel}, {"exists": False})
                continue
            text = path.read_text(encoding="utf-8")
            recorder.log(
                "read_file",
                {"path": rel},
                {"bytes": path.stat().st_size, "sha256": sha256_file(path)},
            )
            parts.append(f"### FILE: {rel}\n{text}\n")
        return "\n".join(parts)

    @staticmethod
    def _parse_json(content: str) -> dict[str, Any]:
        text = content.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end <= start:
                raise LLMResponseError(f"LLM output is not JSON: {text[:500]}")
            try:
                data = json.loads(text[start : end + 1])
            except json.JSONDecodeError as exc:
                raise LLMResponseError(f"LLM output is not valid JSON: {text[:500]}") from exc
        if not isinstance(data, dict):
            raise LLMResponseError("LLM output JSON must be an object")
        return data

    def _complete_json(
        self,
        task: dict[str, Any],
        recorder: TraceRecorder,
        context: str,
        schema_hint: str,
    ) -> dict[str, Any]:
        system = (
            "你是一个严谨的设备健康分析 Agent。只根据提供的文件和任务指令点检。"
            "只输出一个 JSON 对象，不要输出 Markdown 代码块或额外解释。"
            "不要编造文件中不存在的数据；如果信息不足，在 summary 中说明。"
            "输出中的 asset_id、asset_type 必须分别使用任务元数据给出的 asset_id 和 asset_type 代码，"
            "不要用中文设备组名替代 asset_type。"
        )
        user = (
            f"任务 ID：{task['task_id']}\n"
            f"任务类型：{task['task_type']}\n"
            f"asset_id：{task['asset_id']}\n"
            f"asset_type：{task['asset_type']}\n"
            f"asset_type_label：{task.get('asset_type_label', task['asset_type'])}\n"
            f"任务指令：\n{task['instruction']}\n\n"
            f"工作空间文件内容：\n{context}\n\n"
            f"输出要求：\n{schema_hint}\n\n"
            "请直接输出 JSON 对象。"
        )
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        self._llm_call_index += 1
        try:
            response = self.client.chat(messages)
        except Exception as exc:
            recorder.log(
                "llm_call",
                {"model": self.config.model, "task_id": task["task_id"], "task_type": task["task_type"]},
                {"error": str(exc)[:500]},
            )
            raise
        content = response.get("content", "") if isinstance(response, dict) else str(response)
        raw_rel = f"llm_raw/{self._llm_call_index:03d}_{task['task_id']}.txt"
        if self.run_dir is not None:
            raw_path = self.run_dir / raw_rel
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            raw_path.write_text(content, encoding="utf-8")
        recorder.log(
            "llm_call",
            {"model": self.config.model, "task_id": task["task_id"], "task_type": task["task_type"]},
            {
                "chars": len(content),
                "usage": response.get("usage") if isinstance(response, dict) else None,
                "finish_reason": response.get("finish_reason") if isinstance(response, dict) else None,
                "raw_path": raw_rel,
            },
        )
        return self._parse_json(content)

    def _llm_single(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder, schema_hint: str) -> None:
        context = self._context_text(workspace, task.get("context_files", []), recorder)
        result = self._complete_json(task, recorder, context, schema_hint)
        self._write_json(workspace, task["required_outputs"][0], result, recorder)

    # ---------- daily profile update ----------
    def _llm_daily_health_update(self, task: dict[str, Any], workspace: Path, recorder: TraceRecorder) -> None:
        paths = self._paths(task)
        profile = self._read_json(workspace, paths["asset_profile"], recorder)
        graph = self._read_json(workspace, paths["failure_mode_graph"], recorder)
        nodes = self._skill_nodes(graph)
        dates = self._date_range(task["start_date"], task["end_date"])
        health_index = {str(k): float(v) for k, v in profile["health_index"].items()}
        history = copy.deepcopy(profile.get("history", []))
        daily_results: list[dict[str, Any]] = []
        for d in dates:
            day_logs = self._read_logs(workspace, [d], recorder, paths["logs_dir"])
            user_context = (
                f"日期：{d}\n"
                f"故障模式列表：{json.dumps(nodes, ensure_ascii=False)}\n"
                f"当前健康指数：{json.dumps(health_index, ensure_ascii=False)}\n"
                f"当日点检日志：{json.dumps(day_logs, ensure_ascii=False)}\n"
            )
            schema = (
                '输出 JSON：{"date": "' + d + '", '
                '"updates":[{"failure_mode_id","checks","passed","observed_pass_rate","health_before","health_after"}], '
                '"health_index":{failure_mode_id: value}}。'
            )
            response = self._complete_json(task, recorder, user_context, schema)
            response_health_index = response.get("health_index", {}) if isinstance(response.get("health_index"), dict) else {}
            new_health_index: dict[str, float] = {}
            for node in nodes:
                sid = node["failure_mode_id"]
                value = response_health_index.get(sid, health_index.get(sid, 0.0))
                try:
                    value = float(value)
                except (TypeError, ValueError):
                    value = health_index.get(sid, 0.0)
                new_health_index[sid] = round(max(0.0, min(1.0, value)), 6)
            updates = []
            for node in nodes:
                sid = node["failure_mode_id"]
                rows = [row for row in day_logs if row.get("failure_mode_id") == sid]
                checks = len(rows)
                if checks == 0:
                    continue
                passed = sum(1 for row in rows if bool(row.get("passed")))
                before = health_index.get(sid, 0.0)
                updates.append(
                    {
                        "failure_mode_id": sid,
                        "checks": checks,
                        "passed": passed,
                        "observed_pass_rate": round(passed / checks, 6),
                        "health_before": round(before, 6),
                        "health_after": new_health_index[sid],
                    }
                )
            health_index = new_health_index
            history.append({"date": d, "updates": updates})
            state = {
                **profile,
                "last_updated": d,
                "health_index": {k: health_index[k] for k in sorted(health_index)},
                "history": copy.deepcopy(history),
            }
            self._write_json(workspace, f"outputs/daily/state_{d}.json", state, recorder)
            daily_results.append(
                {
                    "date": d,
                    "health_index": {k: health_index[k] for k in sorted(health_index)},
                    "updates": copy.deepcopy(updates),
                }
            )
        final_state = {
            **profile,
            "last_updated": dates[-1] if dates else task["end_date"],
            "health_index": {k: health_index[k] for k in sorted(health_index)},
            "history": history,
        }
        self._write_json(workspace, "state/asset_profile.json", final_state, recorder)
        summary = {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "start_date": task["start_date"],
            "end_date": task["end_date"],
            "health_update_rate": task["health_update_rate"],
            "daily_results": daily_results,
            "final_health": {k: health_index[k] for k in sorted(health_index)},
            "summary": f"LLM 完成 {len(dates)} 天画像更新。",
        }
        self._write_json(workspace, "outputs/daily_health_summary.json", summary, recorder)
