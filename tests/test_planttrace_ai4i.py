from __future__ import annotations

import csv
import unittest
import uuid
from pathlib import Path

from planttrace.calibration import run_calibration
from planttrace.core import run_task
from planttrace.export import export_bench, export_dataset
from planttrace.manifest_admin import validate_manifest
from planttrace.report import generate_report
from planttrace.utils import PROJECT_ROOT, read_json, read_jsonl, write_json
from planttrace.viewmodel import get_workspace, load_registry, workspace_tasks

ROOT = PROJECT_ROOT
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
FORBIDDEN_KEYS = {"student_id", "student_name", "student_profile", "weak_skills", "exam_countdown", "knowledge_graph", "question_bank"}


def iter_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from iter_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_keys(child)


class Ai4iAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scratch = ROOT / "tests" / "_tmp" / f"planttrace_ai4i_{uuid.uuid4().hex[:8]}"
        cls.scratch.mkdir(parents=True, exist_ok=True)
        cls.workspace_id = "ai4i_2020"
        cls.manifest = read_json(ROOT / "workspaces" / cls.workspace_id / "workspace_manifest.json")
        cls.manifest_path = ROOT / "workspaces" / cls.workspace_id / "workspace_manifest.json"
        cls.tasks = workspace_tasks(cls.workspace_id)
        cls.results = {}
        cls.runs = {}
        for task in cls.tasks:
            run_dir = cls.scratch / "reference" / cls.workspace_id / task["task_id"]
            cls.results[task["task_id"]] = run_task(task, run_dir, agent_name="reference")
            cls.runs[task["task_id"]] = run_dir

    def test_manifest_modes_checks_logs_and_source(self) -> None:
        registry = load_registry()
        self.assertEqual(len(registry["workspaces"]), 16)
        self.assertEqual(len(registry["classes"]), 6)
        self.assertIn("public_ai4i", {item["class_id"] for item in registry["classes"]})
        self.assertEqual(registry["workspaces"]["ai4i_2020"]["origin"], "public_ai4i")
        self.assertFalse(registry["workspaces"]["ai4i_2020"]["template"])
        self.assertTrue(registry["workspaces"]["ai4i_2020"]["protected"])
        self.assertEqual(get_workspace("ai4i_2020")["workspace_id"], "ai4i_2020")
        manifest = self.manifest
        self.assertEqual(validate_manifest(manifest, self.manifest_path), [])
        self.assertEqual(manifest["asset_type"], "ai4i")
        self.assertEqual(manifest["license"], "CC-BY-4.0")
        self.assertEqual(manifest["source"]["type"], "public")
        self.assertIn("AI4I 2020", manifest["source"]["citation"])
        self.assertEqual(set(manifest["tasks"]), set(TASK_TYPES))
        self.assertEqual(len(manifest["tasks"]), 12)
        self.assertEqual(manifest["tasks"]["weekly_health_diagnosis"]["min_checks_for_risk"], 8)
        self.assertEqual(manifest["tasks"]["weekly_health_diagnosis"]["risk_threshold"], 0.70)
        self.assertEqual(manifest["tasks"]["quality_goal_gap"]["target_overall_pass_rate"], 0.85)
        self.assertTrue((ROOT / "workspaces" / "ai4i_2020" / "raw" / "ai4i2020.csv").is_file())
        self.assertTrue((ROOT / "workspaces" / "ai4i_2020" / "raw" / "SOURCE.md").is_file())
        self.assertFalse(set(iter_keys(manifest)) & FORBIDDEN_KEYS)

        snapshot = ROOT / manifest["snapshot"]
        modes = read_json(snapshot / manifest["paths"]["failure_mode_graph"])["nodes"]
        self.assertEqual(len(modes), 5)
        self.assertAlmostEqual(sum(node["criticality"] for node in modes), 1.0, places=6)
        with (snapshot / manifest["paths"]["check_items"]).open(encoding="utf-8", newline="") as handle:
            checks = list(csv.DictReader(handle))
        self.assertEqual(len(checks), 5)
        logs = []
        for path in sorted((snapshot / manifest["paths"]["logs_dir"]).glob("*.jsonl")):
            logs.extend(read_jsonl(path))
        self.assertEqual(len(logs), 1740)
        self.assertEqual({row["asset_id"] for row in logs}, {"AI4I-01"})
        self.assertEqual({row["source"] for row in logs}, {"ai4i2020_failure_sample"})
        for row in logs:
            self.assertEqual(row["passed"], float(row["score"]) >= 0.6 * float(row["max_score"]))
        with (snapshot / manifest["paths"]["maintenance_history"]).open(encoding="utf-8", newline="") as handle:
            maintenance = list(csv.DictReader(handle))
        self.assertEqual(len(maintenance), 10)
        self.assertEqual(len(read_jsonl(snapshot / manifest["paths"]["incoming_logs"])), 12)
        self.assertEqual(len(list((snapshot / manifest["paths"]["reports_dir"]).glob("weekly_equipment_report_*.md"))), 2)
        provenance = read_json(ROOT / "workspaces" / "ai4i_2020" / "provenance.json")
        self.assertEqual(provenance["license"], "CC-BY-4.0")
        self.assertEqual(provenance["selection"]["rows_sample"], 348)
        self.assertIn("creativecommons.org/licenses/by/4.0", provenance["sources"][0]["license_url"])

    def test_all_12_reference_runs_pass(self) -> None:
        self.assertEqual(len(self.results), 12)
        for task in self.tasks:
            result = self.results[task["task_id"]]
            self.assertTrue(result["passed"], f"{task['task_id']}: {result.get('checks')}")
            self.assertFalse(set(iter_keys(task)) & FORBIDDEN_KEYS)
            ref = read_json(ROOT / "workspaces" / "ai4i_2020" / "reference" / f"{task['task_id']}_expected.json")
            self.assertFalse(set(iter_keys(ref)) & FORBIDDEN_KEYS)

    def test_four_case_calibration(self) -> None:
        report = run_calibration(self.tasks, workspace_id="ai4i_2020")
        self.assertEqual(report["workspace_id"], "ai4i_2020")
        self.assertEqual(report["license"], "CC-BY-4.0")
        self.assertEqual(len(report["tasks"]), 12)
        for item in report["tasks"]:
            cases = item["cases"]
            self.assertTrue(cases["positive"]["passed"], item["task_id"])
            self.assertTrue(cases["alternative"]["passed"], item["task_id"])
            self.assertFalse(cases["wrong"]["passed"], item["task_id"])
            self.assertFalse(cases["partial"]["passed"], item["task_id"])

    def test_exports_and_static_report(self) -> None:
        exports = self.scratch / "exports"
        count = 0
        for task in self.tasks:
            run_dir = self.runs[task["task_id"]]
            meta = read_json(run_dir / "run_meta.json")
            meta["demo_session"] = "ai4i_test"
            write_json(run_dir / "run_meta.json", meta)
            dataset_path = export_dataset(run_dir, exports)
            bench_dir = export_bench(run_dir, exports)
            count += 1
            record = read_jsonl(dataset_path)[0]
            self.assertEqual(record["workspace_id"], "ai4i_2020")
            self.assertEqual(record["license"], "CC-BY-4.0")
            self.assertTrue(record["provenance"]["available"])
            self.assertFalse(set(iter_keys(record)) & FORBIDDEN_KEYS)
            bench_manifest = read_json(bench_dir / "manifest.json")
            self.assertEqual(bench_manifest["workspace_id"], "ai4i_2020")
            self.assertEqual(bench_manifest["license"], "CC-BY-4.0")
            self.assertTrue(bench_manifest["self_contained"])
        report_path = generate_report(self.scratch / "reports" / "ai4i.html", workspace_id="ai4i_2020")
        html = report_path.read_text(encoding="utf-8")
        self.assertIn("AI4I 2020", html)
        self.assertEqual(count, 12)
        self.assertEqual(len(list((exports / "dataset").glob("*.jsonl"))), 12)
        self.assertEqual(len([path for path in (exports / "bench").iterdir() if path.is_dir()]), 12)


if __name__ == "__main__":
    unittest.main()
