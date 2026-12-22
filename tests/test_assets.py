from __future__ import annotations

import json
import os
import shutil
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from planttrace.assets import build_asset_admin, create_asset, delete_asset, update_asset
from planttrace.utils import PROJECT_ROOT, read_json, write_json

ROOT = PROJECT_ROOT


class EquipmentAdminTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = ROOT / "tests" / "_tmp" / f"planttrace_admin_{uuid.uuid4().hex[:8]}"
        self.workspaces = self.scratch / "workspaces"
        self.workspaces.mkdir(parents=True, exist_ok=True)
        template_dir = self.workspaces / "cnc_demo"
        shutil.copytree(ROOT / "workspaces" / "cnc_demo", template_dir)
        registry = {
            "description": "test registry",
            "default_workspace": "cnc_demo",
            "classes": [
                {
                    "class_id": "cnc_group",
                    "name": "CNC 设备组",
                    "asset_type": "cnc",
                    "assets": [
                        {
                            "asset_id": "CNC-01",
                            "asset_name": "CNC 加工中心 01",
                            "workspace_id": "cnc_demo",
                        }
                    ],
                }
            ],
            "workspaces": {
                "cnc_demo": {
                    "manifest": str(template_dir / "workspace_manifest.json"),
                    "tasks_dir": str(ROOT / "tasks"),
                    "reference_dir": str(ROOT / "reference"),
                    "template": True,
                    "protected": True,
                    "origin": "builtin",
                }
            },
        }
        write_json(self.workspaces / "registry.json", registry)
        self.env = patch.dict(os.environ, {"PLANTRACE_WORKSPACES_DIR": str(self.workspaces)})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()

    def test_admin_lists_template_and_equipment(self) -> None:
        admin = build_asset_admin()
        self.assertIn("cnc_demo", {item["workspace_id"] for item in admin["templates"]})
        self.assertEqual(admin["assets"][0]["asset_id"], "CNC-01")
        self.assertEqual(admin["assets"][0]["asset_type"], "cnc")
        self.assertEqual(admin["assets"][0]["asset_name"], "CNC 加工中心 01")
        self.assertTrue(admin["assets"][0]["protected"])

    def test_create_update_delete_equipment_workspace(self) -> None:
        payload = {
            "template_workspace_id": "cnc_demo",
            "workspace_id": "cnc_ui_101",
            "asset_id": "CNC-101",
            "asset_name": "CNC 测试设备 101",
            "model": "CNC-800H",
            "audit_title": "客户审核 / 年度保养（CNC 加工中心）",
            "preferred_maintenance_minutes_per_day": 30,
            "class_mode": "existing",
            "class_id": "cnc_group",
        }
        created = create_asset(payload)
        self.assertEqual(created["tasks_built"], 12)
        target = self.workspaces / "cnc_ui_101"
        manifest = read_json(target / "workspace_manifest.json")
        self.assertEqual(manifest["asset_id"], "CNC-101")
        self.assertEqual(manifest["asset_name"], "CNC 测试设备 101")
        profile = read_json(target / "snapshot" / manifest["paths"]["asset_profile"])
        self.assertEqual(profile["asset_name"], "CNC 测试设备 101")
        self.assertTrue(all(value == 0.0 for value in profile["health_index"].values()))
        self.assertEqual(len(list((target / "snapshot" / manifest["paths"]["logs_dir"]).glob("*.jsonl"))), 0)
        self.assertEqual(len(list((target / "tasks").glob("cnc_ui_101_*.json"))), 12)

        updated = update_asset(
            {
                "workspace_id": "cnc_ui_101",
                "asset_name": "CNC 测试设备 102",
                "model": "CNC-800H",
                "class_mode": "existing",
                "class_id": "cnc_group",
            }
        )
        self.assertEqual(updated["asset_name"], "CNC 测试设备 102")
        manifest = read_json(target / "workspace_manifest.json")
        self.assertEqual(manifest["asset_name"], "CNC 测试设备 102")
        profile = read_json(target / "snapshot" / manifest["paths"]["asset_profile"])
        self.assertEqual(profile["asset_name"], "CNC 测试设备 102")

        deleted = delete_asset({"workspace_id": "cnc_ui_101", "confirm": "cnc_ui_101"})
        self.assertTrue(deleted["ok"])
        self.assertFalse(target.exists())
        self.assertTrue((ROOT / deleted["moved_to"]).exists())
        registry = read_json(self.workspaces / "registry.json")
        self.assertNotIn("cnc_ui_101", registry["workspaces"])
        self.assertEqual(len(registry["classes"][0]["assets"]), 1)


if __name__ == "__main__":
    unittest.main()
