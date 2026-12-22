from __future__ import annotations

import csv
import json
import shutil
import unittest
import uuid
from datetime import date, timedelta
from pathlib import Path

from planttrace.entry import apply_entry, build_entry_options
from planttrace.utils import PROJECT_ROOT, read_json, read_jsonl, write_json
from planttrace.viewmodel import get_workspace

ROOT = PROJECT_ROOT


class EntryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = ROOT / "workspaces" / "cnc_demo"
        self.scratch = ROOT / "tests" / "_tmp" / f"planttrace_entry_{uuid.uuid4().hex[:8]}"
        self.scratch.mkdir(parents=True, exist_ok=True)
        self.copy = self.scratch / "cnc_demo"
        shutil.copytree(self.workspace, self.copy)
        manifest_path = self.copy / "workspace_manifest.json"
        manifest = read_json(manifest_path)
        manifest["snapshot"] = (self.copy / "snapshot").resolve().relative_to(ROOT).as_posix()
        write_json(manifest_path, manifest)
        self.manifest_path = manifest_path
        self.entry = {
            "workspace_id": "cnc_demo",
            "manifest_path": str(manifest_path),
            "tasks_dir": str(self.copy / "tasks"),
            "reference_dir": str(self.copy / "reference"),
        }

    def test_entry_options_use_equipment_contract(self) -> None:
        options = build_entry_options(get_workspace("cnc_demo"))
        self.assertEqual(options["workspace_id"], "cnc_demo")
        self.assertEqual(options["asset_id"], "CNC-01")
        self.assertEqual(options["asset_name"], "CNC 加工中心 01")
        self.assertEqual(len(options["skills"]), 8)
        self.assertEqual(len(options["questions"]), 48)
        self.assertIn("severity", options["questions"][0])
        self.assertNotIn("difficulty", options["questions"][0])
        self.assertIn("定期保养", options["maintenance_actions"])
        self.assertEqual(options["dates_default"]["end"], date.today().isoformat())

    def test_apply_entry_appends_new_equipment_records(self) -> None:
        manifest = read_json(self.manifest_path)
        check_path = self.copy / "snapshot" / manifest["paths"]["check_items"]
        with check_path.open(encoding="utf-8", newline="") as handle:
            checks = list(csv.DictReader(handle))
        check = next(row for row in checks if row["failure_mode_id"] == "cnc.spindle_vibration")
        today = date.today().isoformat()
        payload = {
            "workspace": "cnc_demo",
            "asset_id": "CNC-01",
            "start_date": today,
            "end_date": today,
            "logs": [
                {
                    "date": today,
                    "failure_mode_id": "cnc.spindle_vibration",
                    "check_id": check["check_id"],
                    "passed": True,
                    "duration_sec": 42,
                    "attempt": 1,
                }
            ],
            "reviews": [
                {
                    "date": today,
                    "failure_mode_id": "cnc.spindle_vibration",
                    "action": "定期保养",
                    "duration_min": 25,
                }
            ],
            "align_manifest": False,
            "rebuild": False,
        }
        result = apply_entry(self.entry, payload)
        self.assertEqual(result["logs_added"], 1)
        self.assertEqual(result["reviews_added"], 1)

        log_path = self.copy / "snapshot" / manifest["paths"]["logs_dir"] / f"{today}.jsonl"
        rows = read_jsonl(log_path)
        added = rows[-1]
        self.assertEqual(added["asset_id"], "CNC-01")
        self.assertEqual(added["failure_mode_id"], "cnc.spindle_vibration")
        self.assertTrue(added["passed"])
        self.assertEqual(added["shift"], "早班")
        self.assertTrue(added["work_order_id"].startswith("WO-UI-"))
        self.assertEqual(added["source"], "ui_entry")
        self.assertTrue(added["inspection_id"].startswith("EI"))

        history_path = self.copy / "snapshot" / manifest["paths"]["maintenance_history"]
        with history_path.open(encoding="utf-8", newline="") as handle:
            records = list(csv.DictReader(handle))
        self.assertEqual(records[-1]["action"], "定期保养")
        self.assertEqual(records[-1]["asset_id"], "CNC-01")
        self.assertTrue(records[-1]["work_order_id"].startswith("WO-M-UI-"))
        self.assertTrue(records[-1]["maintenance_id"].startswith("EM"))

    def test_future_dates_are_rejected(self) -> None:
        payload = {
            "workspace": "cnc_demo",
            "asset_id": "CNC-01",
            "start_date": (date.today() + timedelta(days=1)).isoformat(),
            "end_date": (date.today() + timedelta(days=1)).isoformat(),
            "logs": [],
            "reviews": [],
            "align_manifest": False,
            "rebuild": False,
        }
        with self.assertRaises(ValueError) as ctx:
            apply_entry(self.entry, payload)
        self.assertIn("不能晚于当前日期", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
