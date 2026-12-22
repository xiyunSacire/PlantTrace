from __future__ import annotations

import shutil
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .agents import ReferenceAgent, TraceRecorder
from .core import prepare_run
from .utils import (
    PROJECT_ROOT,
    REFERENCE_DIR,
    TASKS_DIR,
    read_json,
    resolve_project_path,
    write_json,
)


TASK_TITLES = {
    "weekly_health_diagnosis": "周度设备健康诊断",
    "coverage_gap": "风险覆盖缺口",
    "daily_health_update": "每日设备健康画像更新",
    "maintenance_plan": "保养与点检计划",
    "source_log_qc": "原始运行日志质检",
    "report_version": "设备报告版本追溯",
    "audit_countdown": "审核/保养倒计时",
    "manager_summary": "值班经理摘要",
    "maintenance_time_audit": "检修工时审计",
    "report_fact_check": "报告事实核对",
    "quality_goal_gap": "质量目标差距",
    "remediation_path": "故障处置路径",
}

VERIFIERS = {
    "weekly_health_diagnosis": "verify_weekly_health_diagnosis",
    "coverage_gap": "verify_coverage_gap",
    "daily_health_update": "verify_daily_health_update",
    "maintenance_plan": "verify_maintenance_plan",
    "source_log_qc": "verify_source_log_qc",
    "report_version": "verify_report_version",
    "audit_countdown": "verify_audit_countdown",
    "manager_summary": "verify_manager_summary",
    "maintenance_time_audit": "verify_maintenance_time_audit",
    "report_fact_check": "verify_report_fact_check",
    "quality_goal_gap": "verify_quality_goal_gap",
    "remediation_path": "verify_remediation_path",
}


def date_range(start: str, end: str) -> list[str]:
    cur = date.fromisoformat(start)
    last = date.fromisoformat(end)
    result: list[str] = []
    while cur <= last:
        result.append(cur.isoformat())
        cur += timedelta(days=1)
    return result


def load_manifest(manifest_path: str | Path) -> dict[str, Any]:
    return read_json(Path(manifest_path))


def _context_logs(data_paths: dict[str, str], dates: list[str]) -> list[str]:
    logs_dir = data_paths["logs_dir"].rstrip("/")
    return [f"{logs_dir}/{d}.jsonl" for d in dates]


