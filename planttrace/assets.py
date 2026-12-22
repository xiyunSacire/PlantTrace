from __future__ import annotations

"""Equipment-management helpers for the developer-mode Web UI.

Rules:
- New equipment clones an equipment template workspace (structure only), clears all
  operating records (inspection logs, maintenance records, incoming log contents),
  resets health_index, assigns a new asset profile, aligns task windows to the
  current 7-day period and rebuilds task/reference files.  New workspaces get task
  IDs prefixed with the manually entered workspace_id so they never collide with
  template/other equipment task IDs.
- ``workspace_id`` and ``asset_id`` are immutable after creation.  Name,
  model, next audit/maintenance title, preferred maintenance minutes and group may be edited.
- Only workspaces created through this module (registry origin ``ui_asset``)
  can be deleted; deleting removes registry entries and moves the workspace to
  ``workspaces/_deleted/`` rather than destroying it.  Built-in templates,
  default workspace and imported/sample workspaces are protected.

All runtime naming is asset-based. The Python package/CLI remain ``planttrace``
and the registry ``classes`` key is retained (see docs/planttrace/DOMAIN.md).
"""

import copy
import csv
import re
import shutil
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .builder import build_from_manifest
from .entry import align_manifest_dates
from .manifest_admin import validate_manifest
from .utils import PROJECT_ROOT, iso_now, read_json, resolve_project_path, write_json
from .viewmodel import get_workspace, list_workspaces, load_registry, registry_path, workspaces_root


WORKSPACE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")
ASSET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$")
CLASS_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")
REVIEW_HEADER_DEFAULT = [
    "maintenance_id",
    "asset_id",
    "failure_mode_id",
    "performed_date",
    "action",
    "work_order_id",
    "duration_min",
    "note",
]


def _project_rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _manifest_path_for(workspace_id: str, cfg: dict[str, Any]) -> Path:
    return resolve_project_path(cfg.get("manifest") or f"workspaces/{workspace_id}/workspace_manifest.json")


def _is_template_cfg(cfg: dict[str, Any], manifest: dict[str, Any]) -> bool:
    if isinstance(cfg, dict) and "template" in cfg:
        return bool(cfg["template"])
    if isinstance(cfg, dict) and cfg.get("origin") == "ui_asset":
        return False
    # Backward-compatible fallback for registries without explicit flags.
    return manifest.get("license") == "CC0-1.0"


def _is_protected(workspace_id: str, cfg: dict[str, Any], manifest: dict[str, Any], default_workspace: str) -> bool:
    if workspace_id == default_workspace:
        return True
    if cfg.get("protected"):
        return True
    if _is_template_cfg(cfg, manifest):
        return True
    return cfg.get("origin") != "ui_asset"


def _read_profile(manifest: dict[str, Any]) -> dict[str, Any]:
    try:
        snapshot = resolve_project_path(manifest["snapshot"])
        profile = read_json(snapshot / manifest["paths"]["asset_profile"])
        return profile if isinstance(profile, dict) else {}
    except Exception:
        return {}


