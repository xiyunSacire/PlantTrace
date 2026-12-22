from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import auth
from .agents import LLMConfigError, LLMResponseError
from .bench import run_bench
from .builder import build_from_manifest
from .calibration import run_calibration, write_calibration_report
from .core import generate_run_id, list_tasks, load_task, load_task_for_meta, load_task_with_path, run_task
from .export import export_bench, export_dataset
from .ingest import ingest_file
from .report import generate_report
from .reviews import HUMAN_LABEL_LABELS, RESOLUTION_LABELS, load_reviews, replay_all, summarize_cases, validate_reviews
from .server import serve
from .utils import PROJECT_ROOT, exports_root, read_json, runs_root, write_json
from .verify import verify_run
from .viewmodel import get_workspace, workspace_tasks


def _configure_stdout() -> None:
    # Keep the platform's console encoding on Windows; forcing UTF-8 on a
    # GBK console causes garbled Chinese output.
    if sys.platform != "win32" and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _print_verification(result: dict[str, Any]) -> None:
    passed = result.get("passed")
    total = len(result.get("checks", []))
    ok = sum(1 for item in result.get("checks", []) if item.get("passed"))
    print(f"验证结果：{'通过' if passed else '未通过'}（{ok}/{total} 项检查）")
    for item in result.get("checks", []):
        if not item.get("passed"):
            detail = f" - {item['detail']}" if item.get("detail") else ""
            print(f"  [FAIL] {item['name']}{detail}")


def cmd_build(args: argparse.Namespace) -> int:
    result = build_from_manifest(
        args.manifest,
        tasks_dir=args.tasks_dir,
        reference_dir=args.reference_dir,
    )
    print(f"已从 manifest 生成 {len(result['tasks'])} 个任务：")
    for task_id in result["tasks"]:
        print(f"  - {task_id}")
    print(f"任务目录：{result['tasks_dir']}")
    print(f"参考目录：{result['reference_dir']}")
    return 0


