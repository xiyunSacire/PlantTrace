from __future__ import annotations

import unittest
import uuid
from pathlib import Path

from planttrace.calibration import _apply_calibration_case
from planttrace.utils import PROJECT_ROOT, read_json, write_json


class CalibrationEdgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_root = Path(PROJECT_ROOT) / "tests" / "_tmp"
        self.temp_root.mkdir(parents=True, exist_ok=True)
        self.case = self.temp_root / f"calibration_edges_{uuid.uuid4().hex[:8]}"
        self.case.mkdir(parents=True)

    def _run(self, task_type: str, data: dict, case: str = "partial") -> tuple[dict, dict, dict]:
        workspace = self.case / f"{task_type}_{case}_{uuid.uuid4().hex[:6]}"
        output = workspace / "outputs" / "result.json"
        output.parent.mkdir(parents=True)
        write_json(output, data)
        before = read_json(output)
        task = {"task_type": task_type, "required_outputs": ["outputs/result.json"]}
        _apply_calibration_case(task, workspace, case)
        return task, before, read_json(output)

    def test_partial_with_empty_and_singleton_lists_still_changes_output(self) -> None:
        cases = {
            "weekly_health_diagnosis": {
                "task_id": "t",
                "high_risk_modes": [],
                "stable_modes": [{"failure_mode_id": "m1"}],
                "recommendations": [{"action": "a"}],
                "summary": "summary",
            },
            "coverage_gap": {
                "task_id": "t",
                "covered_modes": [],
                "uncovered_modes": [],
                "summary": "summary",
            },
            "maintenance_plan": {
                "task_id": "t",
                "high_risk_modes": [],
                "days": [{"date": "2026-12-22", "items": [], "total_minutes": 0}],
            },
            "report_fact_check": {
                "task_id": "t",
                "report_predates_period": False,
                "report_claims": [],
            },
        }
        for task_type, data in cases.items():
            with self.subTest(task_type=task_type):
                _task, before, after = self._run(task_type, data)
                self.assertNotEqual(before, after, task_type)

        _task, before, after = self._run(
            "remediation_path",
            {
                "task_id": "t",
                "summary": "summary",
                "remediation_sequence": [{"order": 1, "failure_mode_id": "m1"}],
                "total_targets": 1,
            },
            "wrong",
        )
        self.assertEqual(after["remediation_sequence"], [])
        self.assertNotEqual(before, after)

        _task, before, after = self._run(
            "manager_summary",
            {
                "task_id": "t",
                "high_risk_modes": [],
                "uncovered_modes": [{"failure_mode_id": "u1"}],
                "next_week_focus": [{"failure_mode_id": "u1"}],
                "manager_talking_points": ["one", "two", "three"],
                "summary": "summary",
            },
            "wrong",
        )
        self.assertEqual(after["uncovered_modes"], [])
        self.assertNotEqual(before, after)

    def test_noop_fallback_marks_the_case_as_different(self) -> None:
        _task, before, after = self._run(
            "maintenance_time_audit",
            {"task_id": "t", "summary": "", "total_duration_sec": 10},
        )
        self.assertEqual(after["task_id"], "t__calibration_partial")
        self.assertNotEqual(before, after)


if __name__ == "__main__":
    unittest.main()
