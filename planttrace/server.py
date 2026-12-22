from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import shutil
import threading
import uuid
from datetime import datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import auth
from .builder import build_from_manifest
from .calibration import run_calibration, write_calibration_report
from .core import load_task_for_meta, run_task
from .entry import apply_entry, build_entry_options
from .export import export_bench, export_dataset
from .ingest import ingest_records, ingest_text
from .manifest_admin import save_manifest, validate_manifest, validate_upload, write_upload
from .report import WEB_DIR
from .assets import build_asset_admin, create_asset, delete_asset, update_asset
from .utils import PROJECT_ROOT, exports_root, read_json, resolve_project_path, runs_root, write_json
from .verify import verify_run
from .viewmodel import (
    build_calibration_view,
    build_data_view,
    build_overview,
    build_run_detail,
    build_runs_view,
    build_settings_view,
    build_asset_view,
    build_tasks_view,
    get_workspace,
    list_workspaces,
    load_registry,
    workspace_tasks,
)


def _run_dir_from_key(run_key: str) -> Path:
    root = runs_root().resolve()
    run_dir = (root / run_key).resolve()
    if not run_dir.is_relative_to(root) or not run_dir.exists() or not (run_dir / "run_meta.json").exists():
        raise FileNotFoundError(f"run not found: {run_key}")
    return run_dir


def _new_ui_run_key(task_id: str) -> str:
    root = runs_root()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    key = f"ui_{stamp}_{task_id}_{secrets.token_hex(2)}"
    while (root / key).exists():
        key = f"ui_{stamp}_{task_id}_{secrets.token_hex(2)}"
    return key


def _task_ids(workspace_id: str) -> set[str]:
    return {task["task_id"] for task in workspace_tasks(workspace_id)}


def _preflight_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    """Build the manifest in a throwaway directory before saving it for real.

    This prevents malformed task parameters from being persisted while the real
    build fails halfway through.
    """
    root = runs_root() / "_manifest_check" / uuid.uuid4().hex[:8]
    root.mkdir(parents=True, exist_ok=True)
    try:
        temp_manifest = root / "workspace_manifest.json"
        write_json(temp_manifest, manifest)
        return build_from_manifest(
            temp_manifest,
            tasks_dir=root / "tasks",
            reference_dir=root / "reference",
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)