def cmd_calibrate(args: argparse.Namespace) -> int:
    workspace = getattr(args, "workspace", None)
    if workspace:
        entry = get_workspace(workspace)
        report = run_calibration(workspace_tasks(entry["workspace_id"]), workspace_id=entry["workspace_id"])
        default_ws = get_workspace(None)["workspace_id"]
        if args.out:
            out_path = Path(args.out)
        elif entry["workspace_id"] == default_ws:
            out_path = None
        else:
            out_path = PROJECT_ROOT / "exports" / "calibration" / f"calibration_report_{entry['workspace_id']}.json"
    else:
        report = run_calibration(workspace_id=get_workspace(None)["workspace_id"])
        out_path = Path(args.out) if args.out else None
    path = write_calibration_report(report, out_path)
    print("评分校准结果：")
    for item in report["tasks"]:
        line = []
        for case in report["cases"]:
            result = item["cases"][case]
            line.append(f"{case}={'PASS' if result['passed'] else 'FAIL'}({result['score']:.2f})")
        print(f"  {item['task_id']}: " + "  ".join(line))
    print(f"校准报告：{path}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    path = generate_report(out_path=args.out, asset_id=args.asset, workspace_id=args.workspace)
    print(f"已生成静态报告：{path}")
    return 0


def cmd_ui(args: argparse.Namespace) -> int:
    serve(host=args.host, port=args.port)
    return 0


def _read_password(value: str | None) -> str:
    if value:
        return value
    env_value = os.environ.get("PLANTRACE_USER_PASSWORD")
    if env_value:
        return env_value
    password = getpass.getpass("密码（至少 8 位）: ")
    confirm = getpass.getpass("再次输入密码: ")
    if password != confirm:
        raise ValueError("两次输入的密码不一致。")
    return password


def cmd_user(args: argparse.Namespace) -> int:
    command = args.user_command
    if command == "create":
        password = _read_password(args.password)
        user = auth.create_user(
            args.username,
            password,
            role=args.role,
            display_name=args.display_name or "",
        )
        print(f"已创建用户：{user['username']}（{user['role']}）")
        return 0
    if command == "list":
        users = auth.list_users()
        if not users:
            print("尚无用户。请先创建管理员：python -m planttrace user create admin --role admin")
            return 0
        print(f"{'username':24} {'role':10} {'enabled':8} 显示名称")
        print("-" * 70)
        for user in users:
            print(f"{user['username']:24} {user['role']:10} {str(not user['disabled']):8} {user['display_name']}")
        return 0
    if command == "set-role":
        updated = auth.update_user(args.username, role=args.role)
        print(f"已更新 {updated['username']} 角色为 {updated['role']}")
        return 0
    if command == "display-name":
        updated = auth.update_user(args.username, display_name=args.display_name)
        print(f"已更新 {updated['username']} 显示名称为 {updated['display_name']}")
        return 0
    if command == "reset-password":
        updated = auth.update_user(args.username, password=_read_password(args.password))
        print(f"已重置 {updated['username']} 的密码；其现有会话已失效。")
        return 0
    if command == "disable":
        updated = auth.update_user(args.username, disabled=True)
        print(f"已禁用 {updated['username']}；其现有会话已失效。")
        return 0
    if command == "enable":
        updated = auth.update_user(args.username, disabled=False)
        print(f"已启用 {updated['username']}。")
        return 0
    if command == "delete":
        result = auth.delete_user(args.username)
        print(f"已删除用户 {result['username']}。")
        return 0
    raise SystemExit(f"unknown user command: {command}")


def cmd_audit(args: argparse.Namespace) -> int:
    rows = auth.list_audit(limit=args.limit)
    if not rows:
        print("审计日志为空。")
        return 0
    for row in rows:
        print(f"{row['ts']} {row['username'] or '-':16} {row['action']:18} {row['target']:24} {row['result']} {row['detail'][:80]}")
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    entry = get_workspace(args.workspace)
    result = ingest_file(
        entry,
        args.file,
        args.kind,
        args.format,
        align_manifest=args.align,
        rebuild=not args.no_rebuild,
    )
    print(f"已接入 {result['kind']}：{result['records_received']} 条（{result['format']}）")
    print(f"工作空间：{result['workspace_id']}；工作空间数据：{result['summary']}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    workspace = getattr(args, "workspace", None)
    tasks = workspace_tasks(workspace) if workspace else list_tasks()
    if not tasks:
        print("没有找到任务。")
        return 1
    print(f"{'task_id':36} {'难度':8} {'类型':24} 标题")
    print("-" * 110)
    for task in tasks:
        print(
            f"{task['task_id']:36} {task.get('difficulty', ''):8} "
            f"{task.get('task_type', ''):24} {task.get('title', '')}"
        )
    return 0


def _workspace_task(workspace_id: str, task_id: str) -> tuple[dict[str, Any], Path]:
    entry = get_workspace(workspace_id)
    tasks_dir = Path(entry["tasks_dir"])
    for candidate in (tasks_dir / f"{task_id}.json", tasks_dir / task_id):
        if candidate.is_file():
            return read_json(candidate), candidate
    raise FileNotFoundError(f"task not found in workspace {workspace_id}: {task_id}")


def cmd_show(args: argparse.Namespace) -> int:
    if getattr(args, "workspace", None):
        task, _ = _workspace_task(args.workspace, args.task_id)
    else:
        task = load_task(args.task_id)
    print(json.dumps(task, ensure_ascii=False, indent=2))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    if getattr(args, "workspace", None):
        task, task_path = _workspace_task(args.workspace, args.task_id)
    else:
        task, task_path = load_task_with_path(args.task_id)
    runs_dir = Path(args.runs_dir) if args.runs_dir else runs_root()
    run_id = args.run_id or generate_run_id(task["task_id"])
    run_dir = runs_dir / run_id
    try:
        result = run_task(task, run_dir, agent_name=args.agent, task_path=task_path)
    except (LLMConfigError, LLMResponseError) as exc:
        print(f"LLM 运行失败：{exc}")
        return 1
    print(f"任务：{task['task_id']} - {task.get('title', '')}")
    print(f"运行目录：{run_dir}")
    _print_verification(result)
    return 0 if result.get("passed") else 1


def cmd_verify(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    meta = read_json(run_dir / "run_meta.json")
    task = load_task_for_meta(meta, run_dir)
    result = verify_run(run_dir, task)
    _print_verification(result)
    return 0 if result.get("passed") else 1


def cmd_export(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    exports_dir = Path(args.exports_dir) if args.exports_dir else exports_root()
    if args.format == "dataset":
        path = export_dataset(run_dir, exports_dir)
    else:
        path = export_bench(run_dir, exports_dir)
    print(f"已导出 {args.format}：{path}")
    return 0


def cmd_baseline(args: argparse.Namespace) -> int:
    if not args.allow_real:
        print("多模型基线会向真实模型发起请求（可能产生费用）。确认请加 --allow-real。")
        return 2
    from .baseline import load_profiles, run_baseline

    profiles = load_profiles(args.profiles)
    tasks = None
    if args.tasks:
        wanted = [item.strip() for item in args.tasks.split(",") if item.strip()]
        tasks = []
        for task_id in wanted:
            try:
                tasks.append(load_task(task_id))
            except FileNotFoundError:
                print(f"未知任务：{task_id}")
                return 1
    summary = run_baseline(
        profiles,
        tasks,
        include_reference=not args.no_reference,
        session_id=args.session_id,
        runs_dir=args.runs_dir,
        exports_dir=args.exports_dir,
        print_progress=True,
        retry_failed=args.retry_failed,
    )
    print("\n基线结果：")
    for profile in summary["profiles"]:
        tokens = profile.get("tokens", {})
        print(
            f"  {profile['name']} ({profile.get('model')}): "
            f"{profile['passed']}/{profile['tasks_total']} passed, "
            f"tokens prompt={tokens.get('prompt_tokens', 0)} completion={tokens.get('completion_tokens', 0)} "
            f"reasoning={tokens.get('reasoning_tokens', 0)}"
        )
    print(f"会话目录：{summary['runs_dir']}")
    print(f"基线报告：{Path(summary['export_dir']) / 'baseline.md'}")
    return 0


def cmd_reviews(args: argparse.Namespace) -> int:
    report = load_reviews()
    errors = validate_reviews(report)
    if errors:
        print("失败案例复核文件校验失败：")
        for error in errors:
            print(f"  - {error}")
        return 1
    cases = report.get("cases", [])
    summary = summarize_cases(cases)
    print(f"失败案例复核：{summary['cases_total']} 条（可重放 {summary['replayable_total']} 条）")
    print(f"复核状态：{report.get('review_status')}；复核方式：{report.get('reviewed_by')}")
    if report.get("review_status") == "confirmed":
        print(f"确认信息：{report.get('confirmed_by')} @ {report.get('confirmed_at')}")
    print("按初判标签：" + "、".join(f"{HUMAN_LABEL_LABELS.get(k, k)}={v}" for k, v in summary["by_human_label"].items()))
    print("按处置：" + "、".join(f"{RESOLUTION_LABELS.get(k, k)}={v}" for k, v in summary["by_resolution"].items()))
    for case in cases:
        replay_flag = "可重放" if case.get("replayable") else "仅记录"
        print(
            f"  {case['case_id']} | {case['task_id']} | {case['profile']} | "
            f"{HUMAN_LABEL_LABELS.get(case['human_label'], case['human_label'])} | "
            f"{RESOLUTION_LABELS.get(case['resolution'], case['resolution'])} | {replay_flag}"
        )
    if args.replay:
        results = replay_all(report, work_dir=args.work_dir)
        print("\n重放验证（ReferenceAgent 环境 + 历史失败输出 -> 验证器应拒绝）：")
        all_ok = True
        for result in results:
            if result.get("match"):
                print(f"  [OK] {result['case_id']} 被拒绝，失败检查 {len(result['failed_checks'])} 项")
            else:
                all_ok = False
                print(f"  [MISMATCH] {result['case_id']} -> {result}")
        print(f"重放 {len(results)} 条，全部按预期拒绝：{all_ok}")
        return 0 if all_ok else 1
    return 0


def cmd_bench_run(args: argparse.Namespace) -> int:
    try:
        outcome = run_bench(
            args.bench_dir,
            run_dir=None,
            agent_name=args.agent,
            runs_dir=args.runs_dir,
        )
    except (LLMConfigError, LLMResponseError) as exc:
        print(f"LLM 运行失败：{exc}")
        return 1
    except FileNotFoundError as exc:
        print(str(exc))
        return 1
    print(f"Bench 任务：{outcome['task_id']}")
    print(f"运行目录：{outcome['run_dir']}")
    _print_verification(outcome["result"])
    return 0 if outcome["result"].get("passed") else 1


def cmd_demo(args: argparse.Namespace) -> int:
    entry = get_workspace(getattr(args, "workspace", None))
    workspace_id = entry["workspace_id"]
    tasks = workspace_tasks(workspace_id)
    if not tasks:
        print("没有找到任务。")
        return 1
    runs_dir = Path(args.runs_dir) if args.runs_dir else runs_root()
    exports_dir = Path(args.exports_dir) if args.exports_dir else exports_root()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    session_dir = runs_dir / f"demo_{workspace_id}_{stamp}"
    session_dir.mkdir(parents=True, exist_ok=False)
    print(f"工作空间：{workspace_id}")

    rows: list[dict[str, Any]] = []
    all_passed = True
    for task in tasks:
        run_dir = session_dir / task["task_id"]
        try:
            result = run_task(task, run_dir, agent_name=args.agent)
        except (LLMConfigError, LLMResponseError) as exc:
            print(f"[FAIL] {task['task_id']} - {task.get('title', '')}: {exc}")
            all_passed = False
            if (run_dir / "run_meta.json").exists():
                meta = read_json(run_dir / "run_meta.json")
                meta["demo_session"] = session_dir.name
                write_json(run_dir / "run_meta.json", meta)
            rows.append(
                {
                    "task_id": task["task_id"],
                    "title": task.get("title"),
                    "passed": False,
                    "checks": "0/0",
                    "run_dir": str(run_dir),
                    "dataset": None,
                    "bench": None,
                    "error": str(exc),
                }
            )
            continue
        all_passed = all_passed and bool(result.get("passed"))
        meta = read_json(run_dir / "run_meta.json")
        meta["demo_session"] = session_dir.name
        write_json(run_dir / "run_meta.json", meta)
        dataset_path = export_dataset(run_dir, exports_dir) if result.get("passed") else None
        bench_path = export_bench(run_dir, exports_dir) if result.get("passed") else None
        rows.append(
            {
                "task_id": task["task_id"],
                "title": task.get("title"),
                "passed": bool(result.get("passed")),
                "checks": f"{sum(1 for c in result.get('checks', []) if c.get('passed'))}/{len(result.get('checks', []))}",
                "run_dir": str(run_dir),
                "dataset": str(dataset_path) if dataset_path else None,
                "bench": str(bench_path) if bench_path else None,
            }
        )
        print(f"[{'PASS' if result.get('passed') else 'FAIL'}] {task['task_id']} - {task.get('title', '')}")

    write_json(
        session_dir / "demo_summary.json",
        {
            "session": str(session_dir),
            "workspace_id": workspace_id,
            "exported_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "all_passed": all_passed,
            "tasks": rows,
        },
    )
    print("\nDemo 结果：")
    for row in rows:
        print(
            f"  {row['task_id']}: {'通过' if row['passed'] else '失败'}  "
            f"(checks {row['checks']})  run={row['run_dir']}"
        )
    print(f"\n会话目录：{session_dir}")
    print(f"数据集导出目录：{exports_dir / 'dataset'}")
    print(f"Benchmark 导出目录：{exports_dir / 'bench'}")
    return 0 if all_passed else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="planttrace", description="PlantTrace demo: resetable equipment health analysis tasks")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list", help="列出任务")
    p.add_argument("--workspace", default=None, help="工作空间 ID；默认 cnc_demo 的全局任务")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("report", help="生成可离线打开的设备数据 HTML 报告")
    p.add_argument("--out", default=None, help="输出 HTML 路径，默认 exports/report/index.html")
    p.add_argument("--asset", default=None, help="设备 ID")
    p.add_argument("--workspace", default=None, help="工作空间 ID；默认 cnc_demo")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("ui", help="启动本地 Web UI")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_ui)

    p = sub.add_parser("build", help="从 workspace manifest 生成任务包与参考答案")
    p.add_argument("--manifest", required=True, help="workspace_manifest.json 路径")
    p.add_argument("--tasks-dir", default=None)
    p.add_argument("--reference-dir", default=None)
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("calibrate", help="运行正例/替代解/错例/部分完成评分校准")
    p.add_argument("--out", default=None)
    p.add_argument("--workspace", default=None, help="工作空间 ID；默认 cnc_demo")
    p.set_defaults(func=cmd_calibrate)

    p = sub.add_parser("show", help="查看任务定义")
    p.add_argument("task_id")
    p.add_argument("--workspace", default=None, help="工作空间 ID；默认从项目根任务目录读取")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("run", help="重置工作空间、运行基线 Agent 并验证")
    p.add_argument("task_id")
    p.add_argument("--workspace", default=None, help="工作空间 ID；默认从项目根任务目录读取")
    p.add_argument("--run-id", default=None)
    p.add_argument("--agent", default="reference", choices=["reference", "llm", "llm_loop"])
    p.add_argument("--runs-dir", default=None)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("verify", help="重新验证一次运行")
    p.add_argument("run_dir")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("export", help="导出已通过验证的轨迹或固定任务的 Benchmark")
    p.add_argument("run_dir")
    p.add_argument("--format", choices=["dataset", "bench"], required=True)
    p.add_argument("--exports-dir", default=None)
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("demo", help="跑通全部示例任务并导出 Dataset/Bench")
    p.add_argument("--workspace", default=None, help="工作空间 ID；默认 cnc_demo")
    p.add_argument("--runs-dir", default=None)
    p.add_argument("--exports-dir", default=None)
    p.add_argument("--agent", default="reference", choices=["reference", "llm", "llm_loop"])
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("user", help="管理本地用户、角色与密码（多用户）")
    user_sub = p.add_subparsers(dest="user_command", required=True)
    up = user_sub.add_parser("create", help="创建用户")
    up.add_argument("username")
    up.add_argument("--role", choices=list(auth.ROLES), default="viewer")
    up.add_argument("--display-name", default="")
    up.add_argument("--password", default=None, help="不推荐；也可用 PLANTRACE_USER_PASSWORD 或交互输入")
    up.set_defaults(func=cmd_user)
    up = user_sub.add_parser("list", help="列出用户")
    up.set_defaults(func=cmd_user)
    up = user_sub.add_parser("set-role", help="修改角色")
    up.add_argument("username")
    up.add_argument("--role", choices=list(auth.ROLES), required=True)
    up.set_defaults(func=cmd_user)
    up = user_sub.add_parser("display-name", help="修改显示名称")
    up.add_argument("username")
    up.add_argument("display_name")
    up.set_defaults(func=cmd_user)
    up = user_sub.add_parser("reset-password", help="重置密码并撤销该用户会话")
    up.add_argument("username")
    up.add_argument("--password", default=None)
    up.set_defaults(func=cmd_user)
    up = user_sub.add_parser("disable", help="禁用用户")
    up.add_argument("username")
    up.set_defaults(func=cmd_user)
    up = user_sub.add_parser("enable", help="启用用户")
    up.add_argument("username")
    up.set_defaults(func=cmd_user)
    up = user_sub.add_parser("delete", help="删除用户")
    up.add_argument("username")
    up.set_defaults(func=cmd_user)

    p = sub.add_parser("audit", help="查看本地登录、权限与数据变更审计日志")
    p.add_argument("--limit", type=int, default=200)
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("ingest", help="将工厂 CSV/JSONL 数据接入当前工作空间")
    p.add_argument("--workspace", default=None, help="工作空间 ID；默认 cnc_demo")
    p.add_argument("--kind", choices=["logs", "maintenance"], required=True)
    p.add_argument("--file", required=True, help="CSV 或 JSONL 文件路径")
    p.add_argument("--format", choices=["csv", "jsonl", "json"], default=None)
    p.add_argument("--align", action="store_true", help="将任务周期对齐到接入数据日期范围")
    p.add_argument("--no-rebuild", action="store_true", help="只写入和校验，不重建任务/参考")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("reviews", help="查看并重放真实失败案例的人工复核记录")
    p.add_argument("--replay", action="store_true", help="用 ReferenceAgent 环境 + 历史失败输出重放验证器")
    p.add_argument("--work-dir", default=None, help="重放临时目录（默认 runs/_review_replay，结束清理）")
    p.set_defaults(func=cmd_reviews)

    p = sub.add_parser("bench", help="运行/验证自包含的 Bench 目录（可复制到任意位置）")
    bench_sub = p.add_subparsers(dest="bench_command", required=True)
    bp = bench_sub.add_parser("run", help="在 bench 目录上运行 Agent 并验证")
    bp.add_argument("bench_dir")
    bp.add_argument("--agent", default="reference", choices=["reference", "llm", "llm_loop"])
    bp.add_argument("--runs-dir", default=None)
    bp.set_defaults(func=cmd_bench_run)
    bp = bench_sub.add_parser("verify", help="重新验证一次 bench 运行")
    bp.add_argument("run_dir")
    bp.set_defaults(func=cmd_verify)

    p = sub.add_parser("baseline", help="多模型基线：按 profile 跑任务并汇总失败分类")
    p.add_argument("--profiles", default=None, help="profile JSON 路径，默认 configs/llm_profiles.json")
    p.add_argument("--session-id", default=None)
    p.add_argument("--tasks", default=None, help="逗号分隔的 task_id；默认全部")
    p.add_argument("--runs-dir", default=None)
    p.add_argument("--exports-dir", default=None)
    p.add_argument("--no-reference", action="store_true", help="不包含离线 ReferenceAgent 对照")
    p.add_argument("--allow-real", action="store_true", help="确认调用真实模型（会产生费用）")
    p.add_argument("--retry-failed", action="store_true", help="在同一会话中只重跑未通过的项；已通过项保留")
    p.set_defaults(func=cmd_baseline)

    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
