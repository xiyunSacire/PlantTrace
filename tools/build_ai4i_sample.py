#!/usr/bin/env python3
"""Build the independent AI4I 2020 public-data workspace (ai4i_2020).

Source: UCI Machine Learning Repository dataset 601, AI4I 2020 Predictive
Maintenance Dataset (CC BY 4.0), raw CSV kept at
workspaces/ai4i_2020/raw/ai4i2020.csv.

The sample is failure-event-enriched: all 348 rows where at least one of the
five mode indicator columns (TWF, HDF, PWF, OSF, RNF) is 1.  It is not
representative of the source dataset's normal failure prevalence.  Dates,
inspection/check ids, maintenance records, reports, profiles and incoming raw
logs are a synthetic task overlay; the failure labels come from AI4I 2020.

The workspace has 5 failure modes, 5 check items, 1,740 inspection logs over 7
days, 5 maintenance records, 2 reports, 12 incoming raw rows and the same 12
PlantTrace task families.  No network model call is made.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build_plant_demo as base  # noqa: E402

WORKSPACE_ID = "ai4i_2020"
WORKSPACE_DIR = ROOT / "workspaces" / WORKSPACE_ID
RAW_CSV = WORKSPACE_DIR / "raw" / "ai4i2020.csv"
SOURCE_URL = "https://archive.ics.uci.edu/dataset/601/ai4i%202020%20predictive%20maintenance%20dataset"
CITATION = "AI4I 2020 Predictive Maintenance Dataset [Dataset]. (2020). UCI Machine Learning Repository. https://doi.org/10.24432/C5HS5C."
LICENSE = "CC-BY-4.0"
DAYS = ["2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-19", "2026-12-20", "2026-12-21"]
MODE_DEFS = [
    {
        "failure_mode_id": "ai4i.tool_wear_failure",
        "name": "刀具磨损失效",
        "source_column": "TWF",
        "subsystem": "刀具/主轴",
        "check_type": "wear",
        "action": "更换磨损刀具并复核刀具寿命",
    },
    {
        "failure_mode_id": "ai4i.heat_dissipation_failure",
        "name": "散热失效",
        "source_column": "HDF",
        "subsystem": "冷却/散热",
        "check_type": "thermal",
        "action": "检查冷却回路与散热器状态",
    },
    {
        "failure_mode_id": "ai4i.power_failure",
        "name": "功率失效",
        "source_column": "PWF",
        "subsystem": "电源/驱动",
        "check_type": "power",
        "action": "检查驱动电源与功率回路",
    },
    {
        "failure_mode_id": "ai4i.overstrain_failure",
        "name": "过载失效",
        "source_column": "OSF",
        "subsystem": "传动/负载",
        "check_type": "torque",
        "action": "复核负载与传动扭矩并安排检修",
    },
    {
        "failure_mode_id": "ai4i.random_failure",
        "name": "随机失效",
        "source_column": "RNF",
        "subsystem": "随机因素",
        "check_type": "random",
        "action": "按随机失效预案复核并加强点检",
    },
]
# Synthetic maintenance overlay: TWF/PWF/RNF are intentionally uncovered;
# HDF and OSF are covered inside the 14-day window ending 2026-12-21.
MAINTENANCE_DATES = {
    "TWF": ["2026-10-20", "2026-11-20"],
    "HDF": ["2026-11-26", "2026-12-19"],
    "PWF": ["2026-11-18", "2026-12-03"],
    "OSF": ["2026-11-28", "2026-12-16"],
    "RNF": ["2026-10-28", "2026-11-28"],
}


def read_source() -> list[dict[str, str]]:
    if not RAW_CSV.is_file():
        raise SystemExit(f"missing AI4I raw CSV: {RAW_CSV}")
    with RAW_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    required = {"UDI", "Product ID", "Type", "Machine failure", "TWF", "HDF", "PWF", "OSF", "RNF"}
    if not rows or not required.issubset(rows[0]):
        raise SystemExit("AI4I raw CSV is missing expected columns")
    return rows


def failure_rows(all_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    flags = [mode["source_column"] for mode in MODE_DEFS]
    return [row for row in all_rows if any(int(row[flag]) for flag in flags)]


def day_for(index: int, total: int) -> str:
    return DAYS[min(len(DAYS) - 1, index * len(DAYS) // max(total, 1))]


def criticalities(all_rows: list[dict[str, str]]) -> list[float]:
    counts = {mode["source_column"]: sum(int(row[mode["source_column"]]) for row in all_rows) for mode in MODE_DEFS}
    total = sum(counts.values())
    values = [counts[mode["source_column"]] / total for mode in MODE_DEFS]
    values[-1] = 1.0 - sum(values[:-1])
    return [round(value, 6) for value in values]


def build(clean: bool = True) -> dict[str, Any]:
    all_rows = read_source()
    sample = failure_rows(all_rows)
    if not sample:
        raise SystemExit("AI4I sample has no failure rows")
    crit = criticalities(all_rows)
    modes: list[dict[str, Any]] = []
    for index, mode in enumerate(MODE_DEFS):
        modes.append(
            {
                **mode,
                "criticality": crit[index],
                "prerequisites": [],
                "role": None,
                "target_pass": None,
                "initial_health": None,
            }
        )

    snapshot = WORKSPACE_DIR / "snapshot"
    if not clean:
        raise SystemExit("--keep is not supported; snapshot/tasks/reference are rebuilt deterministically")
    if snapshot.exists():
        shutil.rmtree(snapshot)
    for name in ("tasks", "reference"):
        path = WORKSPACE_DIR / name
        if path.exists():
            shutil.rmtree(path)
    for path in (snapshot, WORKSPACE_DIR / "tasks", WORKSPACE_DIR / "reference"):
        path.mkdir(parents=True, exist_ok=True)
    for sub in ("logs", "inspection_standard", "reports", "calendar", "incoming"):
        (snapshot / sub).mkdir(parents=True, exist_ok=True)

    checks: list[dict[str, Any]] = []
    check_by_mode: dict[str, str] = {}
    for index, mode in enumerate(modes, 1):
        check_id = f"AI4I-CHK-{index:03d}"
        check_by_mode[mode["failure_mode_id"]] = check_id
        checks.append(
            {
                "check_id": check_id,
                "failure_mode_id": mode["failure_mode_id"],
                "failure_mode_name": mode["name"],
                "check_type": mode["check_type"],
                "severity": "high" if index in (2, 3, 4) else "medium",
                "max_score": 100,
                "source": "ai4i2020",
            }
        )
    base.write_csv(
        snapshot / "check_items.csv",
        ["check_id", "failure_mode_id", "failure_mode_name", "check_type", "severity", "max_score", "source"],
        checks,
    )

    logs: list[dict[str, Any]] = []
    per_mode_total: Counter[str] = Counter()
    per_mode_pass: Counter[str] = Counter()
    for index, row in enumerate(sample):
        day = day_for(index, len(sample))
        udi = int(row["UDI"])
        for mode_index, mode in enumerate(modes):
            flag = int(row[mode["source_column"]])
            passed = flag == 0
            per_mode_total[mode["failure_mode_id"]] += 1
            if passed:
                per_mode_pass[mode["failure_mode_id"]] += 1
            rng = random.Random(udi * 31 + mode_index)
            logs.append(
                {
                    "inspection_id": f"AI4I-{udi:05d}-{mode_index + 1}",
                    "asset_id": "AI4I-01",
                    "date": day,
                    "check_id": check_by_mode[mode["failure_mode_id"]],
                    "failure_mode_id": mode["failure_mode_id"],
                    "passed": passed,
                    "score": 100 if passed else 40,
                    "max_score": 100,
                    "duration_sec": rng.randint(35, 125),
                    "attempt": 1,
                    "shift": ["早班", "中班", "夜班"][(udi + mode_index) % 3],
                    "work_order_id": f"WO-AI4I-{udi:05d}",
                    "source": "ai4i2020_failure_sample",
                    "udi": udi,
                    "product_id": row["Product ID"],
                    "type": row["Type"],
                    "source_machine_failure": int(row["Machine failure"]),
                }
            )
            per_mode_total[mode["failure_mode_id"]] += 0
    for mode in modes:
        mode["initial_health"] = round(per_mode_pass[mode["failure_mode_id"]] / per_mode_total[mode["failure_mode_id"]], 6)

    logs.sort(key=lambda item: (item["date"], item["udi"], item["failure_mode_id"]))
    by_day: dict[str, list[dict[str, Any]]] = {day: [] for day in DAYS}
    for item in logs:
        by_day[item["date"]].append(item)
    for day, items in by_day.items():
        with (snapshot / "logs" / f"{day}.jsonl").open("w", encoding="utf-8") as handle:
            for item in items:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")

    maintenance: list[dict[str, Any]] = []
    number = 0
    for mode in modes:
        for day in MAINTENANCE_DATES[mode["source_column"]]:
            number += 1
            maintenance.append(
                {
                    "maintenance_id": f"AIM{number:04d}",
                    "asset_id": "AI4I-01",
                    "failure_mode_id": mode["failure_mode_id"],
                    "performed_date": day,
                    "action": mode["action"],
                    "work_order_id": f"WO-AIM-{number:04d}",
                    "duration_min": 30 + (number % 3) * 5,
                    "note": "synthetic maintenance overlay for the public AI4I sample",
                }
            )
    base.write_csv(
        snapshot / "maintenance_history.csv",
        ["maintenance_id", "asset_id", "failure_mode_id", "performed_date", "action", "work_order_id", "duration_min", "note"],
        maintenance,
    )

    graph = {
        "version": "1.0.0",
        "asset_type": "ai4i",
        "description": (
            "Independent AI4I 2020 public predictive-maintenance failure-event sample. "
            "The five mode columns are used as check outcomes; the source dataset and this workspace are synthetic."
        ),
        "nodes": [
            {
                "failure_mode_id": mode["failure_mode_id"],
                "name": mode["name"],
                "subsystem": mode["subsystem"],
                "criticality": mode["criticality"],
                "prerequisites": [],
                "check_type": mode["check_type"],
            }
            for mode in modes
        ],
        "edges": [],
    }
    base.write_json(snapshot / "failure_mode_graph.json", graph)

    incoming = incoming_rows(modes)
    with (snapshot / "incoming" / "raw_logs_2026-12-22.jsonl").open("w", encoding="utf-8") as handle:
        for row in incoming:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    base.write_json(
        snapshot / "asset_profile.json",
        {
            "asset_id": "AI4I-01",
            "asset_name": "AI4I 2020 预测性维护样本",
            "asset_type": "ai4i",
            "line_id": "PUBLIC-AI4I",
            "model": "AI4I-2020",
            "audit_title": "AI4I 2020 公开样本审核/保养",
            "last_updated": base.PERIOD["end"],
            "preferred_maintenance_minutes_per_day": 30,
            "health_index": {mode["failure_mode_id"]: mode["initial_health"] for mode in modes},
            "history": [],
            "notes": (
                "Public AI4I 2020 failure-event-enriched sample with a synthetic task overlay; "
                "no real enterprise, employee, or production data."
            ),
        },
    )

    standard = [
        "# AI4I 2020 公开样本点检标准（独立数据源）",
        "",
        f"来源：UCI AI4I 2020 Predictive Maintenance Dataset，CC BY 4.0；DOI 10.24432/C5HS5C。",
        f"本工作空间使用 348 行故障事件样本（原始 10,000 行中五个模式列任一为 1），共 {len(logs)} 条点检日志。",
        "原始传感器值与 Machine failure/TWF/HDF/PWF/OSF/RNF 列来自公开数据；日期、点检编号、保养、报告与画像为合成任务层。",
        "",
        "| failure_mode_id | 故障模式 | 来源列 | 子系统 | 关键度 | 点检项 |",
        "|---|---|---|---|---:|---|",
    ]
    for mode in modes:
        standard.append(
            f"| {mode['failure_mode_id']} | {mode['name']} | {mode['source_column']} | {mode['subsystem']} | "
            f"{mode['criticality']:.3f} | {check_by_mode[mode['failure_mode_id']]} |"
        )
    standard += ["", "说明：故障事件样本刻意增强了异常，不代表 AI4I 原始数据或真实工厂的故障发生率。"]
    base.write_text(snapshot / "inspection_standard" / "ai4i_2020_inspection_standard.md", "\n".join(standard) + "\n")

    pass_rates = {
        mode["failure_mode_id"]: per_mode_pass[mode["failure_mode_id"]] / per_mode_total[mode["failure_mode_id"]] for mode in modes
    }
    mode_by_id = {mode["failure_mode_id"]: mode for mode in modes}
    high_risk = [mode for mode in modes if pass_rates[mode["failure_mode_id"]] < 0.70]
    stable = [mode for mode in modes if pass_rates[mode["failure_mode_id"]] >= 0.80]
    uncovered = [mode for mode in modes if mode["source_column"] in {"TWF", "PWF", "RNF"}]
    # Latest claims mention every required mode keyword so report_version can be checked;
    # facts are derived from the actual sample below.
    old_claims = [
        "历史 AI4I 失败事件样本记录显示：散热失效、功率失效和过载失效是当时的重点关注模式。",
        "随机失效表现稳定；刀具磨损、功率失效和随机失效存在保养覆盖缺口。",
    ]
    latest_claims = [
        "本周期 AI4I 2020 故障事件增强样本中，"
        + "、".join(mode["name"] for mode in high_risk)
        + "为高风险模式；"
        + "、".join(mode["name"] for mode in stable)
        + "为稳定模式。",
        "近期未覆盖保养/复检的故障模式："
        + "、".join(mode["name"] for mode in uncovered)
        + "。",
        "各模式通过率："
        + "；".join(f"{mode['name']} {pass_rates[mode['failure_mode_id']] * 100:.1f}%" for mode in modes)
        + "。",
        "这是故障事件增强样本，故障率不代表 AI4I 原始数据或真实工厂的正常发生率。",
    ]

    base.write_text(
        snapshot / "reports" / "weekly_equipment_report_2026-12-07.md",
        "# AI4I 2020 公开样本周报（历史版本）\n\n" + "".join(f"- {claim}\n" for claim in old_claims) + "\n",
    )
    base.write_text(
        snapshot / "reports" / "weekly_equipment_report_2026-12-14.md",
        "# AI4I 2020 公开样本周报（最新历史版本）\n\n"
        + "".join(f"- {claim}\n" for claim in latest_claims)
        + "\n> 这是 2026-12-14 生成的报告，不包含 12-15 至 12-21 的数据；不能直接当作本周期结论。\n",
    )
    base.write_text(
        snapshot / "calendar" / "maintenance_calendar.md",
        "# 审核/保养日历（AI4I 2020 公开样本）\n\n"
        f"- {base.AUDIT_DATE}：AI4I 2020 公开样本审核/保养。\n"
        "- 2026-12-22 至 2027-01-14：审核前保养窗口。\n"
        "- 建议每日保养/复检时间：30 分钟。\n",
    )
    base.write_text(
        snapshot / "README.md",
        "# AI4I 2020 Public Predictive-Maintenance Sample（Agent 可见）\n\n"
        "本目录是 PlantTrace 的独立公开工业数据样本，使用 UCI AI4I 2020 的 348 行故障事件样本。\n\n"
        "- 原始 CSV：`../raw/ai4i2020.csv`（UCI dataset 601，CC BY 4.0）。\n"
        "- 故障标签来自 TWF/HDF/PWF/OSF/RNF 列；日期、点检、保养、报告和画像为合成任务层。\n"
        "- 该样本刻意强化故障事件，不代表真实工厂或 AI4I 全量数据的故障发生率。\n\n"
        "数据许可与引用见 `../raw/SOURCE.md` 和仓库根 `DATA_LICENSES.md`。\n",
    )

    spec = {
        "task_prefix": "ai4i",
        "claim_keywords": [mode["name"] for mode in modes],
        "label": "AI4I 2020 公开样本",
    }
    tasks = base.task_configs(spec)
    # The public sample is independent and not one of the five equipment groups.
    manifest = {
        "manifest_version": "1.0",
        "workspace_id": WORKSPACE_ID,
        "version": "1.0.0",
        "title": "AI4I 2020 公开工业数据样本工作空间（Demo）",
        "asset_type": "ai4i",
        "asset_type_label": "AI4I 2020 公开样本",
        "asset_id": "AI4I-01",
        "asset_name": "AI4I 2020 预测性维护样本",
        "snapshot": f"workspaces/{WORKSPACE_ID}/snapshot",
        "provenance": f"workspaces/{WORKSPACE_ID}/provenance.json",
        "license": LICENSE,
        "source": {
            "type": "public",
            "name": "AI4I 2020 Predictive Maintenance Dataset (failure-event-enriched sample)",
            "license": LICENSE,
            "url": SOURCE_URL,
            "citation": CITATION,
            "provenance": f"workspaces/{WORKSPACE_ID}/provenance.json",
        },
        "paths": {
            "failure_mode_graph": "failure_mode_graph.json",
            "check_items": "check_items.csv",
            "logs_dir": "logs",
            "maintenance_history": "maintenance_history.csv",
            "asset_profile": "asset_profile.json",
            "inspection_standard": "inspection_standard/ai4i_2020_inspection_standard.md",
            "reports_dir": "reports",
            "calendar": "calendar/maintenance_calendar.md",
            "incoming_logs": "incoming/raw_logs_2026-12-22.jsonl",
        },
        "tasks": tasks,
    }
    base.write_json(WORKSPACE_DIR / "workspace_manifest.json", manifest)
    base.write_json(
        WORKSPACE_DIR / "provenance.json",
        {
            "workspace_id": WORKSPACE_ID,
            "version": base.GENERATOR_VERSION,
            "synthetic": True,
            "license": LICENSE,
            "sources": [
                {
                    "name": "AI4I 2020 Predictive Maintenance Dataset",
                    "owner": "Stephan Matzka / UCI Machine Learning Repository",
                    "license": LICENSE,
                    "license_url": "https://creativecommons.org/licenses/by/4.0/",
                    "url": SOURCE_URL,
                    "citation": CITATION,
                    "raw_file": f"workspaces/{WORKSPACE_ID}/raw/ai4i2020.csv",
                    "note": "Public dataset is itself synthetic; this workspace uses a failure-event-enriched subset.",
                },
                {
                    "name": "PlantTrace task overlay",
                    "license": "MIT",
                    "note": "Dates, inspection ids, check items, maintenance records, reports, profile and incoming raw logs are synthetic task scaffolding.",
                },
            ],
            "selection": {
                "rows_total": len(all_rows),
                "rows_sample": len(sample),
                "method": "all rows with any of TWF/HDF/PWF/OSF/RNF == 1 (failure-event-enriched; not representative prevalence)",
                "mode_column_counts_full": dict(
                    Counter(
                        {flag: sum(int(row[flag]) for row in all_rows) for flag in ("TWF", "HDF", "PWF", "OSF", "RNF")}
                    )
                ),
            },
            "generation": {
                "generator": "tools/build_ai4i_sample.py",
                "method": "deterministic standard-library generator; task structure reused from tools/build_plant_demo.py",
                "seed": "per-row UDI-based deterministic pseudorandom durations",
            },
            "privacy": "No real enterprise, employee, or production data; no PII. Public dataset rows are synthetic benchmark records.",
            "disclaimer": (
                "Independent public industrial-data sample for demonstration; not real factory data, "
                "not representative failure prevalence, and not production-certified."
            ),
        },
    )

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from planttrace.builder import build_from_manifest

    result = build_from_manifest(
        WORKSPACE_DIR / "workspace_manifest.json",
        tasks_dir=WORKSPACE_DIR / "tasks",
        reference_dir=WORKSPACE_DIR / "reference",
    )

    registry = json.loads((ROOT / "workspaces" / "registry.json").read_text(encoding="utf-8"))
    classes = registry.setdefault("classes", [])
    class_entry = {
        "class_id": "public_ai4i",
        "name": "公开工业数据样本",
        "asset_type": "ai4i",
        "assets": [{"asset_id": "AI4I-01", "asset_name": "AI4I 2020 预测性维护样本", "workspace_id": WORKSPACE_ID}],
    }
    for index, existing in enumerate(classes):
        if existing.get("class_id") == "public_ai4i":
            classes[index] = class_entry
            break
    else:
        classes.append(class_entry)
    registry.setdefault("workspaces", {})[WORKSPACE_ID] = {
        "manifest": f"workspaces/{WORKSPACE_ID}/workspace_manifest.json",
        "tasks_dir": f"workspaces/{WORKSPACE_ID}/tasks",
        "reference_dir": f"workspaces/{WORKSPACE_ID}/reference",
        "template": False,
        "protected": True,
        "origin": "public_ai4i",
    }
    base.write_json(ROOT / "workspaces" / "registry.json", registry)
    print(f"Built AI4I workspace {WORKSPACE_ID}: {len(result['tasks'])} tasks, {len(logs)} logs, {len(maintenance)} maintenance records")
    print(f"  sample rows: {len(sample)} / {len(all_rows)} (failure-event-enriched); modes: {len(modes)}; checks: {len(checks)}")
    return {"workspace_id": WORKSPACE_ID, "tasks": len(result["tasks"]), "logs": len(logs), "modes": len(modes), "sample_rows": len(sample)}


def incoming_rows(modes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    check_ids = {mode["failure_mode_id"]: f"AI4I-CHK-{index:03d}" for index, mode in enumerate(modes, 1)}
    day = "2026-12-22"

    def row(
        inspection_id: str,
        mode_id: str,
        passed: Any = True,
        *,
        day_value: str = day,
        asset_id: str = "AI4I-01",
        work_order_id: str | None = None,
        check_id: str | None = None,
    ) -> dict[str, Any]:
        return {
            "inspection_id": inspection_id,
            "asset_id": asset_id,
            "date": day_value,
            "check_id": check_id or check_ids[mode_id],
            "failure_mode_id": mode_id,
            "passed": passed,
            "score": 100 if passed is True else 40,
            "max_score": 100,
            "duration_sec": 60,
            "attempt": 1,
            "shift": "早班",
            "work_order_id": work_order_id or f"WO-AI4I-IN-{inspection_id}",
            "source": "ai4i2020_incoming",
        }

    first = row("AI-IN-001", modes[0]["failure_mode_id"], True, work_order_id="WO-AI4I-IN-01")
    rows = [
        first,
        row("AI-IN-002", modes[1]["failure_mode_id"], False, work_order_id="WO-AI4I-IN-02"),
        row("AI-IN-003", modes[4]["failure_mode_id"], True, work_order_id="WO-AI4I-IN-03"),
    ]
    missing = row("AI-IN-004", modes[2]["failure_mode_id"], True, work_order_id="WO-AI4I-IN-04")
    del missing["passed"]
    rows.append(missing)
    rows.append(row("AI-IN-005", modes[0]["failure_mode_id"], True, asset_id="AI4I-ALT", work_order_id="WO-AI4I-IN-05"))
    rows.append(row("AI-IN-006", modes[1]["failure_mode_id"], True, day_value="2026-13-01", work_order_id="WO-AI4I-IN-06"))
    rows.append(row("AI-IN-007", modes[2]["failure_mode_id"], "yes", work_order_id="WO-AI4I-IN-07"))
    rows.append(row("AI-IN-008", modes[3]["failure_mode_id"], True, work_order_id="WO-AI4I-IN-08", check_id="AI4I-CHK-999"))
    rows.append(row("AI-IN-009", "ai4i.unknown", True, work_order_id="WO-AI4I-IN-09", check_id=check_ids[modes[1]["failure_mode_id"]]))
    # Known check from mode 0 but a different failure_mode_id -> mode/check mismatch.
    rows.append(row("AI-IN-010", modes[1]["failure_mode_id"], True, work_order_id="WO-AI4I-IN-10", check_id=check_ids[modes[0]["failure_mode_id"]]))
    rows.append(row("AI-IN-011", modes[4]["failure_mode_id"], True, day_value="2026-12-29", work_order_id="WO-AI4I-IN-11"))
    rows.append(row("AI-IN-012", modes[0]["failure_mode_id"], False, work_order_id="WO-AI4I-IN-01"))
    return rows


def write_source_provenance() -> None:
    path = WORKSPACE_DIR / "raw" / "SOURCE.md"
    base.write_text(
        path,
        "# AI4I 2020 source provenance\n\n"
        f"- Dataset: AI4I 2020 Predictive Maintenance Dataset (UCI Machine Learning Repository, dataset 601)\n"
        f"- Author/owner: Stephan Matzka; UCI Machine Learning Repository\n"
        f"- Citation: {CITATION}\n"
        "- License: Creative Commons Attribution 4.0 International (CC BY 4.0)\n"
        "  https://creativecommons.org/licenses/by/4.0/\n"
        f"- Landing page: {SOURCE_URL}\n"
        "- Raw CSV downloaded from UCI: https://archive.ics.uci.edu/ml/machine-learning-databases/00601/ai4i2020.csv\n"
        "- Download date: 2026-12-22\n"
        "- Source dataset is synthetic (reflecting industrial predictive-maintenance data).\n\n"
        "## Use in PlantTrace\n\n"
        "The workspace uses all 348 rows where any of TWF/HDF/PWF/OSF/RNF is 1. "
        "This is a failure-event-enriched sample, not a representative prevalence sample. "
        "The five mode columns are used as the check outcomes; dates, inspection/check ids, maintenance, "
        "reports, profile and incoming raw logs are a synthetic PlantTrace task overlay. "
        "No real enterprise or employee data is included.\n",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the independent AI4I 2020 PlantTrace public-data workspace")
    parser.parse_args()
    build()
    return 0


if __name__ == "__main__":
    write_source_provenance()
    raise SystemExit(main())