class PlantTraceHandler(BaseHTTPRequestHandler):
    server_version = "PlantTraceDemo/0.2"

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[ui] {self.address_string()} {fmt % args}")

    def _send_json(self, data: Any, status: int = 200, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status: int, message: Any) -> None:
        if isinstance(message, list):
            self._send_json({"errors": message, "error": "; ".join(str(item) for item in message)}, status=status)
        else:
            self._send_json({"error": message}, status=status)

    def _send_file(self, path: Path) -> None:
        if not path.is_file():
            self._send_error_json(404, "file not found")
            return
        body = path.read_bytes()
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    SESSION_COOKIE = "planttrace_session"

    def _session_token(self) -> str | None:
        header = self.headers.get("Authorization") or ""
        if header.lower().startswith("bearer "):
            token = header[7:].strip()
            return token or None
        raw_cookie = self.headers.get("Cookie") or ""
        if not raw_cookie:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(raw_cookie)
        except Exception:
            return None
        morsel = cookie.get(self.SESSION_COOKIE)
        return morsel.value if morsel is not None and morsel.value else None

    def _current_user(self) -> dict[str, Any] | None:
        return auth.get_user_by_token(self._session_token())

    def _require_user(self, required_role: str = "viewer") -> dict[str, Any] | None:
        user = self._current_user()
        if user is None:
            self._send_error_json(401, "请先登录")
            return None
        if auth.ROLE_RANK.get(user["role"], 0) < auth.ROLE_RANK[required_role]:
            self._send_error_json(403, f"当前角色（{user['role_label']}）无权执行该操作")
            return None
        self.current_user = user
        return user

    def _session_cookie(self, token: str, max_age: int) -> str:
        parts = [
            f"{self.SESSION_COOKIE}={token}",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            f"Max-Age={int(max_age)}",
        ]
        if os.environ.get("PLANTRACE_COOKIE_SECURE", "").lower() in {"1", "true", "yes"}:
            parts.append("Secure")
        return "; ".join(parts)

    def _clear_session_cookie(self) -> str:
        parts = [f"{self.SESSION_COOKIE}=", "Path=/", "HttpOnly", "SameSite=Lax", "Max-Age=0"]
        if os.environ.get("PLANTRACE_COOKIE_SECURE", "").lower() in {"1", "true", "yes"}:
            parts.append("Secure")
        return "; ".join(parts)

    def _audit(self, action: str, target: str = "", detail: str = "", result: str = "ok") -> None:
        username = ""
        user = getattr(self, "current_user", None)
        if isinstance(user, dict):
            username = str(user.get("username") or "")
        try:
            auth.audit(username, action, target, detail, result)
        except Exception as exc:  # auditing must not break the primary operation
            print(f"[audit] failed: {exc}")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        workspace = (query.get("workspace") or [None])[0] or None
        try:
            if path in ("/", "/index.html"):
                self._send_file(WEB_DIR / "index.html")
                return
            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                file_path = (WEB_DIR / rel).resolve()
                if not file_path.is_relative_to(WEB_DIR.resolve()):
                    self._send_error_json(403, "forbidden")
                    return
                self._send_file(file_path)
                return
            if path == "/api/auth/status":
                self._send_json(auth.status())
                return
            if path == "/api/auth/me":
                user = self._current_user()
                if user is None:
                    self._send_error_json(401, "请先登录")
                    return
                self.current_user = user
                self._send_json({"user": user, "roles": [{"role": role, "label": auth.ROLE_LABELS[role]} for role in auth.ROLES]})
                return
            if path.startswith("/api/"):
                user = self._require_user("viewer")
                if user is None:
                    return
            if path in {"/api/users", "/api/audit"}:
                if self.current_user["role"] != "admin":
                    self._send_error_json(403, "只有管理员可以访问该接口")
                    return
                if path == "/api/users":
                    self._send_json({"users": auth.list_users()})
                else:
                    limit = int((query.get("limit") or ["200"])[0])
                    self._send_json({"audit": auth.list_audit(limit)})
                return
            if path == "/api/overview":
                self._send_json(build_overview(workspace_id=workspace))
                return
            if path == "/api/asset":
                self._send_json(build_asset_view(workspace_id=workspace))
                return
            if path == "/api/tasks":
                self._send_json(build_tasks_view(workspace_id=workspace))
                return
            if path == "/api/runs":
                self._send_json(build_runs_view(workspace_id=workspace))
                return
            if path == "/api/calibration":
                entry = get_workspace(workspace)
                self._send_json(
                    build_calibration_view(
                        workspace_id=entry["workspace_id"],
                        task_ids=_task_ids(entry["workspace_id"]),
                    )
                )
                return
            if path == "/api/settings":
                self._send_json(build_settings_view(workspace))
                return
            if path == "/api/data":
                self._send_json(build_data_view(workspace_id=workspace))
                return
            if path == "/api/entry-options":
                entry = get_workspace(workspace)
                self._send_json(build_entry_options(entry))
                return
            if path == "/api/asset-admin":
                self._send_json(build_asset_admin())
                return
            if path == "/api/workspaces":
                registry = load_registry()
                self._send_json(
                    {
                        "workspaces": list_workspaces(),
                        "classes": registry.get("classes", []),
                        "default_workspace": registry.get("default_workspace", "cnc_demo"),
                    }
                )
                return
            if path == "/api/manifest":
                entry = get_workspace(workspace)
                self._send_json(
                    {
                        "workspace_id": entry["workspace_id"],
                        "manifest_path": entry["manifest_path"],
                        "manifest": read_json(entry["manifest_path"]),
                    }
                )
                return
            if path == "/api/run":
                key = (query.get("key") or [""])[0]
                self._send_json(build_run_detail(key))
                return
            self._send_error_json(404, "not found")
        except FileNotFoundError as exc:
            self._send_error_json(404, str(exc))
        except Exception as exc:
            self._send_error_json(500, str(exc))

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length > 6 * 1024 * 1024:
                self._send_error_json(413, "request too large")
                return
            raw = self.rfile.read(length).decode("utf-8") if length else "{}"
            body = json.loads(raw) if raw.strip() else {}
            if path == "/api/auth/login":
                username = str(body.get("username") or "").strip()
                password = body.get("password")
                user = auth.authenticate(username, password) if isinstance(password, str) else None
                if user is None:
                    auth.audit(username, "login", result="fail")
                    self._send_error_json(401, "用户名或密码错误")
                    return
                session = auth.create_session(user["username"])
                if session is None:
                    self._send_error_json(401, "用户不可用")
                    return
                self.current_user = user
                self._audit("login", user["username"])
                self._send_json(
                    {
                        "user": user,
                        "token": session["token"],
                        "expires_at": session["expires_at"],
                        "max_age": session["max_age"],
                    },
                    headers={"Set-Cookie": self._session_cookie(session["token"], session["max_age"])},
                )
                return
            if path == "/api/auth/logout":
                token = self._session_token()
                user = auth.get_user_by_token(token)
                auth.revoke_session(token)
                self.current_user = user
                if user is not None:
                    self._audit("logout", user["username"])
                self._send_json({"ok": True}, headers={"Set-Cookie": self._clear_session_cookie()})
                return
            user = self._require_user("engineer")
            if user is None:
                return
            if path.startswith("/api/users/") and user["role"] != "admin":
                self._send_error_json(403, "只有管理员可以管理用户")
                return
            if path == "/api/users/create":
                try:
                    created = auth.create_user(
                        str(body.get("username") or ""),
                        body.get("password"),
                        role=str(body.get("role") or "viewer"),
                        display_name=str(body.get("display_name") or ""),
                        actor=user["username"],
                    )
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._send_json({"user": created})
                return
            if path == "/api/users/update":
                username = str(body.get("username") or "")
                if not username:
                    self._send_error_json(400, "username is required")
                    return
                if username.lower() == user["username"].lower() and body.get("disabled"):
                    self._send_error_json(400, "不能禁用当前登录用户")
                    return
                try:
                    updated = auth.update_user(
                        username,
                        role=body.get("role"),
                        display_name=body.get("display_name"),
                        disabled=body.get("disabled"),
                        password=body.get("password"),
                        actor=user["username"],
                    )
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._send_json({"user": updated})
                return
            if path == "/api/users/delete":
                username = str(body.get("username") or "")
                if not username:
                    self._send_error_json(400, "username is required")
                    return
                if username.lower() == user["username"].lower():
                    self._send_error_json(400, "不能删除当前登录用户")
                    return
                try:
                    deleted = auth.delete_user(username, actor=user["username"])
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._send_json(deleted)
                return
            if path == "/api/ingest":
                entry = get_workspace(body.get("workspace"))
                kind = str(body.get("kind") or "")
                try:
                    if isinstance(body.get("records"), list):
                        result = ingest_records(
                            entry,
                            kind,
                            body["records"],
                            align_manifest=bool(body.get("align_manifest", False)),
                            rebuild=bool(body.get("rebuild", True)),
                        )
                    else:
                        fmt = str(body.get("format") or "")
                        content = body.get("content")
                        if not isinstance(content, str):
                            raise ValueError("content 必须是 CSV/JSONL 文本")
                        result = ingest_text(
                            entry,
                            kind,
                            fmt,
                            content,
                            align_manifest=bool(body.get("align_manifest", False)),
                            rebuild=bool(body.get("rebuild", True)),
                        )
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._audit(
                    "ingest",
                    entry["workspace_id"],
                    f"kind={kind} records={result.get('records_received')} source=factory_ingest",
                )
                self._send_json(result)
                return
            if path == "/api/run":
                task_id = body.get("task_id")
                agent = body.get("agent", "reference")
                if not isinstance(task_id, str) or not task_id:
                    self._send_error_json(400, "task_id is required")
                    return
                if not re.fullmatch(r"[A-Za-z0-9_.-]+", task_id):
                    self._send_error_json(400, "task_id 只能包含字母、数字、下划线、点、连字符")
                    return
                if agent not in {"reference", "llm", "llm_loop"}:
                    self._send_error_json(400, "agent must be reference, llm or llm_loop")
                    return
                if agent != "reference" and not body.get("confirm"):
                    self._send_error_json(400, "calling a real model requires confirm=true")
                    return
                entry = get_workspace(body.get("workspace"))
                if task_id not in _task_ids(entry["workspace_id"]):
                    self._send_error_json(404, f"task not found in workspace {entry['workspace_id']}: {task_id}")
                    return
                task_path = Path(entry["tasks_dir"]) / f"{task_id}.json"
                if not task_path.is_file():
                    self._send_error_json(404, f"task not found in workspace {entry['workspace_id']}: {task_id}")
                    return
                task = read_json(task_path)
                run_key = _new_ui_run_key(task_id)
                run_dir = runs_root() / run_key
                result = run_task(task, run_dir, agent_name=agent, task_path=task_path)
                self._audit("run", task_id, f"workspace={entry['workspace_id']} agent={agent}")
                self._send_json({"run_key": run_key, "workspace_id": entry["workspace_id"], "result": result})
                return
            if path == "/api/verify":
                run_key = body.get("run_key")
                if not run_key:
                    self._send_error_json(400, "run_key is required")
                    return
                run_dir = _run_dir_from_key(run_key)
                meta = read_json(run_dir / "run_meta.json")
                task = load_task_for_meta(meta, run_dir)
                result = verify_run(run_dir, task)
                self._audit("verify", run_key)
                self._send_json(result)
                return
            if path == "/api/export":
                run_key = body.get("run_key")
                fmt = body.get("format")
                if not run_key or fmt not in {"dataset", "bench"}:
                    self._send_error_json(400, "run_key and format=dataset|bench are required")
                    return
                run_dir = _run_dir_from_key(run_key)
                path_out = export_dataset(run_dir) if fmt == "dataset" else export_bench(run_dir)
                self._audit("export", run_key, fmt)
                self._send_json({"path": str(path_out)})
                return
            if path == "/api/calibrate":
                entry = get_workspace(body.get("workspace"))
                tasks = workspace_tasks(entry["workspace_id"])
                if not tasks:
                    self._send_error_json(400, "workspace has no tasks")
                    return
                report = run_calibration(tasks, workspace_id=entry["workspace_id"])
                default_ws = get_workspace(None)["workspace_id"]
                if entry["workspace_id"] == default_ws:
                    report_path = write_calibration_report(report)
                else:
                    report_path = write_calibration_report(
                        report,
                        exports_root() / "calibration" / f"calibration_report_{entry['workspace_id']}.json",
                    )
                self._audit("calibrate", entry["workspace_id"])
                self._send_json({"report_path": str(report_path), "report": report})
                return
            if path == "/api/build":
                entry = get_workspace(body.get("workspace"))
                manifest_path = Path(entry["manifest_path"])
                if body.get("manifest"):
                    requested = resolve_project_path(body["manifest"])
                    if not requested.resolve().is_relative_to(PROJECT_ROOT.resolve()):
                        self._send_error_json(403, "manifest must be inside the project")
                        return
                    if requested.resolve() != manifest_path.resolve():
                        self._send_error_json(403, "只能构建当前选择的工作空间；切换工作空间请使用顶部选择器")
                        return
                errors = validate_manifest(read_json(manifest_path), manifest_path)
                if errors:
                    self._send_error_json(400, errors)
                    return
                result = build_from_manifest(
                    manifest_path,
                    tasks_dir=entry["tasks_dir"],
                    reference_dir=entry["reference_dir"],
                )
                self._audit("build", entry["workspace_id"])
                self._send_json(result)
                return
            if path == "/api/manifest":
                entry = get_workspace(body.get("workspace"))
                manifest = body.get("manifest")
                if isinstance(manifest, str):
                    try:
                        manifest = json.loads(manifest)
                    except json.JSONDecodeError as exc:
                        self._send_error_json(400, [f"manifest JSON 解析失败：{exc}"])
                        return
                errors = validate_manifest(manifest, entry["manifest_path"])
                if not errors and manifest.get("workspace_id") != entry["workspace_id"]:
                    errors = [
                        f"workspace_id 必须与当前工作空间一致：{entry['workspace_id']}（收到 {manifest.get('workspace_id')}）"
                    ]
                if errors:
                    self._send_error_json(400, errors)
                    return
                try:
                    _preflight_manifest(manifest)
                except Exception as exc:
                    self._send_error_json(400, [f"manifest 构建预检失败：{exc}"])
                    return
                save_manifest(manifest, entry["manifest_path"])
                built = build_from_manifest(
                    entry["manifest_path"],
                    tasks_dir=entry["tasks_dir"],
                    reference_dir=entry["reference_dir"],
                )
                self._audit("manifest_save", entry["workspace_id"])
                self._send_json({"saved": entry["manifest_path"], "built": built})
                return
            if path == "/api/entry":
                entry = get_workspace(body.get("workspace"))
                try:
                    result = apply_entry(entry, body)
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._audit("entry", entry["workspace_id"], f"logs={result.get('logs_added')} reviews={result.get('reviews_added')}")
                self._send_json(result)
                return
            if path == "/api/assets/create":
                try:
                    result = create_asset(body)
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._audit("asset_create", str(result.get("workspace_id") or body.get("workspace_id") or ""), str(result.get("asset_id") or body.get("asset_id") or ""))
                self._send_json(result)
                return
            if path == "/api/assets/update":
                try:
                    result = update_asset(body)
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._audit("asset_update", str(result.get("workspace_id") or body.get("workspace_id") or ""), str(result.get("asset_id") or body.get("asset_id") or ""))
                self._send_json(result)
                return
            if path == "/api/assets/delete":
                try:
                    result = delete_asset(body)
                except ValueError as exc:
                    self._send_error_json(400, str(exc))
                    return
                self._audit("asset_delete", str(body.get("workspace_id") or ""))
                self._send_json(result)
                return
            if path == "/api/upload":
                entry = get_workspace(body.get("workspace"))
                manifest = read_json(entry["manifest_path"])
                snapshot = resolve_project_path(manifest["snapshot"])
                target, rows, errors = validate_upload(snapshot, body.get("filename", ""), body.get("content", ""))
                if errors or target is None:
                    self._send_error_json(400, errors or ["上传校验失败"])
                    return
                size = write_upload(target, body.get("content", ""))
                self._audit("upload", entry["workspace_id"], str(body.get("filename") or ""))
                self._send_json(
                    {
                        "workspace_id": entry["workspace_id"],
                        "path": body.get("filename"),
                        "bytes": size,
                        "rows": rows,
                        "note": "数据已写入快照；请点击“重新生成任务”后再运行任务。",
                    }
                )
                return
            self._send_error_json(404, "not found")
        except FileNotFoundError as exc:
            self._send_error_json(404, str(exc))
        except Exception as exc:
            self._send_error_json(500, str(exc))


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), PlantTraceHandler)


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    server = create_server(host, port)
    status = auth.status()
    print(f"PlantTrace UI: http://{host}:{port}")
    if not status["configured"]:
        print("尚未配置登录用户。请先在项目目录执行：python -m planttrace user create admin --role admin")
        print("用户库默认位于 .planttrace/auth.sqlite3（已 gitignore）；可用 PLANTRACE_AUTH_DB 覆盖。")
    print("按 Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        server.server_close()
