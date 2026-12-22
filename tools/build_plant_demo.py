#!/usr/bin/env python3
"""Deterministically build the synthetic PlantTrace equipment workspaces.

Default: build all five equipment groups, each with one main asset and two
derived assets (15 workspaces):
- cnc_demo (project-root tasks/reference, default workspace)
- robot_demo, compressor_demo, conveyor_demo, aoi_demo
  (each owns workspaces/<workspace_id>/tasks and reference)
- cnc_demo_02/03, robot_demo_02/03, compressor_demo_02/03,
  conveyor_demo_02/03, aoi_demo_02/03 (derived variants with independent
  random seeds, shifted maintenance dates, adjusted health baselines and
  preferred maintenance minutes).

Each workspace has 8 failure modes, 48 check items, 96 inspection logs over 7
days, 15 maintenance records, 2 weekly equipment reports and 12 incoming raw
log rows (3 valid + 9 malformed).  The 12 task definitions and hidden
references are produced by the existing builder.  No network, no third-party
dependencies and no real factory data.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import random
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PERIOD = {"start": "2026-12-15", "end": "2026-12-21"}
AUDIT_DATE = "2027-01-15"
GENERATOR_VERSION = "1.0.0"
ALL_GROUPS = ("cnc", "robot", "compressor", "conveyor", "aoi")

# Frozen PlantTrace v1 numerical contract (user-confirmed 2026-12-22).
PASS_RATIO = 0.6
MIN_CHECKS_FOR_RISK = 8
RISK_THRESHOLD = 0.70
STABLE_THRESHOLD = 0.80
HEALTH_THRESHOLD = 0.75
HEALTH_UPDATE_RATE = 0.25
MAINTENANCE_WINDOW_DAYS = 14
PLAN_DAYS = 7
PLAN_MINUTES_PER_DAY = 30
PLAN_MIN_COVERAGE = 2
TARGET_MODE_PASS_RATE = 0.80
TARGET_OVERALL_PASS_RATE = 0.85
FOCUS_MODE_COUNT = 3
SLOW_AVG_DURATION_SEC = 90

DATES = [
    "2026-12-15", "2026-12-15",
    "2026-12-16", "2026-12-16",
    "2026-12-17", "2026-12-17",
    "2026-12-18", "2026-12-18",
    "2026-12-19", "2026-12-19",
    "2026-12-20", "2026-12-21",
]

# Shared "role" parameters.  Roles are stable positions in each group's data
# design, not public identifiers: A/C/D/E are high-risk, G stable, B/F/H neutral.
ROLES = ("A", "B", "C", "D", "E", "F", "G", "H")

ROLE_PARAMS: dict[str, dict[str, Any]] = {
    "A": {
        "criticality": 0.16,
        "target_pass": 5,
        "initial_health": 0.38,
        "duration": (70, 180),
        "maintenance_dates": ["2026-11-18", "2026-11-25", "2026-11-28"],
        "prereq_roles": [],
    },
    "B": {
        "criticality": 0.10,
        "target_pass": 9,
        "initial_health": 0.68,
        "duration": (30, 110),
        "maintenance_dates": ["2026-11-21", "2026-12-04"],
        "prereq_roles": [],
    },
    "C": {
        "criticality": 0.14,
        "target_pass": 6,
        "initial_health": 0.60,
        "duration": (50, 130),
        "maintenance_dates": ["2026-11-24", "2026-12-05"],
        "prereq_roles": ["A"],
    },
    "D": {
        "criticality": 0.10,
        "target_pass": 7,
        "initial_health": 0.72,
        "duration": (35, 120),
        "maintenance_dates": ["2026-11-25", "2026-12-10"],
        "prereq_roles": [],
    },
    "E": {
        "criticality": 0.12,
        "target_pass": 8,
        "initial_health": 0.78,
        "duration": (60, 150),
        "maintenance_dates": ["2026-11-29", "2026-12-19"],
        "prereq_roles": ["B"],
    },
    "F": {
        "criticality": 0.14,
        "target_pass": 9,
        "initial_health": 0.58,
        "duration": (45, 140),
        "maintenance_dates": ["2026-12-18"],
        "prereq_roles": ["D", "E"],
    },
    "G": {
        "criticality": 0.10,
        "target_pass": 10,
        "initial_health": 0.82,
        "duration": (25, 100),
        "maintenance_dates": ["2026-12-20"],
        "prereq_roles": [],
    },
    "H": {
        "criticality": 0.14,
        "target_pass": 9,
        "initial_health": 0.74,
        "duration": (50, 140),
        "maintenance_dates": ["2026-11-30", "2026-12-15"],
        "prereq_roles": ["E"],
    },
}

# Group definitions.  Mode prerequisites are roles, mapped to mode IDs at build time.
GROUPS: dict[str, dict[str, Any]] = {
    "cnc": {
        "workspace_id": "cnc_demo",
        "class_id": "cnc_group",
        "class_name": "CNC 设备组",
        "label": "CNC 加工中心",
        "english_label": "CNC",
        "asset_id": "CNC-01",
        "asset_name": "CNC 加工中心 01",
        "alternate_asset_id": "CNC-02",
        "line_id": "LINE-CNC-01",
        "model": "CNC-800H",
        "task_prefix": "cnc",
        "check_prefix": "CNC",
        "graph_description": "CNC machining-centre failure mode graph",
        "audit_title": "客户审核 / 年度保养（CNC 加工中心）",
        "claim_keywords": ["主轴振动", "冷却液压力", "刀具磨损"],
        "old_report_claims": [
            "本周整体点检通过率约 68%。",
            "重点关注：主轴振动、冷却液压力。",
            "建议：安排主轴与冷却系统专项点检。",
        ],
        "latest_report_claims": [
            "主轴振动与刀具磨损仍是高风险故障模式。",
            "冷却液压力近期点检通过率偏低，需安排复检。",
            "导轨润滑已按计划完成保养，风险有所缓解。",
        ],
        "modes": {
            "A": {"failure_mode_id": "cnc.spindle_vibration", "name": "主轴振动", "subsystem": "主轴系统", "check_type": "vibration", "action": "主轴振动复检"},
            "B": {"failure_mode_id": "cnc.coolant_pressure", "name": "冷却液压力", "subsystem": "冷却系统", "check_type": "pressure", "action": "冷却液压力复检"},
            "C": {"failure_mode_id": "cnc.tool_wear", "name": "刀具磨损", "subsystem": "刀具系统", "check_type": "wear", "action": "刀具磨损更换"},
            "D": {"failure_mode_id": "cnc.guideway_lubrication", "name": "导轨润滑", "subsystem": "进给系统", "check_type": "lubrication", "action": "导轨润滑保养"},
            "E": {"failure_mode_id": "cnc.servo_alarm", "name": "伺服报警", "subsystem": "伺服系统", "check_type": "alarm", "action": "伺服报警复位"},
            "F": {"failure_mode_id": "cnc.positioning_accuracy", "name": "定位精度", "subsystem": "进给系统", "check_type": "accuracy", "action": "定位精度校准"},
            "G": {"failure_mode_id": "cnc.door_interlock", "name": "防护门联锁", "subsystem": "安全系统", "check_type": "interlock", "action": "防护门联锁测试"},
            "H": {"failure_mode_id": "cnc.program_transfer", "name": "程序传输", "subsystem": "数控系统", "check_type": "communication", "action": "程序传输复检"},
        },
    },
    "robot": {
        "workspace_id": "robot_demo",
        "class_id": "robot_group",
        "class_name": "机器人设备组",
        "label": "工业机器人",
        "english_label": "Robot",
        "asset_id": "ROBOT-01",
        "asset_name": "工业机器人 01",
        "alternate_asset_id": "ROBOT-02",
        "line_id": "LINE-ROBOT-01",
        "model": "RB-2000",
        "task_prefix": "robot",
        "check_prefix": "ROBOT",
        "graph_description": "Industrial robot failure mode graph",
        "audit_title": "客户审核 / 年度保养（工业机器人）",
        "claim_keywords": ["关节电流", "气路压力", "减速机温度"],
        "modes": {
            "A": {"failure_mode_id": "robot.joint_current", "name": "关节电流", "subsystem": "关节驱动", "check_type": "current", "action": "关节电流复检"},
            "B": {"failure_mode_id": "robot.air_pressure", "name": "气路压力", "subsystem": "气动系统", "check_type": "pressure", "action": "气路压力复检"},
            "C": {"failure_mode_id": "robot.gearbox_temperature", "name": "减速机温度", "subsystem": "减速机", "check_type": "temperature", "action": "减速机温度复检"},
            "D": {"failure_mode_id": "robot.vision_calibration", "name": "视觉标定", "subsystem": "视觉系统", "check_type": "calibration", "action": "视觉标定校准"},
            "E": {"failure_mode_id": "robot.gripper_state", "name": "夹具状态", "subsystem": "末端执行", "check_type": "clamp", "action": "夹具状态复检"},
            "F": {"failure_mode_id": "robot.end_effector_positioning", "name": "末端定位", "subsystem": "末端执行", "check_type": "positioning", "action": "末端定位校准", "prereq_roles": ["D", "E"]},
            "G": {"failure_mode_id": "robot.safety_light_curtain", "name": "安全光栅", "subsystem": "安全系统", "check_type": "light_curtain", "action": "安全光栅测试"},
            "H": {"failure_mode_id": "robot.emergency_stop_loop", "name": "急停回路", "subsystem": "安全系统", "check_type": "emergency_stop", "action": "急停回路测试", "prereq_roles": ["G"]},
        },
    },
    "compressor": {
        "workspace_id": "compressor_demo",
        "class_id": "compressor_group",
        "class_name": "空压机设备组",
        "label": "空压机",
        "english_label": "Compressor",
        "asset_id": "COMPRESSOR-01",
        "asset_name": "空压机 01",
        "alternate_asset_id": "COMPRESSOR-02",
        "line_id": "LINE-COMP-01",
        "model": "AC-160",
        "task_prefix": "compressor",
        "check_prefix": "COMP",
        "graph_description": "Air compressor failure mode graph",
        "audit_title": "客户审核 / 年度保养（空压机）",
        "claim_keywords": ["排气温度", "油压", "电机电流"],
        "modes": {
            "A": {"failure_mode_id": "compressor.exhaust_temperature", "name": "排气温度", "subsystem": "排气系统", "check_type": "temperature", "action": "排气温度复检"},
            "B": {"failure_mode_id": "compressor.oil_pressure", "name": "油压", "subsystem": "润滑系统", "check_type": "pressure", "action": "油压复检"},
            "C": {"failure_mode_id": "compressor.motor_current", "name": "电机电流", "subsystem": "电气驱动", "check_type": "current", "action": "电机电流复检"},
            "D": {"failure_mode_id": "compressor.vibration", "name": "振动", "subsystem": "机械系统", "check_type": "vibration", "action": "振动复检"},
            "E": {"failure_mode_id": "compressor.filter_pressure_diff", "name": "滤芯压差", "subsystem": "过滤系统", "check_type": "differential_pressure", "action": "滤芯更换"},
            "F": {"failure_mode_id": "compressor.leakage", "name": "泄漏", "subsystem": "密封系统", "check_type": "leak", "action": "泄漏排查"},
            "G": {"failure_mode_id": "compressor.cooling_water", "name": "冷却水", "subsystem": "冷却系统", "check_type": "cooling", "action": "冷却水复检"},
            "H": {"failure_mode_id": "compressor.air_tank_pressure", "name": "储气压力", "subsystem": "储气系统", "check_type": "pressure", "action": "储气压力复检"},
        },
    },
    "conveyor": {
        "workspace_id": "conveyor_demo",
        "class_id": "conveyor_group",
        "class_name": "输送线设备组",
        "label": "自动化输送线",
        "english_label": "Conveyor",
        "asset_id": "CONVEYOR-01",
        "asset_name": "自动化输送线 01",
        "alternate_asset_id": "CONVEYOR-02",
        "line_id": "LINE-CONV-01",
        "model": "CV-1200",
        "task_prefix": "conveyor",
        "check_prefix": "CONV",
        "graph_description": "Automated conveyor line failure mode graph",
        "audit_title": "客户审核 / 年度保养（自动化输送线）",
        "claim_keywords": ["皮带跑偏", "光电检测", "电机温度"],
        "modes": {
            "A": {"failure_mode_id": "conveyor.belt_deviation", "name": "皮带跑偏", "subsystem": "皮带系统", "check_type": "alignment", "action": "皮带跑偏调整"},
            "B": {"failure_mode_id": "conveyor.photoelectric_detection", "name": "光电检测", "subsystem": "检测系统", "check_type": "sensor", "action": "光电检测复检"},
            "C": {"failure_mode_id": "conveyor.motor_temperature", "name": "电机温度", "subsystem": "驱动系统", "check_type": "temperature", "action": "电机温度复检"},
            "D": {"failure_mode_id": "conveyor.bearing_vibration", "name": "轴承振动", "subsystem": "传动系统", "check_type": "vibration", "action": "轴承振动复检"},
            "E": {"failure_mode_id": "conveyor.material_blockage", "name": "物料堵塞", "subsystem": "物料输送", "check_type": "blockage", "action": "物料堵塞清理"},
            "F": {"failure_mode_id": "conveyor.tension", "name": "张紧", "subsystem": "皮带张紧", "check_type": "tension", "action": "皮带张紧调整"},
            "G": {"failure_mode_id": "conveyor.emergency_stop", "name": "急停", "subsystem": "安全系统", "check_type": "safety", "action": "急停测试"},
            "H": {"failure_mode_id": "conveyor.vfd_alarm", "name": "变频器报警", "subsystem": "电气驱动", "check_type": "drive_alarm", "action": "变频器报警复位"},
        },
    },
    "aoi": {
        "workspace_id": "aoi_demo",
        "class_id": "aoi_group",
        "class_name": "AOI 设备组",
        "label": "AOI 视觉检测",
        "english_label": "AOI",
        "asset_id": "AOI-01",
        "asset_name": "AOI 视觉检测 01",
        "alternate_asset_id": "AOI-02",
        "line_id": "LINE-AOI-01",
        "model": "AOI-X500",
        "task_prefix": "aoi",
        "check_prefix": "AOI",
        "graph_description": "AOI visual inspection failure mode graph",
        "audit_title": "客户审核 / 年度保养（AOI 视觉检测）",
        "claim_keywords": ["光源亮度", "相机焦距", "图像噪声"],
        "modes": {
            "A": {"failure_mode_id": "aoi.light_brightness", "name": "光源亮度", "subsystem": "光学系统", "check_type": "illumination", "action": "光源亮度校准"},
            "B": {"failure_mode_id": "aoi.camera_focus", "name": "相机焦距", "subsystem": "成像系统", "check_type": "focus", "action": "相机焦距调整"},
            "C": {"failure_mode_id": "aoi.image_noise", "name": "图像噪声", "subsystem": "图像处理", "check_type": "noise", "action": "图像噪声复检"},
            "D": {"failure_mode_id": "aoi.positioning_offset", "name": "定位偏移", "subsystem": "机械定位", "check_type": "alignment", "action": "定位偏移校准"},
            "E": {"failure_mode_id": "aoi.false_positive_rate", "name": "误报率", "subsystem": "检测算法", "check_type": "false_positive", "action": "误报率复检", "prereq_roles": ["B", "H"]},
            "F": {"failure_mode_id": "aoi.missed_detection_rate", "name": "漏检率", "subsystem": "检测算法", "check_type": "missed_detection", "action": "漏检率复检"},
            "G": {"failure_mode_id": "aoi.communication", "name": "通信", "subsystem": "通信系统", "check_type": "communication", "action": "通信复检"},
            "H": {"failure_mode_id": "aoi.lens_contamination", "name": "镜头污染", "subsystem": "光学系统", "check_type": "cleanliness", "action": "镜头清洁", "prereq_roles": []},
        },
    },
}


def device_specs(group: str) -> list[dict[str, Any]]:
    """Return the main device and two derived devices for one equipment group."""
    base = copy.deepcopy(GROUPS[group])
    label = base["label"]
    base.update(
        {
            "asset_type": group,
            "variant": 0,
            "seed_base": 1000,
            "health_delta": 0.0,
            "maintenance_offset": 0,
            "preferred_minutes": 30,
            "derived_from": None,
            "manifest_title": f"{label}设备健康分析工作空间（Demo）",
        }
    )
    asset_prefix = base["asset_id"].rsplit("-", 1)[0]
    result = [base]
    for variant in (1, 2):
        suffix = variant + 1
        derived = copy.deepcopy(base)
        alt_index = 3 if variant == 1 else 2
        derived.update(
            {
                "workspace_id": f"{base['workspace_id']}_{suffix:02d}",
                "asset_id": f"{asset_prefix}-{suffix:02d}",
                "asset_name": f"{label} {suffix:02d}",
                "task_prefix": f"{base['workspace_id']}_{suffix:02d}",
                "check_prefix": f"{base['check_prefix']}{suffix}",
                "line_id": f"{base['line_id'].rsplit('-', 1)[0]}-{suffix:02d}",
                "alternate_asset_id": f"{asset_prefix}-{alt_index:02d}",
                "audit_title": f"客户审核 / 年度保养（{label} {suffix:02d}）",
                "variant": variant,
                "seed_base": 1000 + variant * 1000,
                "health_delta": 0.02 if variant == 1 else -0.02,
                "maintenance_offset": -1 if variant == 1 else 1,
                "preferred_minutes": 25 if variant == 1 else 35,
                "derived_from": base["workspace_id"],
                "manifest_title": f"{label}设备健康分析工作空间（{label} {suffix:02d}）",
            }
        )
        result.append(derived)
    return result


def _shift_date(value: str, days: int) -> str:
    return (date.fromisoformat(value) + timedelta(days=days)).isoformat()


def modes_for(spec: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for role in ROLES:
        mode = spec["modes"][role]
        role_params = ROLE_PARAMS[role]
        prereq_roles = mode.get("prereq_roles", role_params["prereq_roles"])
        health = max(0.0, min(1.0, float(role_params["initial_health"]) + float(spec.get("health_delta", 0.0))))
        offset = int(spec.get("maintenance_offset", 0))
        dates = [_shift_date(value, offset) for value in role_params["maintenance_dates"]]
        result.append(
            {
                **mode,
                **role_params,
                "initial_health": round(health, 6),
                "maintenance_dates": dates,
                "role": role,
                "prereq_roles": prereq_roles,
                "prerequisites": [spec["modes"][prereq]["failure_mode_id"] for prereq in prereq_roles],
            }
        )
    return result


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_checks(spec: dict[str, Any], modes: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    rows: list[dict[str, Any]] = []
    by_mode: dict[str, list[str]] = {}
    number = 0
    for mode in modes:
        mode_id = mode["failure_mode_id"]
        by_mode[mode_id] = []
        for index in range(6):
            number += 1
            check_id = f"{spec['check_prefix']}-CHK-{number:03d}"
            by_mode[mode_id].append(check_id)
            rows.append(
                {
                    "check_id": check_id,
                    "failure_mode_id": mode_id,
                    "failure_mode_name": mode["name"],
                    "check_type": mode["check_type"],
                    "severity": ["low", "low", "medium", "medium", "high", "high"][index],
                    "max_score": 100,
                    "source": "synthetic_demo",
                }
            )
    return rows, by_mode


def build_logs(spec: dict[str, Any], modes: list[dict[str, Any]], checks_by_mode: dict[str, list[str]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    log_no = 0
    for mode_index, mode in enumerate(modes):
        mode_id = mode["failure_mode_id"]
        target = int(mode["target_pass"])
        outcomes = [True] * target + [False] * (12 - target)
        rng = random.Random(int(spec.get("seed_base", 1000)) + mode_index)
        rng.shuffle(outcomes)
        checks = checks_by_mode[mode_id]
        low, high = mode["duration"]
        for slot, (day, passed) in enumerate(zip(DATES, outcomes), 1):
            log_no += 1
            score = rng.randint(85, 100) if passed else rng.randint(20, 55)
            assert bool(passed) == (score >= PASS_RATIO * 100)
            rows.append(
                {
                    "inspection_id": f"CI{log_no:04d}",
                    "asset_id": spec["asset_id"],
                    "date": day,
                    "check_id": checks[(slot - 1) % len(checks)],
                    "failure_mode_id": mode_id,
                    "passed": bool(passed),
                    "score": score,
                    "max_score": 100,
                    "duration_sec": rng.randint(low, high),
                    "attempt": 1,
                    "shift": ["早班", "中班", "夜班"][(log_no - 1) % 3],
                    "work_order_id": f"WO-{day.replace('-', '')}-{log_no:03d}",
                    "source": "synthetic_demo",
                }
            )
    return rows


def build_maintenance(spec: dict[str, Any], modes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    number = 0
    for mode in modes:
        for day in mode["maintenance_dates"]:
            number += 1
            rows.append(
                {
                    "maintenance_id": f"CM{number:04d}",
                    "asset_id": spec["asset_id"],
                    "failure_mode_id": mode["failure_mode_id"],
                    "performed_date": day,
                    "action": mode["action"],
                    "work_order_id": f"WO-M-{number:04d}",
                    "duration_min": 25 + (number % 4) * 5,
                    "note": "synthetic maintenance record",
                }
            )
    return rows


def build_incoming_rows(spec: dict[str, Any], modes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """12 raw rows: 3 valid and 9 deliberately malformed rows."""

    def row(
        inspection_id: str,
        check_number: int,
        passed: Any = True,
        *,
        day: str = "2026-12-22",
        asset_id: str | None = None,
        mode_id: str | None = None,
        work_order_id: str | None = None,
        check_id: str | None = None,
    ) -> dict[str, Any]:
        mode = modes[(check_number - 1) // 6]
        check_id = check_id or f"{spec['check_prefix']}-CHK-{check_number:03d}"
        return {
            "inspection_id": inspection_id,
            "asset_id": asset_id or spec["asset_id"],
            "date": day,
            "check_id": check_id,
            "failure_mode_id": mode_id or mode["failure_mode_id"],
            "passed": passed,
            "score": 100 if passed is True else 40,
            "max_score": 100,
            "duration_sec": 60,
            "attempt": 1,
            "shift": "早班",
            "work_order_id": work_order_id or f"WO-{day.replace('-', '')}-{inspection_id[-2:]}",
            "source": "synthetic_demo",
        }

    rows: list[dict[str, Any]] = [row("LX001", 1, True, work_order_id="WO-20261222-01")]
    rows.append(row("LX002", 2, False, work_order_id="WO-20261222-02"))
    rows.append(row("LX003", 3, True, work_order_id="WO-20261222-01"))
    missing = row("LX004", 4, True, work_order_id="WO-20261222-04")
    del missing["passed"]
    rows.append(missing)
    rows.append(row("LX005", 5, True, asset_id=spec["alternate_asset_id"], work_order_id="WO-20261222-05"))
    rows.append(row("LX006", 6, True, day="2026-13-01", work_order_id="WO-20261222-06"))
    rows.append(row("LX007", 7, "yes", work_order_id="WO-20261222-07"))
    rows.append(row("LX008", 19, True, check_id=f"{spec['check_prefix']}-CHK-999", work_order_id="WO-20261222-08"))
    rows.append(row("LX009", 19, True, mode_id=f"{spec['asset_type']}.unknown", work_order_id="WO-20261222-09"))
    rows.append(row("LX010", 19, True, mode_id=modes[0]["failure_mode_id"], work_order_id="WO-20261222-10"))
    rows.append(row("LX011", 25, True, day="2026-12-29", work_order_id="WO-20261222-11"))
    rows.append(row("LX012", 31, False, work_order_id="WO-20261222-12"))
    return rows


def task_configs(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    prefix = spec["task_prefix"]
    keywords = spec["claim_keywords"]
    thresholds = {
        "min_checks_for_risk": MIN_CHECKS_FOR_RISK,
        "risk_threshold": RISK_THRESHOLD,
        "stable_threshold": STABLE_THRESHOLD,
    }
    return {
        "weekly_health_diagnosis": {
            "enabled": True,
            "task_id": f"{prefix}_001_weekly_health_diagnosis",
            "difficulty": "easy",
            "period": PERIOD,
            **thresholds,
        },
        "coverage_gap": {
            "enabled": True,
            "task_id": f"{prefix}_002_coverage_gap",
            "difficulty": "easy",
            "as_of": PERIOD["end"],
            "maintenance_window_days": MAINTENANCE_WINDOW_DAYS,
        },
        "daily_health_update": {
            "enabled": True,
            "task_id": f"{prefix}_003_daily_health_update",
            "difficulty": "medium",
            "start_date": PERIOD["start"],
            "end_date": PERIOD["end"],
            "health_update_rate": HEALTH_UPDATE_RATE,
        },
        "maintenance_plan": {
            "enabled": True,
            "task_id": f"{prefix}_004_maintenance_plan",
            "difficulty": "medium",
            "as_of": PERIOD["end"],
            "days": PLAN_DAYS,
            "maintenance_minutes_per_day": PLAN_MINUTES_PER_DAY,
            "min_coverage": PLAN_MIN_COVERAGE,
            "period": PERIOD,
            **thresholds,
        },
        "source_log_qc": {
            "enabled": True,
            "task_id": f"{prefix}_005_source_log_qc",
            "difficulty": "medium",
            "as_of": "2026-12-22",
            "input_file": "incoming/raw_logs_2026-12-22.jsonl",
            "expected_date": "2026-12-22",
        },
        "report_version": {
            "enabled": True,
            "task_id": f"{prefix}_006_report_version",
            "difficulty": "easy",
            "as_of": PERIOD["end"],
            "required_claim_keywords": keywords,
        },
        "audit_countdown": {
            "enabled": True,
            "task_id": f"{prefix}_007_audit_countdown",
            "difficulty": "easy",
            "as_of": PERIOD["end"],
        },
        "manager_summary": {
            "enabled": True,
            "task_id": f"{prefix}_008_manager_summary",
            "difficulty": "medium",
            "as_of": PERIOD["end"],
            "period": PERIOD,
            "maintenance_window_days": MAINTENANCE_WINDOW_DAYS,
            **thresholds,
        },
        "maintenance_time_audit": {
            "enabled": True,
            "task_id": f"{prefix}_009_maintenance_time_audit",
            "difficulty": "medium",
            "period": PERIOD,
            "slow_avg_duration_sec": SLOW_AVG_DURATION_SEC,
            **thresholds,
        },
        "report_fact_check": {
            "enabled": True,
            "task_id": f"{prefix}_010_report_fact_check",
            "difficulty": "hard",
            "as_of": PERIOD["end"],
            "period": PERIOD,
            "maintenance_window_days": MAINTENANCE_WINDOW_DAYS,
            "required_claim_keywords": keywords,
            **thresholds,
        },
        "quality_goal_gap": {
            "enabled": True,
            "task_id": f"{prefix}_011_quality_goal_gap",
            "difficulty": "medium",
            "as_of": PERIOD["end"],
            "period": PERIOD,
            "target_mode_pass_rate": TARGET_MODE_PASS_RATE,
            "target_overall_pass_rate": TARGET_OVERALL_PASS_RATE,
            "focus_mode_count": FOCUS_MODE_COUNT,
            **thresholds,
        },
        "remediation_path": {
            "enabled": True,
            "task_id": f"{prefix}_012_remediation_path",
            "difficulty": "hard",
            "as_of": PERIOD["end"],
            "period": PERIOD,
            "health_threshold": HEALTH_THRESHOLD,
            **thresholds,
        },
    }


def register_groups(groups: tuple[str, ...]) -> None:
    path = ROOT / "workspaces" / "registry.json"
    registry: dict[str, Any] = {}
    if path.is_file():
        registry = json.loads(path.read_text(encoding="utf-8"))
    registry["description"] = "PlantTrace equipment group / asset / workspace registry."
    registry["default_workspace"] = "cnc_demo"
    classes = registry.setdefault("classes", [])
    workspaces = registry.setdefault("workspaces", {})

    for group in groups:
        specs = device_specs(group)
        base = specs[0]
        class_entry = {
            "class_id": base["class_id"],
            "name": base["class_name"],
            "asset_type": group,
            "assets": [
                {
                    "asset_id": spec["asset_id"],
                    "asset_name": spec["asset_name"],
                    "workspace_id": spec["workspace_id"],
                }
                for spec in specs
            ],
        }
        for index, existing in enumerate(classes):
            if existing.get("class_id") == base["class_id"]:
                classes[index] = class_entry
                break
        else:
            classes.append(class_entry)

        for spec in specs:
            workspace_id = spec["workspace_id"]
            if workspace_id == "cnc_demo":
                tasks_dir, reference_dir = "tasks", "reference"
            else:
                tasks_dir = f"workspaces/{workspace_id}/tasks"
                reference_dir = f"workspaces/{workspace_id}/reference"
            entry = {
                "manifest": f"workspaces/{workspace_id}/workspace_manifest.json",
                "tasks_dir": tasks_dir,
                "reference_dir": reference_dir,
                "template": spec.get("variant", 0) == 0,
                "protected": True,
                "origin": "builtin" if spec.get("variant", 0) == 0 else "derived",
            }
            if spec.get("derived_from"):
                entry["derived_from"] = spec["derived_from"]
            workspaces[workspace_id] = entry
    write_json(path, registry)


def build_device(spec: dict[str, Any]) -> dict[str, Any]:
    group = spec["asset_type"]
    variant = int(spec.get("variant", 0))
    workspace_id = spec["workspace_id"]
    workspace_dir = ROOT / "workspaces" / workspace_id
    snapshot = workspace_dir / "snapshot"
    if workspace_id == "cnc_demo":
        tasks_dir, reference_dir = ROOT / "tasks", ROOT / "reference"
    else:
        tasks_dir = workspace_dir / "tasks"
        reference_dir = workspace_dir / "reference"
    if snapshot.exists():
        shutil.rmtree(snapshot)
    for path in (tasks_dir, reference_dir):
        if path.exists():
            shutil.rmtree(path)
    for path in (snapshot, tasks_dir, reference_dir):
        path.mkdir(parents=True, exist_ok=True)
    for sub in ("logs", "inspection_standard", "reports", "calendar", "incoming"):
        (snapshot / sub).mkdir(parents=True, exist_ok=True)

    modes = modes_for(spec)
    assert abs(sum(mode["criticality"] for mode in modes) - 1.0) < 1e-9
    checks, checks_by_mode = build_checks(spec, modes)
    logs = build_logs(spec, modes, checks_by_mode)
    maintenance = build_maintenance(spec, modes)
    incoming = build_incoming_rows(spec, modes)

    graph = {
        "version": "1.0.0",
        "asset_type": group,
        "description": spec["graph_description"],
        "nodes": [
            {
                "failure_mode_id": mode["failure_mode_id"],
                "name": mode["name"],
                "subsystem": mode["subsystem"],
                "criticality": mode["criticality"],
                "prerequisites": mode["prerequisites"],
                "check_type": mode["check_type"],
            }
            for mode in modes
        ],
        "edges": [
            {
                "from": prerequisite,
                "to": mode["failure_mode_id"],
                "relation": "prerequisite",
            }
            for mode in modes
            for prerequisite in mode["prerequisites"]
        ],
    }
    write_json(snapshot / "failure_mode_graph.json", graph)
    write_csv(
        snapshot / "check_items.csv",
        ["check_id", "failure_mode_id", "failure_mode_name", "check_type", "severity", "max_score", "source"],
        checks,
    )
    for day in sorted({row["date"] for row in logs}):
        with (snapshot / "logs" / f"{day}.jsonl").open("w", encoding="utf-8") as handle:
            for row in logs:
                if row["date"] == day:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    with (snapshot / "incoming" / "raw_logs_2026-12-22.jsonl").open("w", encoding="utf-8") as handle:
        for row in incoming:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    write_csv(
        snapshot / "maintenance_history.csv",
        ["maintenance_id", "asset_id", "failure_mode_id", "performed_date", "action", "work_order_id", "duration_min", "note"],
        maintenance,
    )

    profile = {
        "asset_id": spec["asset_id"],
        "asset_name": spec["asset_name"],
        "asset_type": group,
        "line_id": spec["line_id"],
        "model": spec["model"],
        "audit_title": spec["audit_title"],
        "last_updated": PERIOD["end"],
        "preferred_maintenance_minutes_per_day": spec.get("preferred_minutes", 30),
        "health_index": {mode["failure_mode_id"]: mode["initial_health"] for mode in modes},
        "history": [],
        "notes": f"Synthetic {spec['english_label']} equipment profile; no real production or employee data.",
    }
    write_json(snapshot / "asset_profile.json", profile)

    standard_lines = [
        f"# {spec['label']}点检标准（Demo）",
        "",
        f"适用设备：{spec['asset_id']}，{spec['asset_name']}，型号 {spec['model']}；下次审核/保养：{AUDIT_DATE}。",
        "",
        "| failure_mode_id | 故障模式 | 子系统 | 关键度 | 点检要求 |",
        "|---|---|---|---:|---|",
    ]
    for mode in modes:
        standard_lines.append(
            f"| {mode['failure_mode_id']} | {mode['name']} | {mode['subsystem']} | {mode['criticality']:.2f} | "
            "按点检项清单执行并通过传感器/人工复核 |"
        )
    standard_lines += [
        "",
        "说明：保养覆盖以 maintenance_history.csv 的 performed_date 为准；未覆盖故障模式按维护窗口规则识别。",
    ]
    write_text(snapshot / "inspection_standard" / f"{group}_inspection_standard.md", "\n".join(standard_lines) + "\n")

    if spec.get("old_report_claims"):
        old_claims = spec["old_report_claims"]
        latest_claims = spec["latest_report_claims"]
    else:
        names = {role: spec["modes"][role]["name"] for role in ("A", "B", "C", "D")}
        old_claims = [
            "本周整体点检通过率约 68%。",
            f"重点关注：{names['A']}、{names['B']}。",
            f"建议：安排{names['A']}与{names['B']}专项点检。",
        ]
        latest_claims = [
            f"{names['A']}与{names['B']}仍是高风险故障模式。",
            f"{names['C']}近期点检通过率偏低，需安排复检。",
            f"{names['D']}已按计划完成保养，风险有所缓解。",
        ]
    write_text(
        snapshot / "reports" / "weekly_equipment_report_2026-12-07.md",
        f"# 第 49 周 {spec['label']}设备周报（历史版本）\n\n"
        + "".join(f"- {claim}\n" for claim in old_claims)
        + "\n> 这是 2026-12-07 生成的旧报告，仅作为历史记录保留。\n",
    )
    write_text(
        snapshot / "reports" / "weekly_equipment_report_2026-12-14.md",
        f"# 第 50 周 {spec['label']}设备周报（最新历史版本）\n\n"
        + "".join(f"- {claim}\n" for claim in latest_claims)
        + "\n> 这是 2026-12-14 生成的报告，不包含 12-15 至 12-21 的数据；不能直接当作本周期结论。\n",
    )
    write_text(
        snapshot / "calendar" / "maintenance_calendar.md",
        "# 审核/保养日历（Demo）\n\n"
        f"- {AUDIT_DATE}：{spec['audit_title']}。\n"
        "- 2026-12-22 至 2027-01-14：审核前保养窗口。\n"
        "- 建议每日保养/复检时间：30 分钟。\n",
    )
    write_text(
        snapshot / "README.md",
        f"# {spec['english_label']} Equipment Health Workspace（Agent 可见）\n\n"
        f"本目录是一个合成的 {spec['label']} 设备健康与质量工作空间，用于 PlantTrace。\n\n"
        "- `failure_mode_graph.json`：故障模式、子系统、关键度、前置关系与点检类型。\n"
        "- `inspection_standard/*.md`：点检标准与故障模式清单。\n"
        "- `check_items.csv`：48 个点检项元数据。\n"
        "- `logs/YYYY-MM-DD.jsonl`：每日点检日志。\n"
        "- `maintenance_history.csv`：历史保养/复检记录。\n"
        "- `asset_profile.json`：设备初始画像与健康指数。\n"
        "- `reports/`：历史设备周报（旧版本，注意日期）。\n"
        "- `calendar/maintenance_calendar.md`：审核/保养时间安排。\n"
        "- `incoming/raw_logs_2026-12-22.jsonl`：待质检的新原始日志（含异常样本）。\n\n"
        "任务说明在工作空间对应 tasks/ 中，不随 Agent 工作空间重置。\n\n"
        "数据全部为合成数据，仅用于演示；不含真实企业、员工或生产数据。\n",
    )

    write_json(
        workspace_dir / "provenance.json",
        {
            "workspace_id": workspace_id,
            "version": GENERATOR_VERSION,
            "synthetic": True,
            "license": "CC0-1.0",
            "sources": [
                {
                    "name": f"synthetic {spec['english_label']} equipment health demo data",
                    "license": "CC0-1.0",
                    "note": "All assets, failure modes, check items, logs, maintenance records and reports are generated.",
                }
            ],
            "generation": {
                "generator": "tools/build_plant_demo.py",
                "method": "deterministic standard-library generator",
                "seed": f"{spec.get('seed_base', 1000)}-{int(spec.get('seed_base', 1000)) + 7}",
            },
            "privacy": "No real enterprise, employee, or production data; no PII.",
            "disclaimer": "Synthetic demonstration data only; not real production equipment records and no factory integration.",
            **(
                {
                    "derived_from": spec["derived_from"],
                    "derivation": {
                        "variant": variant,
                        "method": "same failure-mode design; independent RNG seed, maintenance-date shift, adjusted initial health baselines and preferred maintenance minutes",
                    },
                }
                if variant
                else {}
            ),
        },
    )

    manifest = {
        "manifest_version": "1.0",
        "workspace_id": workspace_id,
        "version": "1.0.0",
        "title": spec["manifest_title"],
        "asset_type": group,
        "asset_type_label": spec["label"],
        "asset_id": spec["asset_id"],
        "asset_name": spec["asset_name"],
        "snapshot": f"workspaces/{workspace_id}/snapshot",
        "provenance": f"workspaces/{workspace_id}/provenance.json",
        "license": "CC0-1.0",
        "source": {
            "type": "synthetic",
            "license": "CC0-1.0",
            "provenance": f"workspaces/{workspace_id}/provenance.json",
        },
        "paths": {
            "failure_mode_graph": "failure_mode_graph.json",
            "check_items": "check_items.csv",
            "logs_dir": "logs",
            "maintenance_history": "maintenance_history.csv",
            "asset_profile": "asset_profile.json",
            "inspection_standard": f"inspection_standard/{group}_inspection_standard.md",
            "reports_dir": "reports",
            "calendar": "calendar/maintenance_calendar.md",
            "incoming_logs": "incoming/raw_logs_2026-12-22.jsonl",
        },
        "tasks": task_configs(spec),
    }
    write_json(workspace_dir / "workspace_manifest.json", manifest)

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from planttrace.builder import build_from_manifest

    result = build_from_manifest(
        workspace_dir / "workspace_manifest.json",
        tasks_dir=tasks_dir,
        reference_dir=reference_dir,
    )
    print(f"Built PlantTrace {group} workspace {workspace_id}:" + (f" [derived variant {variant}]" if variant else ""))
    print(f"  workspace dir: {workspace_dir}")
    print(f"  tasks/reference: {len(result['tasks'])} tasks")
    print(f"  failure modes: {len(modes)}; checks: {len(checks)}; logs: {len(logs)}; maintenance: {len(maintenance)}; incoming: {len(incoming)}")
    return {"group": group, "variant": variant, "workspace_id": workspace_id, "tasks": len(result["tasks"]), "modes": len(modes), "checks": len(checks), "logs": len(logs), "maintenance": len(maintenance), "incoming": len(incoming)}


def build(groups: tuple[str, ...]) -> None:
    summaries: list[dict[str, Any]] = []
    for group in groups:
        for spec in device_specs(group):
            summaries.append(build_device(spec))
    register_groups(groups)
    print(f"Built {len(summaries)} PlantTrace equipment workspaces across {len(groups)} group(s): {', '.join(groups)}")
    total_tasks = sum(item["tasks"] for item in summaries)
    print(f"  total tasks: {total_tasks}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build synthetic PlantTrace equipment-health workspaces")
    parser.add_argument(
        "groups",
        nargs="*",
        default=None,
        help="Equipment groups to build; default all five (cnc, robot, compressor, conveyor, aoi)",
    )
    args = parser.parse_args()
    requested = args.groups or list(ALL_GROUPS)
    unknown = [group for group in requested if group not in GROUPS]
    if unknown:
        raise SystemExit(f"unknown equipment group(s): {', '.join(unknown)}; choose from {', '.join(ALL_GROUPS)}")
    groups = tuple(requested)
    build(groups)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
