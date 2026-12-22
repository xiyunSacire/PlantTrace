from __future__ import annotations

import csv
import json
import unittest
import uuid
from pathlib import Path

from planttrace.calibration import run_calibration
from planttrace.core import run_task
from planttrace.export import export_bench, export_dataset
from planttrace.manifest_admin import validate_manifest
from planttrace.report import generate_report
from planttrace.utils import PROJECT_ROOT, read_json, read_jsonl, write_json
from planttrace.viewmodel import build_overview, get_workspace, workspace_tasks

ROOT = PROJECT_ROOT
MANIFEST = ROOT / "workspaces" / "cnc_demo" / "workspace_manifest.json"
SNAPSHOT = ROOT / "workspaces" / "cnc_demo" / "snapshot"
TASK_TYPES = [
    "weekly_health_diagnosis",
    "coverage_gap",
    "daily_health_update",
    "maintenance_plan",
    "source_log_qc",
    "report_version",
    "audit_countdown",
    "manager_summary",
    "maintenance_time_audit",
    "report_fact_check",
    "quality_goal_gap",
    "remediation_path",
]
FORBIDDEN_KEYS = {
    "student_id",
    "student_name",
    "subject",
    "subject_label",
    "skill_id",
    "skill_name",
    "question_id",
    "correct",
    "mastery",
    "mastery_trend",
    "exam_weight",
    "weak_skills",
    "strong_skills",
    "uncovered_skills",
    "weak_threshold",
    "strong_threshold",
    "weak_min_attempts",
    "exam_date",
    "exam_title",
    "days_remaining",
    "study_days_available",
    "total_study_minutes",
    "parent_summary",
    "parent_talking_points",
    "review_plan",
    "learning_path",
    "knowledge_graph",
    "question_bank",
    "student_profile",
    "review_history",
    "weekly_diagnosis",
    "daily_profile_update",
    "anomaly_report",
    "exam_countdown",
    "time_audit",
    "goal_gap",
}


