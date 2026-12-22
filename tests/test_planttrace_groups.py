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
BASE_GROUPS = [
    ("cnc", "cnc_demo", "cnc_group", "CNC", "CNC 加工中心"),
    ("robot", "robot_demo", "robot_group", "ROBOT", "工业机器人"),
    ("compressor", "compressor_demo", "compressor_group", "COMPRESSOR", "空压机"),
    ("conveyor", "conveyor_demo", "conveyor_group", "CONVEYOR", "自动化输送线"),
    ("aoi", "aoi_demo", "aoi_group", "AOI", "AOI 视觉检测"),
]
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
# (group, workspace_id, class_id, asset_id, label, task_prefix, variant, template)
WORKSPACES: list[tuple[str, str, str, str, str, str, int, bool]] = []
for _group, _base_ws, _class_id, _asset_prefix, _label in BASE_GROUPS:
    for _variant in (0, 1, 2):
        _suffix = "" if _variant == 0 else f"_{_variant + 1:02d}"
        _workspace = _base_ws + _suffix
        _asset = f"{_asset_prefix}-{_variant + 1:02d}"
        WORKSPACES.append(
            (
                _group,
                _workspace,
                _class_id,
                _asset,
                _label,
                _group if _variant == 0 else _workspace,
                _variant,
                _variant == 0,
            )
        )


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


class SyntheticFinalAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scratch = ROOT / "tests" / "_tmp" / f"planttrace_groups_{uuid.uuid4().hex[:8]}"
        cls.scratch.mkdir(parents=True, exist_ok=True)
        cls.tasks_by_workspace: dict[str, list[dict]] = {}
        cls.results: dict[str, dict] = {}
        cls.runs: dict[str, Path] = {}
        for _group, workspace_id, _class_id, _asset_id, _label, _prefix, _variant, _template in WORKSPACES:
            tasks = workspace_tasks(workspace_id)
            cls.tasks_by_workspace[workspace_id] = tasks
            for task in tasks:
                run_dir = cls.scratch / "reference" / workspace_id / task["task_id"]
                cls.results[task["task_id"]] = run_task(task, run_dir, agent_name="reference")
                cls.runs[task["task_id"]] = run_dir

    def test_registry_and_fifteen_manifests(self) -> None:
        registry = load_registry()
        self.assertEqual(registry["default_workspace"], "cnc_demo")
        self.assertEqual(len(registry["workspaces"]), 16)
        self.assertEqual(len(registry["classes"]), 6)
        self.assertEqual(sum(len(item["assets"]) for item in registry["classes"]), 16)
        self.assertTrue({item[2] for item in WORKSPACES}.issubset({item["class_id"] for item in registry["classes"]}))
        self.assertTrue({item[1] for item in WORKSPACES}.issubset(set(registry["workspaces"])))
        self.assertTrue({"cnc_group", "robot_group", "compressor_group", "conveyor_group", "aoi_group"}.issubset({item["class_id"] for item in registry["classes"]}))
        for group, workspace_id, _class_id, _asset_id, _label, _prefix, variant, template in WORKSPACES:
            cfg = registry["workspaces"][workspace_id]
            self.assertEqual(cfg["template"], template)
            self.assertTrue(cfg["protected"])
            self.assertEqual(cfg["origin"], "builtin" if variant == 0 else "derived")
            self.assertEqual(get_workspace(workspace_id)["workspace_id"], workspace_id)

        synthetic_manifests = 0
        for group, workspace_id, _class_id, asset_id, label, prefix, variant, _template in WORKSPACES:
            manifest_path = ROOT / "workspaces" / workspace_id / "workspace_manifest.json"
            manifest = read_json(manifest_path)
            self.assertEqual(validate_manifest(manifest, manifest_path), [], workspace_id)
            self.assertEqual(manifest["workspace_id"], workspace_id)
            self.assertEqual(manifest["asset_type"], group)
            self.assertEqual(manifest["asset_type_label"], label)
            self.assertEqual(manifest["asset_id"], asset_id)
            self.assertEqual(manifest["license"], "CC0-1.0")
            self.assertEqual(set(manifest["tasks"]), set(TASK_TYPES))
            self.assertEqual(len(manifest["tasks"]), 12)
            self.assertTrue(all(cfg["task_id"].startswith(f"{prefix}_0") for cfg in manifest["tasks"].values()), workspace_id)
            frozen = manifest["tasks"]["weekly_health_diagnosis"]
            self.assertEqual(frozen["min_checks_for_risk"], 8, workspace_id)
            self.assertEqual(frozen["risk_threshold"], 0.70, workspace_id)
            self.assertEqual(frozen["stable_threshold"], 0.80, workspace_id)
            self.assertEqual(manifest["tasks"]["coverage_gap"]["maintenance_window_days"], 14)
            self.assertEqual(manifest["tasks"]["daily_health_update"]["health_update_rate"], 0.25)
            self.assertEqual(manifest["tasks"]["maintenance_plan"]["maintenance_minutes_per_day"], 30)
            self.assertEqual(manifest["tasks"]["quality_goal_gap"]["target_mode_pass_rate"], 0.80)
            self.assertEqual(manifest["tasks"]["quality_goal_gap"]["target_overall_pass_rate"], 0.85)
            self.assertEqual(manifest["tasks"]["remediation_path"]["health_threshold"], 0.75)
            self.assertFalse(set(iter_keys(manifest)) & FORBIDDEN_KEYS, workspace_id)
            synthetic_manifests += 1

            snapshot = ROOT / manifest["snapshot"]
            modes = read_json(snapshot / manifest["paths"]["failure_mode_graph"])["nodes"]
            self.assertEqual(len(modes), 8, workspace_id)
            self.assertAlmostEqual(sum(node["criticality"] for node in modes), 1.0, places=9)
            checks = read_csv_rows(snapshot / manifest["paths"]["check_items"])
            self.assertEqual(len(checks), 48)
            logs = []
            for path in sorted((snapshot / manifest["paths"]["logs_dir"]).glob("*.jsonl")):
                logs.extend(read_jsonl(path))
            self.assertEqual(len(logs), 96)
            self.assertEqual({row["asset_id"] for row in logs}, {asset_id})
            for row in logs:
                self.assertEqual(row["passed"], float(row["score"]) >= 0.6 * float(row["max_score"]))
            self.assertEqual(len(read_csv_rows(snapshot / manifest["paths"]["maintenance_history"])), 15)
            self.assertEqual(len(read_jsonl(snapshot / manifest["paths"]["incoming_logs"])), 12)
            self.assertEqual(len(list((snapshot / manifest["paths"]["reports_dir"]).glob("weekly_equipment_report_*.md"))), 2)
            if workspace_id == "cnc_demo":
                tasks_dir, reference_dir = ROOT / "tasks", ROOT / "reference"
            else:
                tasks_dir = ROOT / "workspaces" / workspace_id / "tasks"
                reference_dir = ROOT / "workspaces" / workspace_id / "reference"
            self.assertEqual(len(list(tasks_dir.glob("*.json"))), 12)
            self.assertEqual(len(list(reference_dir.glob("*_expected.json"))), 12)
            self.assertTrue((snapshot / manifest["paths"]["inspection_standard"]).is_file())
        self.assertEqual(synthetic_manifests, 15)

    def test_derived_devices_have_distinct_history(self) -> None:
        for _group, base_ws, _class_id, _base_asset, _label, _prefix, _variant, _template in [item for item in WORKSPACES if item[6] == 0]:
            base_manifest = read_json(ROOT / "workspaces" / base_ws / "workspace_manifest.json")
            base_snapshot = ROOT / base_manifest["snapshot"]
            base_profile = read_json(base_snapshot / base_manifest["paths"]["asset_profile"])
            base_maintenance = read_csv_rows(base_snapshot / base_manifest["paths"]["maintenance_history"])
            for derived in [item for item in WORKSPACES if item[6] != 0 and item[0] == _group]:
                workspace_id = derived[1]
                manifest = read_json(ROOT / "workspaces" / workspace_id / "workspace_manifest.json")
                provenance = read_json(ROOT / "workspaces" / workspace_id / "provenance.json")
                self.assertEqual(provenance["derived_from"], base_ws)
                self.assertEqual(provenance["derivation"]["variant"], derived[6])
                snapshot = ROOT / manifest["snapshot"]
                profile = read_json(snapshot / manifest["paths"]["asset_profile"])
                self.assertNotEqual(profile["health_index"], base_profile["health_index"])
                maintenance = read_csv_rows(snapshot / manifest["paths"]["maintenance_history"])
                self.assertNotEqual([row["performed_date"] for row in maintenance], [row["performed_date"] for row in base_maintenance])
                logs = []
                for path in sorted((snapshot / manifest["paths"]["logs_dir"]).glob("*.jsonl")):
                    logs.extend(read_jsonl(path))
                base_logs = []
                for path in sorted((base_snapshot / base_manifest["paths"]["logs_dir"]).glob("*.jsonl")):
                    base_logs.extend(read_jsonl(path))
                self.assertNotEqual([row["duration_sec"] for row in logs], [row["duration_sec"] for row in base_logs])

    def test_all_180_reference_runs_pass(self) -> None:
        self.assertEqual(len(self.results), 180)
        for workspace_id, tasks in self.tasks_by_workspace.items():
            self.assertEqual(len(tasks), 12, workspace_id)
            self.assertEqual({task["task_type"] for task in tasks}, set(TASK_TYPES))
            for task in tasks:
                result = self.results[task["task_id"]]
                self.assertTrue(result["passed"], f"{workspace_id} {task['task_id']}: {result.get('checks')}")
                self.assertTrue(self.runs[task["task_id"]].is_dir())
                self.assertFalse(set(iter_keys(task)) & FORBIDDEN_KEYS)
                ref_dir = ROOT / "reference" if workspace_id == "cnc_demo" else ROOT / "workspaces" / workspace_id / "reference"
                ref = read_json(ref_dir / f"{task['task_id']}_expected.json")
                self.assertFalse(set(iter_keys(ref)) & FORBIDDEN_KEYS)

    def test_all_15_workspaces_four_case_calibration(self) -> None:
        for _group, workspace_id, _class_id, _asset_id, _label, _prefix, _variant, _template in WORKSPACES:
            report = run_calibration(self.tasks_by_workspace[workspace_id], workspace_id=workspace_id)
            self.assertEqual(report["workspace_id"], workspace_id)
            self.assertEqual(report["license"], "CC0-1.0")
            self.assertTrue(report["session"])
            self.assertEqual(len(report["tasks"]), 12)
            for item in report["tasks"]:
                cases = item["cases"]
                self.assertTrue(cases["positive"]["passed"], item["task_id"])
                self.assertTrue(cases["alternative"]["passed"], item["task_id"])
                self.assertFalse(cases["wrong"]["passed"], item["task_id"])
                self.assertFalse(cases["partial"]["passed"], item["task_id"])

    def test_180_dataset_bench_exports_and_15_static_reports(self) -> None:
        exports = self.scratch / "exports"
        dataset_count = 0
        bench_count = 0
        for _group, workspace_id, _class_id, asset_id, label, _prefix, _variant, _template in WORKSPACES:
            for task in self.tasks_by_workspace[workspace_id]:
                run_dir = self.runs[task["task_id"]]
                meta_path = run_dir / "run_meta.json"
                meta = read_json(meta_path)
                meta["demo_session"] = f"groups_test_{workspace_id}"
                write_json(meta_path, meta)
                dataset_path = export_dataset(run_dir, exports)
                bench_dir = export_bench(run_dir, exports)
                dataset_count += 1
                bench_count += 1
                record = read_jsonl(dataset_path)[0]
                self.assertEqual(record["workspace_id"], workspace_id)
                self.assertEqual(record["asset_id"], asset_id)
                self.assertEqual(record["license"], "CC0-1.0")
                self.assertTrue(record["provenance"]["available"])
                self.assertFalse(set(iter_keys(record)) & FORBIDDEN_KEYS)
                bench_manifest = read_json(bench_dir / "manifest.json")
                self.assertEqual(bench_manifest["workspace_id"], workspace_id)
                self.assertEqual(bench_manifest["license"], "CC0-1.0")
                self.assertTrue(bench_manifest["self_contained"])
                self.assertTrue((bench_dir / "reference" / "expected.json").is_file())
                self.assertFalse(set(iter_keys(read_json(bench_dir / "task.json"))) & FORBIDDEN_KEYS)
            report_path = generate_report(self.scratch / "reports" / f"{workspace_id}.html", workspace_id=workspace_id)
            html = report_path.read_text(encoding="utf-8")
            self.assertIn(label, html)
            self.assertNotIn("学生", html)
            self.assertNotIn("家长", html)
        self.assertEqual(dataset_count, 180)
        self.assertEqual(bench_count, 180)
        self.assertEqual(len(list((exports / "dataset").glob("*.jsonl"))), 180)
        self.assertEqual(len([path for path in (exports / "bench").iterdir() if path.is_dir()]), 180)
        self.assertEqual(len(list((self.scratch / "reports").glob("*.html"))), 15)


if __name__ == "__main__":
    unittest.main()
