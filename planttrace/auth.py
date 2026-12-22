from __future__ import annotations

"""Local multi-user authentication, roles, sessions and audit trail.

This is a deliberately small standard-library implementation for a local
PlantTrace UI: SQLite storage, PBKDF2-HMAC-SHA256 password hashes, opaque
session tokens stored as SHA-256 hashes, and an append-only audit table.
It is a local hardening framework, not a third-party production certification
and not an SSO/enterprise identity integration.
"""

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .utils import PROJECT_ROOT

ROLES = ("viewer", "engineer", "admin")
ROLE_LABELS = {"viewer": "只读用户", "engineer": "工程师", "admin": "管理员"}
ROLE_RANK = {"viewer": 1, "engineer": 2, "admin": 3}
USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,31}$")
DISPLAY_NAME_MAX = 80
PBKDF2_ITERATIONS = 310_000
DEFAULT_SESSION_TTL = 12 * 3600
MIN_PASSWORD = 8
MAX_PASSWORD = 256


def db_path() -> Path:
    override = os.environ.get("PLANTRACE_AUTH_DB")
    if override:
        return Path(override)
    return PROJECT_ROOT / ".planttrace" / "auth.sqlite3"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _session_ttl() -> int:
    try:
        value = int(os.environ.get("PLANTRACE_SESSION_TTL_SECONDS", str(DEFAULT_SESSION_TTL)))
    except ValueError:
        return DEFAULT_SESSION_TTL
    return max(60, min(value, 7 * 24 * 3600))


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    _init_schema(conn)
    return conn


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            display_name TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL CHECK (role IN ('viewer', 'engineer', 'admin')),
            password_hash TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            disabled INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
        CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at);
        CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            username TEXT NOT NULL DEFAULT '',
            action TEXT NOT NULL,
            target TEXT NOT NULL DEFAULT '',
            detail TEXT NOT NULL DEFAULT '',
            result TEXT NOT NULL DEFAULT 'ok'
        );
        CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit(id);
        """
    )


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS).hex()


def _validate_password(password: Any) -> str:
    if not isinstance(password, str) or not (MIN_PASSWORD <= len(password) <= MAX_PASSWORD):
        raise ValueError(f"密码长度需在 {MIN_PASSWORD}–{MAX_PASSWORD} 个字符之间。")
    return password


def _validate_username(username: Any) -> str:
    value = str(username or "").strip()
    if not USERNAME_RE.fullmatch(value):
        raise ValueError("用户名仅允许字母、数字、下划线、点和连字符，3–32 字符，且以字母或数字开头。")
    return value


def _validate_role(role: Any) -> str:
    value = str(role or "").strip().lower()
    if value not in ROLES:
        raise ValueError("角色必须是 viewer、engineer 或 admin。")
    return value


def _validate_display_name(value: Any) -> str:
    text = str(value or "").strip()
    if len(text) > DISPLAY_NAME_MAX:
        raise ValueError(f"显示名称最多 {DISPLAY_NAME_MAX} 个字符。")
    return text


def _user_public(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    return {
        "username": data["username"],
        "display_name": data.get("display_name") or data["username"],
        "role": data["role"],
        "role_label": ROLE_LABELS.get(data["role"], data["role"]),
        "disabled": bool(data.get("disabled", 0)),
        "created_at": data.get("created_at", ""),
        "updated_at": data.get("updated_at", ""),
    }


def _active_admin_count(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND disabled = 0").fetchone()
    return int(row["n"])


def _audit(conn: sqlite3.Connection, username: str, action: str, target: str = "", detail: str = "", result: str = "ok") -> None:
    conn.execute(
        "INSERT INTO audit (ts, username, action, target, detail, result) VALUES (?, ?, ?, ?, ?, ?)",
        (_now_iso(), username or "anonymous", action, target, detail[:1000], result[:100]),
    )


def audit(username: str, action: str, target: str = "", detail: str = "", result: str = "ok") -> None:
    conn = _connect()
    try:
        _audit(conn, username, action, target, detail, result)
        conn.commit()
    finally:
        conn.close()


def list_audit(limit: int = 200) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 2000))
    conn = _connect()
    try:
        rows = conn.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def status() -> dict[str, Any]:
    conn = _connect()
    try:
        count = int(conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"])
        return {
            "configured": count > 0,
            "user_count": count,
            "roles": [{"role": role, "label": ROLE_LABELS[role]} for role in ROLES],
            "bootstrap_hint": "python -m planttrace user create admin --role admin",
        }
    finally:
        conn.close()


def list_users() -> list[dict[str, Any]]:
    conn = _connect()
    try:
        rows = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
        return [_user_public(row) for row in rows]
    finally:
        conn.close()


def create_user(username: str, password: str, role: str = "viewer", display_name: str = "", actor: str = "cli") -> dict[str, Any]:
    username = _validate_username(username)
    role = _validate_role(role)
    display_name = _validate_display_name(display_name) or username
    password = _validate_password(password)
    salt = secrets.token_hex(16)
    password_hash = _hash_password(password, salt)
    now = _now_iso()
    conn = _connect()
    try:
        try:
            conn.execute(
                "INSERT INTO users (username, display_name, role, password_hash, password_salt, disabled, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
                (username, display_name, role, password_hash, salt, now, now),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"用户名已存在：{username}") from None
        _audit(conn, actor, "user_create", username, f"role={role}")
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)).fetchone()
        return _user_public(row)
    finally:
        conn.close()


def authenticate(username: str, password: str) -> dict[str, Any] | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (str(username or "").strip(),)).fetchone()
        if row is None or int(row["disabled"]) or not isinstance(password, str):
            return None
        expected = _hash_password(password, row["password_salt"])
        if not hmac.compare_digest(expected, row["password_hash"]):
            return None
        return _user_public(row)
    finally:
        conn.close()


def create_session(username: str) -> dict[str, Any] | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)).fetchone()
        if row is None or int(row["disabled"]):
            return None
        now = int(time.time())
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        ttl = _session_ttl()
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token_hash, row["id"], now, now + ttl),
        )
        conn.commit()
        return {"token": token, "user": _user_public(row), "expires_at": now + ttl, "max_age": ttl}
    finally:
        conn.close()


def get_user_by_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    token_hash = hashlib.sha256(str(token).encode("utf-8")).hexdigest()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT u.*, s.expires_at AS session_expires_at FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
            (token_hash,),
        ).fetchone()
        if row is None:
            return None
        now = int(time.time())
        if int(row["session_expires_at"]) <= now or int(row["disabled"]):
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            conn.commit()
            return None
        return _user_public(row)
    finally:
        conn.close()


def revoke_session(token: str | None) -> None:
    if not token:
        return
    token_hash = hashlib.sha256(str(token).encode("utf-8")).hexdigest()
    conn = _connect()
    try:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        conn.commit()
    finally:
        conn.close()


def revoke_user_sessions(username: str) -> int:
    conn = _connect()
    try:
        row = conn.execute("SELECT id FROM users WHERE username = ? COLLATE NOCASE", (username,)).fetchone()
        if row is None:
            return 0
        cursor = conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
        conn.commit()
        return int(cursor.rowcount)
    finally:
        conn.close()


def update_user(
    username: str,
    *,
    role: str | None = None,
    display_name: str | None = None,
    disabled: bool | None = None,
    password: str | None = None,
    actor: str = "cli",
) -> dict[str, Any]:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)).fetchone()
        if row is None:
            raise ValueError(f"用户不存在：{username}")
        new_role = row["role"] if role is None else _validate_role(role)
        new_name = row["display_name"] if display_name is None else _validate_display_name(display_name) or row["display_name"]
        new_disabled = int(row["disabled"]) if disabled is None else int(bool(disabled))
        if row["role"] == "admin" and int(row["disabled"]) == 0 and (new_role != "admin" or new_disabled):
            if _active_admin_count(conn) <= 1:
                raise ValueError("不能降级、禁用或删除最后一个启用的管理员。")
        if password is not None:
            password = _validate_password(password)
            salt = secrets.token_hex(16)
            password_hash = _hash_password(password, salt)
            conn.execute(
                "UPDATE users SET display_name = ?, role = ?, disabled = ?, password_hash = ?, password_salt = ?, updated_at = ? WHERE id = ?",
                (new_name, new_role, new_disabled, password_hash, salt, _now_iso(), row["id"]),
            )
        else:
            conn.execute(
                "UPDATE users SET display_name = ?, role = ?, disabled = ?, updated_at = ? WHERE id = ?",
                (new_name, new_role, new_disabled, _now_iso(), row["id"]),
            )
        if new_disabled or password is not None:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
        _audit(conn, actor, "user_update", row["username"], f"role={new_role} disabled={new_disabled} password_reset={password is not None}")
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
        return _user_public(updated)
    finally:
        conn.close()


def delete_user(username: str, actor: str = "cli") -> dict[str, Any]:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)).fetchone()
        if row is None:
            raise ValueError(f"用户不存在：{username}")
        if row["role"] == "admin" and int(row["disabled"]) == 0 and _active_admin_count(conn) <= 1:
            raise ValueError("不能降级、禁用或删除最后一个启用的管理员。")
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
        conn.execute("DELETE FROM users WHERE id = ?", (row["id"],))
        _audit(conn, actor, "user_delete", row["username"])
        conn.commit()
        return {"ok": True, "username": row["username"]}
    finally:
        conn.close()