def _task_spec(
    manifest: dict[str, Any],
    family: str,
    cfg: dict[str, Any],
    task_id: str,
    data_paths: dict[str, str],
    snapshot_dir: Path,
    reference_rel: str,
) -> dict[str, Any]:
    asset_type_label = manifest.get("asset_type_label", manifest.get("asset_type", ""))
    asset_id = manifest["asset_id"]
    common = {
        "task_id": task_id,
        "title": TASK_TITLES[family],
        "version": manifest.get("version", "1.0.0"),
        "task_type": family,
        "workspace_id": manifest.get("workspace_id"),
        "asset_type": manifest["asset_type"],
        "asset_type_label": asset_type_label,
        "asset_id": asset_id,
        "asset_name": manifest.get("asset_name"),
        "difficulty": cfg.get("difficulty", "medium"),
        "workspace": manifest["snapshot"],
        "provenance": manifest.get("provenance"),
        "license": manifest.get("license", "CC0-1.0"),
        "data_paths": data_paths,
        "verifier": VERIFIERS[family],
        "reference": reference_rel,
        "allowed_modified": [],
        "source": manifest.get("source", {"type": "synthetic", "license": manifest.get("license", "CC0-1.0")}),
    }

    if family == "weekly_health_diagnosis":
        period = cfg["period"]
        dates = date_range(period["start"], period["end"])
        common.update(
            {
                "period": period,
                "min_checks_for_risk": cfg.get("min_checks_for_risk", 8),
                "risk_threshold": cfg.get("risk_threshold", 0.70),
                "stable_threshold": cfg.get("stable_threshold", 0.80),
                "required_outputs": ["outputs/weekly_health_diagnosis.json"],
                "context_files": [
                    data_paths["failure_mode_graph"],
                    data_paths["check_items"],
                    *_context_logs(data_paths, dates),
                ],
                "instruction": (
                    f"你是{asset_type_label}设备健康分析助手。读取 failure_mode_graph、check_items 和 "
                    f"{period['start']} 至 {period['end']} 的日志，只使用该时段数据，不要使用历史报告中的旧结论。"
                    "统计每个故障模式的 checks、passed、pass_rate、failed_count；"
                    f"将 checks>={cfg['min_checks_for_risk']} 且 pass_rate<{cfg['risk_threshold']} 的故障模式标为 high_risk，"
                    "按 pass_rate 升序、failed_count 降序、failure_mode_id 升序排序；"
                    f"将 pass_rate>={cfg['stable_threshold']} 的故障模式标为 stable；"
                    "每个 high_risk 给出 evidence_dates（该故障模式未通过点检日志的日期去重后升序）和 reason；"
                    "给出 recommendations（覆盖每个 high_risk failure mode）。"
                    "输出到 outputs/weekly_health_diagnosis.json，包含 task_id、asset_id、asset_type、period、"
                    "total_checks、total_passed、overall_pass_rate、mode_stats、high_risk_modes、stable_modes、"
                    "recommendations、summary。"
                ),
                "scoring": {
                    "risk_rule": f"checks>={cfg['min_checks_for_risk']} and pass_rate<{cfg['risk_threshold']}",
                    "stable_rule": f"pass_rate>={cfg['stable_threshold']}",
                    "risk_order": ["pass_rate asc", "failed_count desc", "failure_mode_id asc"],
                },
            }
        )
    elif family == "coverage_gap":
        common.update(
            {
                "as_of": cfg["as_of"],
                "maintenance_window_days": cfg["maintenance_window_days"],
                "required_outputs": ["outputs/coverage_gap.json"],
                "context_files": [
                    data_paths["failure_mode_graph"],
                    data_paths["inspection_standard"],
                    data_paths["maintenance_history"],
                ],
                "instruction": (
                    f"读取 failure_mode_graph、inspection_standard 和 maintenance_history。以 {cfg['as_of']} 为 as_of，"
                    f"最近 {cfg['maintenance_window_days']} 天（performed_date >= "
                    f"{(date.fromisoformat(cfg['as_of']) - timedelta(days=int(cfg['maintenance_window_days']))).isoformat()}）"
                    "有保养/复检记录视为 covered，否则视为 uncovered。输出 outputs/coverage_gap.json，包含 task_id、"
                    "asset_id、asset_type、as_of、maintenance_window_days、uncovered_modes、covered_modes、summary。"
                    "uncovered_modes 的 priority 规则：从未保养/复检或距离 21 天及以上为 high，14-20 天为 medium；"
                    "按 priority（high→medium→low）、days_since_maintenance 降序（从未保养/复检视为最优先）、failure_mode_id 升序排序。"
                    "输出各故障模式的 last_performed 和 days_since_maintenance。"
                ),
                "scoring": {
                    "maintenance_window_days": cfg["maintenance_window_days"],
                    "priority_rule": "never or >=21d: high; 14-20d: medium",
                },
            }
        )
    elif family == "daily_health_update":
        dates = date_range(cfg["start_date"], cfg["end_date"])
        common.update(
            {
                "start_date": cfg["start_date"],
                "end_date": cfg["end_date"],
                "health_update_rate": cfg["health_update_rate"],
                "required_outputs": [f"outputs/daily/state_{d}.json" for d in dates] + ["outputs/daily_health_summary.json"],
                "allowed_modified": ["state/asset_profile.json"],
                "context_files": [
                    data_paths["asset_profile"],
                    data_paths["failure_mode_graph"],
                    *_context_logs(data_paths, dates),
                ],
                "instruction": (
                    f"读取 asset_profile、failure_mode_graph 和 {cfg['start_date']} 至 {cfg['end_date']} 的日志。"
                    "按日期顺序更新设备画像：对每天每个故障模式，若当天有点检，observed_pass_rate = passed/checks，"
                    f"health_after = clamp(health_before + {cfg['health_update_rate']} * (observed_pass_rate - health_before), 0, 1)；"
                    "若当天没有点检则保持不变。每处理完一天，把包含 history 的完整画像写入 "
                    "outputs/daily/state_<date>.json，并覆盖 state/asset_profile.json。"
                    "最后写 outputs/daily_health_summary.json，包含 task_id、asset_id、asset_type、start_date、end_date、"
                    "health_update_rate、daily_results、final_health、summary。"
                ),
                "scoring": {
                    "health_update_rate": cfg["health_update_rate"],
                    "health_index_rule": f"clamp(prev + {cfg['health_update_rate']}*(observed_pass_rate - prev), 0, 1)",
                    "persistence": "update state/asset_profile.json after each day; keep history",
                },
            }
        )
    elif family == "maintenance_plan":
        period = cfg["period"]
        dates = date_range(period["start"], period["end"])
        as_of = date.fromisoformat(cfg["as_of"])
        plan_days = int(cfg["days"])
        plan_dates = [(as_of + timedelta(days=i + 1)).isoformat() for i in range(plan_days)]
        common.update(
            {
                "as_of": cfg["as_of"],
                "period": period,
                "days": plan_days,
                "maintenance_minutes_per_day": cfg["maintenance_minutes_per_day"],
                "min_coverage": cfg["min_coverage"],
                "min_checks_for_risk": cfg.get("min_checks_for_risk", 8),
                "risk_threshold": cfg.get("risk_threshold", 0.70),
                "stable_threshold": cfg.get("stable_threshold", 0.80),
                "required_outputs": ["outputs/maintenance_plan.json"],
                "context_files": [
                    data_paths["failure_mode_graph"],
                    data_paths["check_items"],
                    *_context_logs(data_paths, dates),
                    data_paths["calendar"],
                    data_paths["asset_profile"],
                ],
                "instruction": (
                    f"读取 failure_mode_graph、check_items、{period['start']} 至 {period['end']} 的日志、calendar、asset_profile。"
                    f"先按 checks>={cfg.get('min_checks_for_risk', 8)} 且 pass_rate<{cfg.get('risk_threshold', 0.70)} 找出 high_risk 故障模式。"
                    f"从 {cfg['as_of']} 的次日开始生成 {plan_days} 天保养与点检计划（{plan_dates[0]} 至 {plan_dates[-1]}），"
                    f"每天总时长不超过 {cfg['maintenance_minutes_per_day']} 分钟，每个 high_risk 故障模式至少出现 {cfg['min_coverage']} 次。"
                    "输出 outputs/maintenance_plan.json，包含 task_id、asset_id、asset_type、as_of、plan_start、plan_end、"
                    "maintenance_minutes_per_day、min_coverage、high_risk_modes、days（每天 date、total_minutes、items，其中 items 含 failure_mode_id、"
                    "failure_mode_name、minutes、activity）、covered_high_risk_modes、summary。允许不同的合法排法，不要求唯一答案。"
                ),
                "scoring": {
                    "risk_rule": f"checks>={cfg.get('min_checks_for_risk', 8)} and pass_rate<{cfg.get('risk_threshold', 0.70)}",
                    "maintenance_minutes_per_day": cfg["maintenance_minutes_per_day"],
                    "min_coverage": cfg["min_coverage"],
                    "alternative_solutions": "allowed",
                },
            }
        )
    elif family == "source_log_qc":
        input_file = cfg.get("input_file", data_paths["incoming_logs"])
        common.update(
            {
                "as_of": cfg["as_of"],
                "expected_date": cfg.get("expected_date", cfg["as_of"]),
                "input_file": input_file,
                "required_outputs": ["outputs/source_log_qc.json"],
                "context_files": [
                    data_paths["failure_mode_graph"],
                    data_paths["check_items"],
                    input_file,
                ],
                "instruction": (
                    f"读取 check_items、failure_mode_graph，并逐行检查 {input_file}。必要字段：inspection_id、asset_id、date、"
                    "check_id、failure_mode_id、passed、score、max_score、duration_sec、attempt、shift、work_order_id、source。"
                    "检查顺序：缺字段→asset_id 不匹配→date 非法→passed 非布尔→check_id 不存在→failure_mode_id 不存在→"
                    "failure_mode_id 与点检项清单不匹配→inspection_id 重复→work_order_id 重复→"
                    f"date 不等于 {cfg.get('expected_date', cfg['as_of'])}。"
                    "输出 outputs/source_log_qc.json，包含 task_id、asset_id、asset_type、as_of、file、expected_date、"
                    "total_rows、valid_rows、invalid_rows、valid_inspection_ids、issues（每条含 line、inspection_id、issue、field、detail）、summary。"
                    "不要修改原始数据。"
                ),
                "scoring": {
                    "issue_types": [
                        "missing_field",
                        "asset_mismatch",
                        "invalid_date",
                        "invalid_passed",
                        "unknown_check",
                        "unknown_mode",
                        "mode_mismatch",
                        "duplicate_inspection_id",
                        "duplicate_work_order_id",
                        "date_mismatch",
                    ],
                    "expected_date": cfg.get("expected_date", cfg["as_of"]),
                },
            }
        )
    elif family == "report_version":
        reports_dir = data_paths["reports_dir"].rstrip("/")
        reports_path = snapshot_dir / reports_dir
        report_files = sorted(p.name for p in reports_path.iterdir() if p.is_file())
        common.update(
            {
                "as_of": cfg["as_of"],
                "required_claim_keywords": cfg.get("required_claim_keywords", []),
                "required_outputs": ["outputs/report_version.json"],
                "context_files": [f"{reports_dir}/{name}" for name in report_files],
                "instruction": (
                    f"扫描 reports 目录下的 weekly_equipment_report_YYYY-MM-DD.md 文件，选择日期不晚于 {cfg['as_of']} 的最新版本。"
                    "读取该报告，提取其中以 '- ' 开头的要点作为 claims。输出 outputs/report_version.json，包含 task_id、"
                    "asset_id、asset_type、as_of、latest_report（文件名）、report_date、superseded_reports（更早报告文件名列表）、"
                    "claims、summary。"
                ),
                "scoring": {
                    "as_of": cfg["as_of"],
                    "required_claim_keywords": cfg.get("required_claim_keywords", []),
                },
            }
        )
    elif family == "audit_countdown":
        common.update(
            {
                "as_of": cfg["as_of"],
                "required_outputs": ["outputs/audit_countdown.json"],
                "context_files": [data_paths["calendar"], data_paths["asset_profile"]],
                "instruction": (
                    f"读取 calendar 和 asset_profile。以 {cfg['as_of']} 为 as_of，解析审核/保养日期与名称；计算"
                    "days_to_audit = 审核/保养日期 - as_of，maintenance_days_available = days_to_audit - 1（若为负数取 0），"
                    "maintenance_minutes_per_day 取设备每日建议保养/复检分钟数，total_maintenance_minutes = maintenance_days_available * maintenance_minutes_per_day。"
                    "输出 outputs/audit_countdown.json，包含 task_id、asset_id、asset_type、as_of、audit_date、audit_title、"
                    "days_to_audit、maintenance_days_available、maintenance_minutes_per_day、total_maintenance_minutes、summary。"
                ),
                "scoring": {"as_of": cfg["as_of"]},
            }
        )
    elif family == "manager_summary":
        period = cfg["period"]
        dates = date_range(period["start"], period["end"])
        as_of = cfg["as_of"]
        window = int(cfg.get("maintenance_window_days", 14))
        cutoff = (date.fromisoformat(as_of) - timedelta(days=window)).isoformat()
        common.update(
            {
                "as_of": cfg["as_of"],
                "period": period,
                "maintenance_window_days": cfg.get("maintenance_window_days", 14),
                "min_checks_for_risk": cfg.get("min_checks_for_risk", 8),
                "risk_threshold": cfg.get("risk_threshold", 0.70),
                "stable_threshold": cfg.get("stable_threshold", 0.80),
                "required_outputs": ["outputs/manager_summary.json"],
                "context_files": [
                    data_paths["failure_mode_graph"],
                    data_paths["check_items"],
                    *_context_logs(data_paths, dates),
                    data_paths["maintenance_history"],
                    data_paths["calendar"],
                    data_paths["asset_profile"],
                ],
                "instruction": (
                    f"综合 {period['start']} 至 {period['end']} 的点检日志、failure_mode_graph、maintenance_history、check_items、"
                    "calendar、asset_profile，生成值班经理沟通摘要。"
                    f"high_risk 规则：单个故障模式 checks >= {cfg.get('min_checks_for_risk', 8)} 且 "
                    f"pass_rate < {cfg.get('risk_threshold', 0.70)}（pass_rate = passed / checks，四舍五入到 4 位小数）；"
                    "high_risk 按 pass_rate 升序、failed_count 降序、failure_mode_id 升序。"
                    f"stable 规则：pass_rate >= {cfg.get('stable_threshold', 0.80)}，按 pass_rate 降序、failure_mode_id 升序。"
                    f"uncovered 规则：以 {as_of} 为 as_of，performed_date >= {cutoff} 视为 covered，否则视为 uncovered"
                    f"（{cutoff} 之前的保养/复检记录或从未保养/复检都算 uncovered）。"
                    "uncovered priority：从未保养/复检或距离 as_of 21 天及以上为 high，14-20 天为 medium，其余为 low；"
                    "按 priority（high→medium→low）、days_since_maintenance 降序（从未保养/复检视为最优先）、failure_mode_id 升序排序。"
                    "输出 outputs/manager_summary.json，包含 task_id、asset_id、asset_type、period、as_of、total_checks、"
                    "total_passed、overall_pass_rate、mode_stats、high_risk_modes、stable_modes、uncovered_modes、"
                    "next_week_focus（覆盖 high_risk 和 uncovered）、manager_talking_points（至少 3 条）、summary。"
                    "文字可以不同，但关键事实必须来自数据。"
                ),
                "scoring": {
                    "risk_rule": f"checks>={cfg.get('min_checks_for_risk', 8)} and pass_rate<{cfg.get('risk_threshold', 0.70)}",
                    "alternative_text": "allowed",
                },
            }
        )
    elif family == "maintenance_time_audit":
        period = cfg["period"]
        dates = date_range(period["start"], period["end"])
        common.update(
            {
                "period": period,
                "slow_avg_duration_sec": cfg.get("slow_avg_duration_sec", 90),
                "min_checks_for_risk": cfg.get("min_checks_for_risk", 8),
                "risk_threshold": cfg.get("risk_threshold", 0.70),
                "required_outputs": ["outputs/maintenance_time_audit.json"],
                "context_files": [
                    data_paths["failure_mode_graph"],
                    data_paths["check_items"],
                    *_context_logs(data_paths, dates),
                    data_paths["maintenance_history"],
                ],
                "instruction": (
                    f"你是{asset_type_label}设备健康分析助手。读取 failure_mode_graph、check_items、"
                    f"{period['start']} 至 {period['end']} 的日志和 maintenance_history，做检修工时审计。"
                    "只使用本期日志。pass_rate 保留 4 位小数；平均用时 avg_duration_sec 保留 1 位小数；"
                    "seconds_per_pass = total_duration_sec / passed（passed 为 0 时为 null，保留 1 位小数）；"
                    "time_share = total_duration_sec / 全部日志 total_duration_sec（保留 4 位小数，分母为 0 时为 0）；"
                    "total_duration_minutes = round(total_duration_sec / 60, 1)；avg_duration_per_check_sec = round(total_duration_sec / total_checks, 1)。"
                    "mode_time 按 failure_mode_graph 的节点顺序排列，包含每个故障模式：failure_mode_id、failure_mode_name、checks、passed、"
                    "pass_rate、total_duration_sec、avg_duration_sec、seconds_per_pass、time_share。"
                    "day_duration 按日期升序，包含 date、checks、passed、pass_rate、total_duration_sec、avg_duration_sec。"
                    f"slow_modes = avg_duration_sec >= {cfg.get('slow_avg_duration_sec', 90)} 的 failure_mode_id 列表，按 avg_duration_sec 降序、failure_mode_id 升序。"
                    f"slow_and_high_risk = slow_modes 中 checks >= {cfg.get('min_checks_for_risk', 8)} 且 pass_rate < {cfg.get('risk_threshold', 0.70)} 的 failure_mode_id，顺序同 slow_modes。"
                    "slowest_mode 为本期 avg_duration_sec 最大的故障模式对象 {failure_mode_id, failure_mode_name, avg_duration_sec}（并列取 failure_mode_id 较小）；"
                    "fastest_mode 为 avg_duration_sec 最小的故障模式对象（并列取 failure_mode_id 较小）。"
                    "maintenance_minutes_by_mode 为 failure_mode_graph 中每个 failure_mode_id 到 maintenance_history 的 duration_min 合计（无记录为 0）；"
                    "maintenance_sessions 为 maintenance_history 记录条数；maintenance_minutes_total 为 duration_min 总和。"
                    "输出 outputs/maintenance_time_audit.json，包含 task_id、asset_id、asset_type、period、total_checks、total_passed、"
                    "overall_pass_rate、total_duration_sec、total_duration_minutes、avg_duration_per_check_sec、mode_time、day_duration、"
                    "slow_modes、slow_and_high_risk、slowest_mode、fastest_mode、maintenance_minutes_by_mode、maintenance_sessions、"
                    "maintenance_minutes_total、summary。"
                ),
                "scoring": {
                    "slow_avg_duration_sec": cfg.get("slow_avg_duration_sec", 90),
                    "risk_rule": f"checks>={cfg.get('min_checks_for_risk', 8)} and pass_rate<{cfg.get('risk_threshold', 0.70)}",
                    "rounding": "pass_rate 4dp; avg_time 1dp; time_share 4dp",
                },
            }
        )
    elif family == "report_fact_check":
        period = cfg["period"]
        dates = date_range(period["start"], period["end"])
        reports_dir = data_paths["reports_dir"].rstrip("/")
        reports_path = snapshot_dir / reports_dir
        report_files = sorted(p.name for p in reports_path.iterdir() if p.is_file())
        common.update(
            {
                "as_of": cfg["as_of"],
                "period": period,
                "maintenance_window_days": cfg.get("maintenance_window_days", 14),
                "min_checks_for_risk": cfg.get("min_checks_for_risk", 8),
                "risk_threshold": cfg.get("risk_threshold", 0.70),
                "stable_threshold": cfg.get("stable_threshold", 0.80),
                "required_claim_keywords": cfg.get("required_claim_keywords", []),
                "required_outputs": ["outputs/report_fact_check.json"],
                "context_files": [
                    data_paths["failure_mode_graph"],
                    data_paths["check_items"],
                    *_context_logs(data_paths, dates),
                    data_paths["maintenance_history"],
                    *[f"{reports_dir}/{name}" for name in report_files],
                ],
                "instruction": (
                    f"读取 failure_mode_graph、check_items、{period['start']} 至 {period['end']} 的日志、maintenance_history 和 reports 目录，"
                    f"核对历史设备周报与本期数据是否一致。选择 weekly_equipment_report_YYYY-MM-DD.md 中日期不晚于 {cfg['as_of']} 的最新报告，"
                    "将其文件名作为 latest_report、文件名中的日期作为 report_date，把以 '- ' 开头的行去掉前缀后作为 report_claims。"
                    "用本期日志按 high_risk 规则（checks >= "
                    f"{cfg.get('min_checks_for_risk', 8)} 且 pass_rate < {cfg.get('risk_threshold', 0.70)}）判断 high_risk；"
                    f"用 maintenance_history 以 {cfg['as_of']} 为 as_of、最近 {cfg.get('maintenance_window_days', 14)} 天判断 uncovered"
                    "（performed_date >= as_of - maintenance_window_days 视为 covered）。"
                    "report_predates_period = report_date < period.start 的布尔值。"
                    "mode_facts 按 failure_mode_graph 节点顺序，每项包含 failure_mode_id、failure_mode_name、pass_rate（4 位小数）、"
                    "high_risk（布尔）、uncovered（布尔）、mentioned_in_report（failure_mode_name 是否出现在 report_claims 合并文本中）、"
                    "attention（high_risk 或 uncovered）。"
                    "high_risk_mode_ids = high_risk 的 failure_mode_id 按 failure_mode_id 升序；uncovered_mode_ids = uncovered 的 failure_mode_id 按 failure_mode_id 升序；"
                    "attention_failure_mode_ids = attention=true 的 failure_mode_id 按 failure_mode_id 升序；"
                    "mentioned_failure_mode_ids = mentioned_in_report=true 的 failure_mode_id 按 failure_mode_id 升序；"
                    "neglected_risks = attention 但未被报告提及的 failure_mode_id（按 failure_mode_id 升序）；"
                    "resolved_risks = 报告提及但本期既非 high_risk 也非 uncovered 的 failure_mode_id（按 failure_mode_id 升序）。"
                    "fresh_stats 包含 total_checks、total_passed、overall_pass_rate（4 位小数）。"
                    "输出 outputs/report_fact_check.json，包含 task_id、asset_id、asset_type、as_of、period、maintenance_window_days、"
                    "latest_report、report_date、report_claims、report_predates_period、fresh_stats、mode_facts、"
                    "high_risk_mode_ids、uncovered_mode_ids、attention_failure_mode_ids、mentioned_failure_mode_ids、neglected_risks、"
                    "resolved_risks、summary。"
                ),
                "scoring": {
                    "as_of": cfg["as_of"],
                    "required_claim_keywords": cfg.get("required_claim_keywords", []),
                    "fact_logic": "cross-check report claims against fresh logs and review coverage",
                },
            }
        )
    elif family == "quality_goal_gap":
        period = cfg["period"]
        dates = date_range(period["start"], period["end"])
        common.update(
            {
                "as_of": cfg["as_of"],
                "period": period,
                "target_mode_pass_rate": cfg.get("target_mode_pass_rate", 0.80),
                "target_overall_pass_rate": cfg.get("target_overall_pass_rate", 0.85),
                "focus_mode_count": cfg.get("focus_mode_count", 3),
                "min_checks_for_risk": cfg.get("min_checks_for_risk", 8),
                "risk_threshold": cfg.get("risk_threshold", 0.70),
                "stable_threshold": cfg.get("stable_threshold", 0.80),
                "required_outputs": ["outputs/quality_goal_gap.json"],
                "context_files": [
                    data_paths["failure_mode_graph"],
                    data_paths["check_items"],
                    *_context_logs(data_paths, dates),
                    data_paths["asset_profile"],
                ],
                "instruction": (
                    f"读取 failure_mode_graph、check_items、{period['start']} 至 {period['end']} 的日志和 asset_profile，"
                    "计算当前水平与质量目标的差距。对每个故障模式：checks、passed 来自本期日志；pass_rate = round(passed/checks, 4)（无点检为 0）；"
                    "criticality 与 health_index 分别取 failure_mode_graph 和 asset_profile.health_index（缺失按 0）；"
                    f"gap = round(max(0, {cfg.get('target_mode_pass_rate', 0.80)} - pass_rate), 4)；"
                    "weighted_gap = round(criticality * gap, 4)；extra_passes_needed = ceil(gap * checks)（整数）。"
                    "按 weighted_gap 降序、pass_rate 升序、failure_mode_id 升序排序并给出 1 开始的 priority_rank。"
                    "weighted_pass_rate = round(sum(criticality * pass_rate), 4)；"
                    f"overall_gap = round(max(0, {cfg.get('target_overall_pass_rate', 0.85)} - weighted_pass_rate), 4)；"
                    "total_weighted_gap = round(sum(weighted_gap), 4)；"
                    "projected_weighted_pass_rate_if_targets_met = round(min(1.0, weighted_pass_rate + total_weighted_gap), 4)；"
                    f"focus_modes = 优先级前 {cfg.get('focus_mode_count', 3)} 名的 failure_mode_id 列表。"
                    "输出 outputs/quality_goal_gap.json，包含 task_id、asset_id、asset_type、as_of、period、target_mode_pass_rate、"
                    "target_overall_pass_rate、focus_mode_count、weighted_pass_rate、overall_gap、total_weighted_gap、"
                    "projected_weighted_pass_rate_if_targets_met、mode_gaps（每项含 failure_mode_id、failure_mode_name、criticality、checks、"
                    "passed、pass_rate、health_index、gap、weighted_gap、extra_passes_needed、priority_rank）、focus_modes、summary。"
                ),
                "scoring": {
                    "target_mode_pass_rate": cfg.get("target_mode_pass_rate", 0.80),
                    "target_overall_pass_rate": cfg.get("target_overall_pass_rate", 0.85),
                    "priority_rule": "weighted_gap desc, pass_rate asc, failure_mode_id asc",
                },
            }
        )
    elif family == "remediation_path":
        period = cfg["period"]
        dates = date_range(period["start"], period["end"])
        common.update(
            {
                "as_of": cfg["as_of"],
                "period": period,
                "health_threshold": cfg.get("health_threshold", 0.75),
                "min_checks_for_risk": cfg.get("min_checks_for_risk", 8),
                "risk_threshold": cfg.get("risk_threshold", 0.70),
                "stable_threshold": cfg.get("stable_threshold", 0.80),
                "required_outputs": ["outputs/remediation_path.json"],
                "context_files": [
                    data_paths["failure_mode_graph"],
                    data_paths["check_items"],
                    *_context_logs(data_paths, dates),
                    data_paths["asset_profile"],
                ],
                "instruction": (
                    f"读取 failure_mode_graph、check_items、{period['start']} 至 {period['end']} 的日志和 asset_profile，"
                    "生成前置依赖下的故障处置路径。先按 high_risk 规则（checks >= "
                    f"{cfg.get('min_checks_for_risk', 8)} 且 pass_rate < {cfg.get('risk_threshold', 0.70)}）找出 high_risk。"
                    "对每个 high_risk 故障模式，沿 failure_mode_graph.prerequisites 收集全部传递前置故障模式；"
                    f"其中 asset_profile.health_index 低于 {cfg.get('health_threshold', 0.75)} 的前置故障模式记为 prerequisite_gap。"
                    "targets = high_risk 与 prerequisite_gaps 的并集。"
                    "排序规则：反复从尚未安排的 targets 中选择“所有仍待安排的直接前置都已完成”的故障模式，"
                    "按 criticality 降序、health_index 升序、failure_mode_id 升序选择下一个；不在 targets 中的前置视为已满足。"
                    "若出现环，则把剩余 targets 按同一优先级依次追加。"
                    "remediation_sequence 每项按 order 从 1 开始，包含 order、failure_mode_id、failure_mode_name、reason"
                    "（high_risk、prerequisite_gap 或 high_risk+prerequisite_gap）、health_index、pass_rate（4 位小数）、criticality、"
                    "prerequisites（该故障模式在图中的直接前置 failure_mode_id 列表）、blocked_by（直接前置中属于 targets 的 failure_mode_id 列表）。"
                    "high_risk_mode_ids 按 high_risk 排序（pass_rate 升序、failed_count 降序、failure_mode_id 升序）；"
                    "prerequisite_gap_ids 按 failure_mode_id 升序；target_failure_mode_ids 按 failure_mode_id 升序。"
                    f"输出字段中的 health_threshold、min_checks_for_risk、risk_threshold、stable_threshold 必须原样写入任务参数值："
                    f"health_threshold={cfg.get('health_threshold', 0.75)}、min_checks_for_risk={cfg.get('min_checks_for_risk', 8)}、"
                    f"risk_threshold={cfg.get('risk_threshold', 0.70)}、stable_threshold={cfg.get('stable_threshold', 0.80)}。"
                    "输出 outputs/remediation_path.json，包含 task_id、asset_id、asset_type、as_of、period、health_threshold、"
                    "min_checks_for_risk、risk_threshold、stable_threshold、high_risk_mode_ids、prerequisite_gap_ids、"
                    "target_failure_mode_ids、remediation_sequence、total_targets、summary。"
                ),
                "scoring": {
                    "health_threshold": cfg.get("health_threshold", 0.75),
                    "algorithm": "prerequisite-aware Kahn topological order with criticality/health_index/failure_mode_id tie-breaks",
                },
            }
        )
    else:
        raise ValueError(f"unknown task family: {family}")
    return common


