from __future__ import annotations

import csv
import shutil
import unittest
import uuid
from datetime import date
from pathlib import Path

from planttrace.ingest import ingest_records, ingest_text, parse_ingest
from planttrace.utils import PROJECT_ROOT, read_json, read_jsonl, write_json

ROOT = PROJECT_ROOT


class IngestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = ROOT / "tests" / "_tmp" / f"planttrace_ingest_{uuid.uuid4().hex[:8]}"
        self.scratch.mkdir(parents=True, exist_ok=True)
        self.copy = self.scratch / "cnc_demo"
        shutil.copytree(ROOT / "workspaces" / "cnc_demo", self.copy)
        manifest_path = self.copy / "workspace_manifest.json"
        manifest = read_json(manifest_path)
        manifest["snapshot"] = (self.copy / "snapshot").resolve().relative_to(ROOT).as_posix()
        write_json(manifest_path, manifest)
        self.manifest = manifest
        self.entry = {
            "workspace_id": "cnc_demo",
            "manifest_path": str(manifest_path),
            "tasks_dir": str(self.copy / "tasks"),
            "reference_dir": str(self.copy / "reference"),
        }
        self.today = date.today().isoformat()
        with (self.copy / "snapshot" / manifest["paths"]["check_items"]).open(encoding="utf-8", newline="") as handle:
            self.check = next(row for row in csv.DictReader(handle) if row["failure_mode_id"] == "cnc.spindle_vibration")

    def test_csv_logs_append_with_factory_source(self) -> None:
        csv_text = (
            "date,failure_mode_id,check_id,passed,duration_sec,shift\n"
            f"{self.today},cnc.spindle_vibration,{self.check['check_id']},false,45,早班\n"
        )
        result = ingest_text(self.entry, "logs", "csv", csv_text, rebuild=False)
        self.assertEqual(result["logs_added"], 1)
        self.assertEqual(result["kind"], "logs")
        self.assertEqual(result["source"], "factory_ingest")
        rows = read_jsonl(self.copy / "snapshot" / self.manifest["paths"]["logs_dir"] / f"{self.today}.jsonl")
        record = rows[-1]
        self.assertFalse(record["passed"])
        self.assertEqual(record["failure_mode_id"], "cnc.spindle_vibration")
        self.assertEqual(record["source"], "factory_ingest")
        self.assertTrue(record["work_order_id"].startswith("WO-FACTORY-"))
        self.assertTrue(record["inspection_id"].startswith("EI"))

    def test_jsonl_maintenance_and_records_api_path(self) -> None:
        record = {
            "date": self.today,
            "failure_mode_id": "cnc.spindle_vibration",
            "action": "工厂接入保养",
            "duration_min": 30,
            "note": "factory csv tester",
        }
        result = ingest_records(self.entry, "maintenance", [{"asset_id": "CNC-01", **record}], rebuild=False)
        self.assertEqual(result["reviews_added"], 1)
        history_path = self.copy / "snapshot" / self.manifest["paths"]["maintenance_history"]
        with history_path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[-1]["action"], "工厂接入保养")
        self.assertEqual(rows[-1]["note"], "factory csv tester")
        self.assertTrue(rows[-1]["work_order_id"].startswith("WO-M-FACTORY-"))

        jl = "\n".join(
            [
                '{"date": "' + self.today + '", "failure_mode_id": "cnc.spindle_vibration", '
                '"check_id": "' + self.check["check_id"] + '", "passed": true, "duration_sec": 50}',
            ]
        )
        records = parse_ingest(jl, "jsonl", "logs")
        self.assertEqual(len(records), 1)
        result2 = ingest_text(self.entry, "logs", "jsonl", jl, rebuild=False)
        self.assertEqual(result2["logs_added"], 1)

    def test_invalid_records_are_rejected_without_writing(self) -> None:
        logs_path = self.copy / "snapshot" / self.manifest["paths"]["logs_dir"] / f"{self.today}.jsonl"
        before = len(logs_path.read_text(encoding="utf-8").splitlines()) if logs_path.exists() else 0
        with self.assertRaises(ValueError):
            ingest_records(
                self.entry,
                "logs",
                [
                    {
                        "asset_id": "OTHER-99",
                        "date": self.today,
                        "failure_mode_id": "cnc.spindle_vibration",
                        "check_id": self.check["check_id"],
                        "passed": True,
                        "duration_sec": 30,
                    }
                ],
                rebuild=False,
            )
        with self.assertRaises(ValueError):
            ingest_text(self.entry, "logs", "csv", "date,failure_mode_id,check_id,passed,duration_sec\n", rebuild=False)
        self.assertEqual(before, 0)


if __name__ == "__main__":
    unittest.main()
