from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = PROJECT_ROOT / "tasks"
REFERENCE_DIR = PROJECT_ROOT / "reference"
WORKSPACES_DIR = PROJECT_ROOT / "workspaces"


def runs_root() -> Path:
    return Path(os.environ.get("PLANTRACE_RUNS_DIR", str(PROJECT_ROOT / "runs")))


def exports_root() -> Path:
    return Path(os.environ.get("PLANTRACE_EXPORTS_DIR", str(PROJECT_ROOT / "exports")))


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Any:
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSONL: {exc}") from exc
    return rows


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_text(path: Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def file_hashes(root: Path) -> dict[str, str]:
    root = Path(root)
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            result[path.relative_to(root).as_posix()] = sha256_file(path)
    return result


def copy_snapshot(snapshot: Path, dest: Path) -> None:
    import shutil

    if dest.exists():
        raise FileExistsError(f"refusing to overwrite existing workspace: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(snapshot, dest)


def resolve_project_path(value: str | Path) -> Path:
    return (PROJECT_ROOT / value).resolve() if not Path(value).is_absolute() else Path(value)


def workspace_id_from_snapshot(value: str | Path | None) -> str | None:
    """Derive a workspace id from a ``workspaces/<id>/snapshot`` style path."""
    if not value:
        return None
    parts = Path(value).as_posix().split("/")
    if "workspaces" not in parts:
        return None
    index = parts.index("workspaces")
    if index + 1 < len(parts) and parts[index + 1]:
        return parts[index + 1]
    return None