def _template_rows(registry: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    workspaces = registry.get("workspaces", {}) if isinstance(registry.get("workspaces"), dict) else {}
    for workspace_id, cfg in workspaces.items():
        manifest_path = _manifest_path_for(workspace_id, cfg if isinstance(cfg, dict) else {})
        if not manifest_path.is_file():
            continue
        try:
            manifest = read_json(manifest_path)
        except Exception:
            continue
        cfg = cfg if isinstance(cfg, dict) else {}
        if not _is_template_cfg(cfg, manifest):
            continue
        profile = _read_profile(manifest)
        rows.append(
            {
                "workspace_id": workspace_id,
                "title": manifest.get("title", workspace_id),
                "asset_type": manifest.get("asset_type", ""),
                "asset_type_label": manifest.get("asset_type_label", manifest.get("asset_type", "")),
                "license": manifest.get("license"),
                "defaults": {
                    "model": profile.get("model", ""),
                    "audit_title": profile.get("audit_title", ""),
                    "preferred_maintenance_minutes_per_day": int(profile.get("preferred_maintenance_minutes_per_day", 30) or 30),
                },
            }
        )
    return rows


def _find_class(registry: dict[str, Any], class_id: str) -> dict[str, Any] | None:
    for class_entry in registry.get("classes", []) or []:
        if str(class_entry.get("class_id")) == str(class_id):
            return class_entry
    return None


def _asset_id_taken(registry: dict[str, Any], asset_id: str) -> bool:
    for class_entry in registry.get("classes", []) or []:
        for asset in class_entry.get("assets", []) or []:
            if str(asset.get("asset_id")) == str(asset_id):
                return True
    return False


def _asset_fields(payload: dict[str, Any], defaults: dict[str, Any], *, require_asset_id: bool) -> dict[str, Any]:
    values: dict[str, Any] = {}
    if require_asset_id:
        asset_id = str(payload.get("asset_id") or "").strip()
        if not ASSET_ID_RE.fullmatch(asset_id):
            raise ValueError("设备ID必填，仅允许字母、数字、下划线、点、连字符，以字母或数字开头（1–48 字符）。")
        values["asset_id"] = asset_id
    asset_name = str(payload.get("asset_name") or "").strip()
    if not asset_name:
        raise ValueError("设备名称不能为空。")
    if len(asset_name) > 80:
        raise ValueError("设备名称过长（最多 80 字符）。")
    values["asset_name"] = asset_name
    model = payload.get("model")
    if model is None:
        model = defaults.get("model", "")
    model = str(model or "").strip()
    if len(model) > 80:
        raise ValueError("设备型号过长（最多 80 字符）。")
    values["model"] = model
    audit_title = payload.get("audit_title")
    if audit_title is None:
        audit_title = defaults.get("audit_title", "")
    audit_title = str(audit_title or "").strip()
    if len(audit_title) > 120:
        raise ValueError("下次审核/保养标题过长（最多 120 字符）。")
    values["audit_title"] = audit_title
    raw_minutes = payload.get("preferred_maintenance_minutes_per_day")
    if raw_minutes is None or raw_minutes == "":
        raw_minutes = defaults.get("preferred_maintenance_minutes_per_day", 30)
    if isinstance(raw_minutes, bool):
        raise ValueError("每日建议保养分钟必须是 1–600 的整数。")
    try:
        minutes = int(float(raw_minutes))
    except (TypeError, ValueError):
        raise ValueError("每日建议保养分钟必须是 1–600 的整数。") from None
    if float(raw_minutes) != float(minutes) or not (1 <= minutes <= 600):
        raise ValueError("每日建议保养分钟必须是 1–600 的整数。")
    values["preferred_maintenance_minutes_per_day"] = minutes
    return values


def _resolve_class_plan(registry: dict[str, Any], payload: dict[str, Any], asset_type: str) -> dict[str, Any]:
    mode = str(payload.get("class_mode") or "").strip()
    if mode == "existing":
        class_id = str(payload.get("class_id") or "").strip()
        target = _find_class(registry, class_id)
        if target is None:
            raise ValueError("所选设备组不存在，请重新选择或新建设备组。")
        class_asset_type = str(target.get("asset_type") or "").strip()
        if class_asset_type and class_asset_type.lower() != asset_type.lower():
            raise ValueError(f"目标设备组（{class_asset_type}）与模板设备组（{asset_type}）不一致。")
        return {"mode": "existing", "class_id": class_id, "class": target}
    if mode == "new":
        name = str(payload.get("new_class_name") or "").strip()
        if not name:
            raise ValueError("新建设备组时，设备组名称不能为空。")
        if len(name) > 80:
            raise ValueError("设备组名称过长（最多 80 字符）。")
        class_id = str(payload.get("new_class_id") or "").strip()
        if class_id:
            if not CLASS_ID_RE.fullmatch(class_id):
                raise ValueError("设备组ID仅允许字母、数字、下划线、连字符，以字母或数字开头（1–48 字符）。")
            if _find_class(registry, class_id) is not None:
                raise ValueError(f"设备组ID已存在：{class_id}")
        else:
            class_id = f"{asset_type}_class_{uuid.uuid4().hex[:6]}"
            while _find_class(registry, class_id) is not None:
                class_id = f"{asset_type}_class_{uuid.uuid4().hex[:6]}"
        return {"mode": "new", "class_id": class_id, "class_name": name, "asset_type": asset_type}
    raise ValueError("class_mode 必须是 existing（选择已有设备组）或 new（新建设备组）。")


def build_asset_admin() -> dict[str, Any]:
    registry = load_registry()
    default_workspace = registry.get("default_workspace") or "cnc_demo"
    templates = _template_rows(registry)
    classes_out: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    workspaces_cfg = registry.get("workspaces", {}) if isinstance(registry.get("workspaces"), dict) else {}
    for class_entry in registry.get("classes", []) or []:
        assets = list(class_entry.get("assets", []) or [])
        classes_out.append(
            {
                "class_id": class_entry.get("class_id", ""),
                "name": class_entry.get("name", class_entry.get("class_id", "")),
                "asset_type": class_entry.get("asset_type", ""),
                "asset_count": len(assets),
            }
        )
        for asset in assets:
            workspace_id = str(asset.get("workspace_id") or "")
            cfg = workspaces_cfg.get(workspace_id, {}) if isinstance(workspaces_cfg.get(workspace_id), dict) else {}
            manifest_path = _manifest_path_for(workspace_id, cfg)
            manifest: dict[str, Any] = {}
            if manifest_path.is_file():
                try:
                    manifest = read_json(manifest_path)
                except Exception:
                    manifest = {}
            profile = _read_profile(manifest) if manifest else {}
            template_flag = _is_template_cfg(cfg, manifest)
            origin = cfg.get("origin") or "builtin"
            protected_flag = _is_protected(workspace_id, cfg, manifest, default_workspace)
            snapshot = resolve_project_path(manifest["snapshot"]) if manifest.get("snapshot") else None
            log_count = 0
            if snapshot and manifest.get("paths", {}).get("logs_dir"):
                logs_dir = snapshot / manifest["paths"]["logs_dir"]
                if logs_dir.is_dir():
                    for path in logs_dir.glob("*.jsonl"):
                        log_count += sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
            tasks_dir = resolve_project_path(cfg.get("tasks_dir") or (manifest_path.parent / "tasks"))
            rows.append(
                {
                    "class_id": class_entry.get("class_id", ""),
                    "class_name": class_entry.get("name", class_entry.get("class_id", "")),
                    "class_asset_type": class_entry.get("asset_type", ""),
                    "asset_id": asset.get("asset_id", ""),
                    "asset_name": asset.get("asset_name", profile.get("asset_name", "")),
                    "workspace_id": workspace_id,
                    "asset_type": manifest.get("asset_type", class_entry.get("asset_type", "")),
                    "asset_type_label": manifest.get("asset_type_label", manifest.get("asset_type", class_entry.get("asset_type", ""))),
                    "title": manifest.get("title", workspace_id),
                    "model": profile.get("model", ""),
                    "audit_title": profile.get("audit_title", ""),
                    "preferred_maintenance_minutes_per_day": profile.get("preferred_maintenance_minutes_per_day", ""),
                    "license": manifest.get("license"),
                    "origin": origin,
                    "template": template_flag,
                    "protected": protected_flag,
                    "is_default": workspace_id == default_workspace,
                    "deletable": (origin == "ui_asset" and not protected_flag),
                    "editable": True,
                    "log_count": log_count,
                    "task_count": len(list(tasks_dir.glob("*.json"))) if tasks_dir.is_dir() else 0,
                    "cloned_from": cfg.get("cloned_from"),
                }
            )
    return {
        "default_workspace": default_workspace,
        "templates": templates,
        "classes": classes_out,
        "assets": rows,
        "rules": {
            "clone": "克隆模板结构并清空点检/保养/复检/incoming 日志；健康指数归零；任务周期对齐到最近 7 天；重建 tasks/reference。",
            "ids": "设备ID全局唯一且创建后不可修改；workspace_id 手动填写、全局唯一且创建后不可修改。",
            "classes": "可选择同设备组的已有设备组，或现场新建设备组。",
            "delete": "仅可删除通过“设备管理”创建的设备；工作空间会移动到 workspaces/_deleted/，内置模板、默认工作空间与导入样例受保护。",
        },
    }


def _clear_learning_records(snapshot: Path, manifest: dict[str, Any]) -> None:
    paths = manifest["paths"]
    logs_dir = snapshot / paths["logs_dir"]
    if logs_dir.is_dir():
        for path in logs_dir.glob("*.jsonl"):
            path.unlink()
    review_path = snapshot / paths["maintenance_history"]
    header = list(REVIEW_HEADER_DEFAULT)
    if review_path.is_file() and review_path.stat().st_size > 0:
        with review_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            existing = next(reader, None)
            if existing:
                header = existing
    review_path.parent.mkdir(parents=True, exist_ok=True)
    with review_path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerow(header)
    incoming_dir = snapshot / "incoming"
    if incoming_dir.is_dir():
        for path in incoming_dir.rglob("*"):
            if path.is_file():
                path.write_text("", encoding="utf-8")
    incoming_rel = paths.get("incoming_logs")
    if incoming_rel:
        incoming_path = snapshot / incoming_rel
        if incoming_path.is_file():
            incoming_path.write_text("", encoding="utf-8")


def create_asset(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("请求体必须是 JSON 对象")
    registry = load_registry()
    templates = {item["workspace_id"]: item for item in _template_rows(registry)}
    template_id = str(payload.get("template_workspace_id") or "").strip()
    template = templates.get(template_id)
    if template is None:
        raise ValueError(f"模板工作空间不可用或未标记为模板：{template_id or '（空）'}")
    entry = get_workspace(template_id)
    manifest_path = Path(entry["manifest_path"])
    template_manifest = read_json(manifest_path)
    template_snapshot = resolve_project_path(template_manifest["snapshot"])
    template_profile = _read_profile(template_manifest)
    asset_type = str(template_manifest.get("asset_type") or "")
    defaults = {
        "model": template_profile.get("model", ""),
        "audit_title": template_profile.get("audit_title", ""),
        "preferred_maintenance_minutes_per_day": template_profile.get("preferred_maintenance_minutes_per_day", 30),
    }
    fields = _asset_fields(payload, defaults, require_asset_id=True)
    asset_id = fields["asset_id"]
    asset_name = fields["asset_name"]
    if _asset_id_taken(registry, asset_id):
        raise ValueError(f"设备ID已存在：{asset_id}")

    workspace_id = str(payload.get("workspace_id") or "").strip()
    if not WORKSPACE_ID_RE.fullmatch(workspace_id):
        raise ValueError("workspace_id 必填，仅允许字母、数字、下划线、连字符，以字母或数字开头（1–48 字符）。")
    if workspace_id in registry.get("workspaces", {}):
        raise ValueError(f"workspace_id 已存在于注册表：{workspace_id}")
    if workspace_id in {item["workspace_id"] for item in list_workspaces()}:
        raise ValueError(f"workspace_id 已存在（可能为未注册工作空间）：{workspace_id}")
    workspace_root = workspaces_root()
    target_dir = workspace_root / workspace_id
    if target_dir.exists():
        raise ValueError(f"工作空间目录已存在：{workspace_id}")
    class_plan = _resolve_class_plan(registry, payload, asset_type)

    today = date.today()
    start = today - timedelta(days=6)
    manifest = copy.deepcopy(template_manifest)
    manifest["workspace_id"] = workspace_id
    manifest["asset_id"] = asset_id
    manifest["asset_name"] = asset_name
    asset_type_label = manifest.get("asset_type_label") or manifest.get("asset_type") or ""
    manifest["title"] = f"{asset_type_label}设备健康分析工作空间（{asset_name}）"
    manifest["snapshot"] = _project_rel(target_dir / "snapshot")
    manifest["provenance"] = _project_rel(target_dir / "provenance.json")
    for index, (family, cfg) in enumerate(manifest.get("tasks", {}).items(), 1):
        if isinstance(cfg, dict):
            cfg["task_id"] = f"{workspace_id}_{index:03d}_{family}"
    manifest = align_manifest_dates(manifest, start, today)
    tasks_dir = target_dir / "tasks"
    reference_dir = target_dir / "reference"
    created_at = iso_now()
    try:
        target_dir.mkdir(parents=True, exist_ok=False)
        target_snapshot = target_dir / "snapshot"
        shutil.copytree(template_snapshot, target_snapshot)
        template_provenance_rel = template_manifest.get("provenance")
        template_provenance_path = resolve_project_path(template_provenance_rel) if template_provenance_rel else None
        provenance_path = target_dir / "provenance.json"
        if template_provenance_path and template_provenance_path.is_file():
            shutil.copy2(template_provenance_path, provenance_path)
            provenance = read_json(provenance_path)
        else:
            provenance = {"version": "1.0.0", "synthetic": True, "license": manifest.get("license"), "sources": [], "privacy": "No real enterprise, employee, or production data; no PII."}
        provenance["workspace_id"] = workspace_id
        provenance["asset_id"] = asset_id
        provenance["cloned_from"] = template_id
        provenance["origin"] = "ui_asset_admin"
        write_json(provenance_path, provenance)
        _clear_learning_records(target_snapshot, manifest)
        graph_path = target_snapshot / manifest["paths"]["failure_mode_graph"]
        graph = read_json(graph_path)
        profile_path = target_snapshot / manifest["paths"]["asset_profile"]
        profile = read_json(profile_path)
        profile.update(
            {
                "asset_id": asset_id,
                "asset_name": asset_name,
                "model": fields["model"],
                "asset_type": asset_type,
                "audit_title": fields["audit_title"],
                "last_updated": today.isoformat(),
                "preferred_maintenance_minutes_per_day": fields["preferred_maintenance_minutes_per_day"],
                "health_index": {node["failure_mode_id"]: 0.0 for node in graph.get("nodes", [])},
                "history": [],
                "notes": f"Created via UI equipment management on {today.isoformat()}; synthetic demo equipment; operating records cleared.",
            }
        )
        write_json(profile_path, profile)
        target_manifest_path = target_dir / "workspace_manifest.json"
        write_json(target_manifest_path, manifest)
        errors = validate_manifest(manifest, target_manifest_path)
        if errors:
            raise ValueError("新设备 manifest 校验失败：" + "；".join(errors[:6]))
        built = build_from_manifest(target_manifest_path, tasks_dir=tasks_dir, reference_dir=reference_dir)

        new_registry = copy.deepcopy(registry)
        new_registry.setdefault("workspaces", {})[workspace_id] = {
            "manifest": _project_rel(target_manifest_path),
            "tasks_dir": _project_rel(tasks_dir),
            "reference_dir": _project_rel(reference_dir),
            "template": False,
            "protected": False,
            "origin": "ui_asset",
            "created_at": created_at,
            "cloned_from": template_id,
        }
        classes = new_registry.setdefault("classes", [])
        asset_entry = {"asset_id": asset_id, "asset_name": asset_name, "workspace_id": workspace_id}
        if class_plan["mode"] == "existing":
            class_entry = _find_class(new_registry, class_plan["class_id"])
            if class_entry is None:
                raise ValueError("目标设备组在写入前消失。")
            class_entry.setdefault("assets", []).append(asset_entry)
            class_id = class_entry["class_id"]
            class_name = class_entry.get("name", class_id)
        else:
            class_entry = {
                "class_id": class_plan["class_id"],
                "name": class_plan["class_name"],
                "asset_type": asset_type,
                "assets": [asset_entry],
            }
            classes.append(class_entry)
            class_id = class_entry["class_id"]
            class_name = class_entry["name"]
        write_json(registry_path(), new_registry)
    except Exception:
        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
        raise

    return {
        "ok": True,
        "workspace_id": workspace_id,
        "asset_id": asset_id,
        "asset_name": asset_name,
        "class_id": class_id,
        "class_name": class_name,
        "template_workspace_id": template_id,
        "title": manifest["title"],
        "tasks_built": len(built["tasks"]),
        "task_ids": built["tasks"],
        "logs_cleared": True,
        "summary": (
            f"已添加设备 {asset_name}（{workspace_id}，设备组：{class_name}）；"
            f"克隆模板 {template_id} 的结构并清空运行记录，重建 {len(built['tasks'])} 个任务。"
        ),
    }


def _find_asset_class(registry: dict[str, Any], workspace_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    for class_entry in registry.get("classes", []) or []:
        for asset in class_entry.get("assets", []) or []:
            if str(asset.get("workspace_id")) == workspace_id:
                return class_entry, asset
    return None, None


def update_asset(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("请求体必须是 JSON 对象")
    workspace_id = str(payload.get("workspace_id") or "").strip()
    registry = load_registry()
    cfg = registry.get("workspaces", {}).get(workspace_id)
    if not isinstance(cfg, dict):
        raise ValueError(f"工作空间不在注册表中：{workspace_id}")
    old_class, asset_entry = _find_asset_class(registry, workspace_id)
    if old_class is None or asset_entry is None:
        raise ValueError(f"未找到该设备所属设备组：{workspace_id}")
    manifest_path = _manifest_path_for(workspace_id, cfg)
    if not manifest_path.is_file():
        raise ValueError(f"工作空间 manifest 不存在：{workspace_id}")
    manifest = read_json(manifest_path)
    profile = _read_profile(manifest)
    asset_type = str(manifest.get("asset_type") or old_class.get("asset_type") or "")
    class_plan = _resolve_class_plan(registry, payload, asset_type)
    fields = _asset_fields(
        payload,
        {
            "model": profile.get("model", ""),
            "audit_title": profile.get("audit_title", ""),
            "preferred_maintenance_minutes_per_day": profile.get("preferred_maintenance_minutes_per_day", 30),
        },
        require_asset_id=False,
    )
    snapshot = resolve_project_path(manifest["snapshot"])
    profile_path = snapshot / manifest["paths"]["asset_profile"]
    manifest["asset_name"] = fields["asset_name"]
    if cfg.get("origin") == "ui_asset":
        asset_type_label = manifest.get("asset_type_label") or manifest.get("asset_type") or ""
        manifest["title"] = f"{asset_type_label}设备健康分析工作空间（{fields['asset_name']}）"
    profile.update(
        {
            "asset_name": fields["asset_name"],
            "model": fields["model"],
            "audit_title": fields["audit_title"],
            "preferred_maintenance_minutes_per_day": fields["preferred_maintenance_minutes_per_day"],
            "last_updated": date.today().isoformat(),
        }
    )
    write_json(manifest_path, manifest)
    write_json(profile_path, profile)
    tasks_dir = resolve_project_path(cfg.get("tasks_dir") or manifest_path.parent / "tasks")
    reference_dir = resolve_project_path(cfg.get("reference_dir") or manifest_path.parent / "reference")
    built = build_from_manifest(manifest_path, tasks_dir=tasks_dir, reference_dir=reference_dir)

    new_registry = copy.deepcopy(registry)
    old_cls_new, old_asset_new = _find_asset_class(new_registry, workspace_id)
    if old_cls_new is None or old_asset_new is None:
        raise ValueError("设备设备组信息在写入前变化。")
    old_asset_new["asset_name"] = fields["asset_name"]
    if class_plan["mode"] == "existing":
        class_id = class_plan["class_id"]
        target_class = _find_class(new_registry, class_id)
        if target_class is None:
            raise ValueError("目标设备组不存在。")
        if str(old_cls_new.get("class_id")) != str(class_id):
            old_cls_new["assets"] = [s for s in old_cls_new.get("assets", []) if str(s.get("workspace_id")) != workspace_id]
            target_class.setdefault("assets", []).append(old_asset_new)
        class_name = target_class.get("name", class_id)
    else:
        old_cls_new["assets"] = [s for s in old_cls_new.get("assets", []) if str(s.get("workspace_id")) != workspace_id]
        new_class = {
            "class_id": class_plan["class_id"],
            "name": class_plan["class_name"],
            "asset_type": asset_type,
            "assets": [old_asset_new],
        }
        new_registry.setdefault("classes", []).append(new_class)
        class_id = new_class["class_id"]
        class_name = new_class["name"]
    write_json(registry_path(), new_registry)
    return {
        "ok": True,
        "workspace_id": workspace_id,
        "asset_id": old_asset_new.get("asset_id"),
        "asset_name": fields["asset_name"],
        "class_id": class_id,
        "class_name": class_name,
        "tasks_built": len(built["tasks"]),
        "summary": f"已更新设备 {fields['asset_name']}（{workspace_id}，设备组：{class_name}）并重建 {len(built['tasks'])} 个任务。",
    }


def delete_asset(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("请求体必须是 JSON 对象")
    workspace_id = str(payload.get("workspace_id") or "").strip()
    if not workspace_id:
        raise ValueError("缺少 workspace_id")
    confirm = str(payload.get("confirm") or "").strip()
    if confirm != workspace_id:
        raise ValueError("删除确认不匹配：请将 workspace_id 作为确认值提交。")
    registry = load_registry()
    cfg = registry.get("workspaces", {}).get(workspace_id)
    if not isinstance(cfg, dict):
        raise ValueError(f"工作空间不在注册表中：{workspace_id}")
    default_workspace = registry.get("default_workspace") or "cnc_demo"
    manifest_path = _manifest_path_for(workspace_id, cfg)
    manifest = read_json(manifest_path) if manifest_path.is_file() else {}
    if workspace_id == default_workspace:
        raise ValueError("默认工作空间受保护，不能删除。")
    if _is_template_cfg(cfg, manifest):
        raise ValueError("模板工作空间受保护，不能删除。")
    if cfg.get("protected"):
        raise ValueError("该工作空间受保护，不能删除。")
    if cfg.get("origin") != "ui_asset":
        raise ValueError("仅通过“设备管理”创建的设备可删除；内置/导入工作空间受保护。")
    class_entry, asset_entry = _find_asset_class(registry, workspace_id)
    if asset_entry is None:
        raise ValueError(f"未找到该设备：{workspace_id}")

    workspace_root = workspaces_root()
    source_dir = manifest_path.parent
    moved_to: Path | None = None
    moved = False
    if source_dir.exists():
        if source_dir.resolve().parent != workspace_root.resolve():
            raise ValueError("工作空间目录不在可管理的 workspaces 根目录下，拒绝移动。")
        trash_dir = workspace_root / "_deleted"
        trash_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        destination = trash_dir / f"{workspace_id}__{stamp}"
        if destination.exists():
            destination = trash_dir / f"{workspace_id}__{stamp}__{uuid.uuid4().hex[:4]}"
        shutil.move(str(source_dir), str(destination))
        moved_to = destination
        moved = True

    new_registry = copy.deepcopy(registry)
    for cls in new_registry.get("classes", []) or []:
        cls["assets"] = [s for s in cls.get("assets", []) or [] if str(s.get("workspace_id")) != workspace_id]
    new_registry.get("workspaces", {}).pop(workspace_id, None)
    try:
        write_json(registry_path(), new_registry)
    except Exception:
        if moved and moved_to is not None and moved_to.exists():
            shutil.move(str(moved_to), str(source_dir))
        raise
    return {
        "ok": True,
        "deleted_workspace_id": workspace_id,
        "asset_id": asset_entry.get("asset_id"),
        "asset_name": asset_entry.get("asset_name"),
        "moved_to": _project_rel(moved_to) if moved_to is not None else None,
        "summary": (
            f"已删除设备 {asset_entry.get('asset_name', '')}（{workspace_id}），移除设备组注册；"
            + (f"工作空间已移入 {_project_rel(moved_to)}（可恢复）；" if moved_to is not None else "工作空间目录不存在；")
            + "运行与导出产物保留。"
        ),
    }
