from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

from .utils import PROJECT_ROOT, exports_root
from .viewmodel import build_report_data


WEB_DIR = PROJECT_ROOT / "planttrace" / "web"


def generate_report(
    out_path: str | Path | None = None,
    asset_id: str | None = None,
    workspace_id: str | None = None,
) -> Path:
    data = build_report_data(workspace_id=workspace_id)
    if asset_id:
        data.setdefault("asset", {})["asset_id"] = asset_id
    index = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    workspace_meta = (
        '<meta name="planttrace-workspace" content="'
        + escape(str(data.get("workspace_id", "")), quote=True)
        + '">'
    )
    index = index.replace("<head>", "<head>\n  " + workspace_meta, 1)
    styles = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    charts = (WEB_DIR / "charts.js").read_text(encoding="utf-8")
    app = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/")
    data_script = (
        "<script>\n"
        "window.__PLANTRACE_DATA__ = " + payload + ";\n"
        "window.__PLANTRACE_STATIC__ = true;\n"
        "</script>\n"
    )
    index = index.replace(
        '<link rel="stylesheet" href="/static/styles.css">',
        "<style>\n" + styles + "\n</style>",
    )
    index = index.replace(
        '<script src="/static/charts.js"></script>',
        data_script + "<script>\n" + charts + "\n</script>",
    )
    index = index.replace(
        '<script src="/static/app.js"></script>',
        "<script>\n" + app + "\n</script>",
    )
    out_path = Path(out_path) if out_path else exports_root() / "report" / "index.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(index, encoding="utf-8")
    return out_path