def iter_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from iter_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_keys(child)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class PlantTracePilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scratch = ROOT / "tests" / "_tmp" / f"planttrace_pilot_{uuid.uuid4().hex[:8]}"
        cls.scratch.mkdir(parents=True, exist_ok=True)
        cls.manifest = read_json(MANIFEST)
        cls.tasks = workspace_tasks("cnc_demo")
        cls.reference_session = cls.scratch / "reference"
        cls.reference_results: dict[str, dict] = {}
        cls.reference_runs: dict[str, Path] = {}
        for task in cls.tasks:
            run_dir = cls.reference_session / task["task_id"]
            cls.reference_results[task["task_id"]] = run_task(task, run_dir, agent_name="reference")
            cls.reference_runs[task["task_id"]] = run_dir

    def test_manifest_and_snapshot_contract(self) -> None:
        self.assertEqual(validate_manifest(self.manifest, MANIFEST), [])

        self.assertEqual(self.manifest["workspace_id"], "cnc_demo")
        self.assertEqual(self.manifest["asset_type"], "cnc")
        self.assertEqual(self.manifest["asset_type_label"], "CNC 加工中心")
        self.assertEqual(self.manifest["asset_id"], "CNC-01")
        self.assertEqual(self.manifest["asset_name"], "CNC 加工中心 01")
        self.assertEqual(set(self.manifest["tasks"]), set(TASK_TYPES))
        self.assertEqual(
            set(self.manifest["paths"]),
            {
                "failure_mode_graph",
                "check_items",
                "logs_dir",
                "maintenance_history",
                "asset_profile",
                "inspection_standard",
                "reports_dir",
                "calendar",
                "incoming_logs",
            },
        )

        expected_ids = {
            "weekly_health_diagnosis": "cnc_001_weekly_health_diagnosis",
            "coverage_gap": "cnc_002_coverage_gap",
            "daily_health_update": "cnc_003_daily_health_update",
            "maintenance_plan": "cnc_004_maintenance_plan",
            "source_log_qc": "cnc_005_source_log_qc",
            "report_version": "cnc_006_report_version",
            "audit_countdown": "cnc_007_audit_countdown",
            "manager_summary": "cnc_008_manager_summary",
            "maintenance_time_audit": "cnc_009_maintenance_time_audit",
            "report_fact_check": "cnc_010_report_fact_check",
            "quality_goal_gap": "cnc_011_quality_goal_gap",
            "remediation_path": "cnc_012_remediation_path",
        }
        self.assertEqual({cfg["task_id"] for cfg in self.manifest["tasks"].values()}, set(expected_ids.values()))
        for family, task_id in expected_ids.items():
            self.assertEqual(self.manifest["tasks"][family]["task_id"], task_id)

        graph = read_json(SNAPSHOT / self.manifest["paths"]["failure_mode_graph"])
        self.assertEqual(len(graph["nodes"]), 8)
        self.assertAlmostEqual(sum(node["criticality"] for node in graph["nodes"]), 1.0, places=9)
        self.assertEqual(len(read_csv_rows(SNAPSHOT / self.manifest["paths"]["check_items"])), 48)

        logs = []
        for path in sorted((SNAPSHOT / self.manifest["paths"]["logs_dir"]).glob("*.jsonl")):
            logs.extend(read_jsonl(path))
        self.assertEqual(len(logs), 96)
        self.assertEqual(len({row["date"] for row in logs}), 7)
        for row in logs:
            self.assertTrue(
                {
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
                }.issubset(row)
            )
            self.assertEqual(row["passed"], float(row["score"]) >= 0.6 * float(row["max_score"]))

        maintenance = read_csv_rows(SNAPSHOT / self.manifest["paths"]["maintenance_history"])
        self.assertEqual(len(maintenance), 15)
        profile = read_json(SNAPSHOT / self.manifest["paths"]["asset_profile"])
        self.assertEqual(profile["asset_id"], "CNC-01")
        self.assertEqual(profile["asset_name"], "CNC 加工中心 01")
        self.assertEqual(set(profile["health_index"]), {node["failure_mode_id"] for node in graph["nodes"]})
        incoming = read_jsonl(SNAPSHOT / self.manifest["paths"]["incoming_logs"])
        self.assertEqual(len(incoming), 12)
        reports = sorted((SNAPSHOT / self.manifest["paths"]["reports_dir"]).glob("weekly_equipment_report_*.md"))
        self.assertEqual(len(reports), 2)

    def test_reference_agent_passes_all_12_tasks(self) -> None:
        self.assertEqual(len(self.tasks), 12)
        self.assertEqual({task["task_type"] for task in self.tasks}, set(TASK_TYPES))
        for task in self.tasks:
            result = self.reference_results[task["task_id"]]
            self.assertTrue(result["passed"], f"{task['task_id']}: {result.get('checks')}")
            self.assertTrue(self.reference_runs[task["task_id"]].is_dir())

    def test_task_and_reference_values_have_no_legacy_fields(self) -> None:
        self.assertEqual({task["task_type"] for task in self.tasks}, set(TASK_TYPES))
        for task in self.tasks:
            keys = set(iter_keys(task))
            self.assertFalse(keys & FORBIDDEN_KEYS, f"{task['task_id']} task keys")
            self.assertNotIn(task["task_type"], FORBIDDEN_KEYS)
            for rel in task["required_outputs"]:
                self.assertNotIn("student", rel)
                self.assertNotIn("review_plan", rel)
                self.assertNotIn("exam_countdown", rel)
            ref = read_json(ROOT / "reference" / f"{task['task_id']}_expected.json")
            self.assertFalse(set(iter_keys(ref)) & FORBIDDEN_KEYS, f"{task['task_id']} reference keys")

    def test_dataset_and_bench_exports_carry_trace_metadata(self) -> None:
        run_dir = self.reference_runs["cnc_001_weekly_health_diagnosis"]
        meta_path = run_dir / "run_meta.json"
        meta = read_json(meta_path)
        meta["demo_session"] = "pilot_test_session"
        write_json(meta_path, meta)

        exports = self.scratch / "exports"
        dataset_path = export_dataset(run_dir, exports)
        self.assertTrue(dataset_path.name.endswith(".jsonl"))
        record = read_jsonl(dataset_path)[0]
        self.assertEqual(record["workspace_id"], "cnc_demo")
        self.assertEqual(record["session"], "pilot_test_session")
        self.assertTrue(record["run_id"])
        self.assertEqual(record["license"], "CC0-1.0")
        self.assertEqual(record["asset_id"], "CNC-01")
        self.assertTrue(record["provenance"]["available"])
        self.assertTrue(record["provenance"]["data"]["synthetic"])
        self.assertEqual(record["task"]["task_type"], "weekly_health_diagnosis")
        self.assertFalse(set(iter_keys(record)) & FORBIDDEN_KEYS)
        for artifact in record["artifacts"]:
            self.assertFalse(set(iter_keys(artifact.get("content", {}))) & FORBIDDEN_KEYS)

        bench_dir = export_bench(run_dir, exports)
        bench_manifest = read_json(bench_dir / "manifest.json")
        self.assertEqual(bench_manifest["workspace_id"], "cnc_demo")
        self.assertEqual(bench_manifest["session"], "pilot_test_session")
        self.assertTrue(bench_manifest["run_id"])
        self.assertEqual(bench_manifest["license"], "CC0-1.0")
        self.assertEqual(bench_manifest["provenance"], "provenance.json")
        self.assertTrue(bench_manifest["self_contained"])
        self.assertTrue((bench_dir / "reference" / "expected.json").is_file())
        bench_task = read_json(bench_dir / "task.json")
        self.assertEqual(bench_task["workspace"], "workspace")
        self.assertFalse(set(iter_keys(bench_task)) & FORBIDDEN_KEYS)

    def test_calibration_four_cases(self) -> None:
        report = run_calibration(self.tasks, workspace_id="cnc_demo")
        self.assertEqual(report["workspace_id"], "cnc_demo")
        self.assertEqual(report["license"], "CC0-1.0")
        self.assertTrue(report["session"])
        self.assertEqual(len(report["tasks"]), 12)
        for item in report["tasks"]:
            cases = item["cases"]
            self.assertTrue(cases["positive"]["passed"], item["task_id"])
            self.assertTrue(cases["alternative"]["passed"], item["task_id"])
            self.assertFalse(cases["wrong"]["passed"], item["task_id"])
            self.assertFalse(cases["partial"]["passed"], item["task_id"])

    def test_default_workspace_static_report(self) -> None:
        entry = get_workspace(None)
        self.assertEqual(entry["workspace_id"], "cnc_demo")
        overview = build_overview(root=self.scratch / "no-runs", workspace_id="cnc_demo")
        self.assertEqual(overview["workspace_id"], "cnc_demo")
        self.assertEqual(overview["tasks_total"], 12)

        report_path = generate_report(self.scratch / "cnc.html", workspace_id="cnc_demo")
        html = report_path.read_text(encoding="utf-8")
        self.assertIn("PlantTrace · 设备健康与生产质量工作台", html)
        self.assertIn("CNC 加工中心设备健康分析工作空间", html)
        self.assertIn("cnc_001_weekly_health_diagnosis", html)
        for term in ("学生", "家长", "考试", "复习", "知识点", "掌握度", "班级", "学科", "年级"):
            self.assertNotIn(term, html, term)
        for field in ("student_id", "weak_skills", "exam_countdown", "knowledge_graph", "question_bank"):
            self.assertNotIn(field, html, field)


if __name__ == "__main__":
    unittest.main()