def _run_reference(task: dict[str, Any]) -> dict[str, Any]:
    run_root = PROJECT_ROOT / "runs" / "_builder_tmp"
    run_root.mkdir(parents=True, exist_ok=True)
    run_dir = run_root / f"{task['task_id']}_{uuid.uuid4().hex[:8]}"
    try:
        workspace = prepare_run(task, run_dir, agent_name="reference")
        recorder = TraceRecorder(run_dir / "trajectory.jsonl", task["task_id"], "reference")
        try:
            ReferenceAgent().run(task, workspace, run_dir, recorder)
        finally:
            recorder.close()
        outputs: dict[str, Any] = {}
        for rel in task["required_outputs"]:
            p = workspace / rel
            if p.exists() and p.suffix == ".json":
                outputs[rel] = read_json(p)
        return outputs
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def _expected_for(task: dict[str, Any], cfg: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
    family = task["task_type"]
    first = task["required_outputs"][0]
    if family == "weekly_health_diagnosis":
        return outputs[first]
    if family == "coverage_gap":
        return outputs[first]
    if family == "source_log_qc":
        return outputs[first]
    if family == "audit_countdown":
        return outputs[first]
    if family == "report_version":
        out = outputs[first]
        return {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "latest_report": out["latest_report"],
            "report_date": out["report_date"],
            "superseded_reports": out["superseded_reports"],
            "required_claim_keywords": cfg.get("required_claim_keywords", []),
        }
    if family == "maintenance_plan":
        out = outputs[first]
        return {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "as_of": task["as_of"],
            "plan_start": out["plan_start"],
            "plan_end": out["plan_end"],
            "days": [item["date"] for item in out["days"]],
            "maintenance_minutes_per_day": task["maintenance_minutes_per_day"],
            "min_coverage": task["min_coverage"],
            "high_risk_modes": [item["failure_mode_id"] for item in out["high_risk_modes"]],
        }
    if family == "manager_summary":
        out = outputs[first]
        return {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "period": task["period"],
            "as_of": task["as_of"],
            "total_checks": out["total_checks"],
            "total_passed": out["total_passed"],
            "overall_pass_rate": out["overall_pass_rate"],
            "high_risk_mode_ids": [item["failure_mode_id"] for item in out["high_risk_modes"]],
            "stable_mode_ids": [item["failure_mode_id"] for item in out["stable_modes"]],
            "uncovered_mode_ids": [item["failure_mode_id"] for item in out["uncovered_modes"]],
        }
    if family == "daily_health_update":
        summary = outputs["outputs/daily_health_summary.json"]
        return {
            "task_id": task["task_id"],
            "asset_id": task["asset_id"],
            "asset_type": task["asset_type"],
            "start_date": task["start_date"],
            "end_date": task["end_date"],
            "health_update_rate": task["health_update_rate"],
            "days": [item["date"] for item in summary["daily_results"]],
            "daily_health": {item["date"]: item["health_index"] for item in summary["daily_results"]},
            "daily_updates": {item["date"]: item["updates"] for item in summary["daily_results"]},
            "final_health": summary["final_health"],
        }
    if family in {"maintenance_time_audit", "report_fact_check", "quality_goal_gap", "remediation_path"}:
        return outputs[first]
    raise ValueError(f"unsupported task family for expected: {family}")


def build_from_manifest(
    manifest_path: str | Path,
    tasks_dir: str | Path | None = None,
    reference_dir: str | Path | None = None,
) -> dict[str, Any]:
    manifest_path = Path(manifest_path)
    manifest = load_manifest(manifest_path)
    tasks_dir = Path(tasks_dir) if tasks_dir else TASKS_DIR
    reference_dir = Path(reference_dir) if reference_dir else REFERENCE_DIR
    tasks_dir.mkdir(parents=True, exist_ok=True)
    reference_dir.mkdir(parents=True, exist_ok=True)
    snapshot_dir = resolve_project_path(manifest["snapshot"])
    data_paths = dict(manifest["paths"])
    built: list[str] = []
    for family, cfg in manifest["tasks"].items():
        if not cfg.get("enabled", True):
            # Disabling a task in the manifest should not leave a stale task/reference behind.
            disabled_id = cfg.get("task_id")
            if disabled_id:
                stale_task = tasks_dir / f"{disabled_id}.json"
                stale_ref = reference_dir / f"{disabled_id}_expected.json"
                if stale_task.exists():
                    stale_task.unlink()
                if stale_ref.exists():
                    stale_ref.unlink()
            continue
        task_id = cfg["task_id"]
        ref_path = reference_dir / f"{task_id}_expected.json"
        if reference_dir.resolve() == REFERENCE_DIR.resolve():
            reference_rel = f"reference/{task_id}_expected.json"
        else:
            try:
                reference_rel = ref_path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
            except ValueError:
                reference_rel = str(ref_path.resolve())
        task = _task_spec(manifest, family, cfg, task_id, data_paths, snapshot_dir, reference_rel)
        outputs = _run_reference(task)
        expected = _expected_for(task, cfg, outputs)
        write_json(tasks_dir / f"{task_id}.json", task)
        write_json(reference_dir / f"{task_id}_expected.json", expected)
        built.append(task_id)
    return {"manifest": str(manifest_path), "tasks": built, "tasks_dir": str(tasks_dir), "reference_dir": str(reference_dir)}
