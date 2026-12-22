/* PlantTrace front-end: works with the local API or embedded static report data. */
(function () {
  "use strict";

  const STATIC = !!window.__PLANTRACE_STATIC__;
  const EMBEDDED = window.__PLANTRACE_DATA__ || null;
  const C = window.PlantTraceCharts;
  const esc = C.esc;
  const pct = C.pct;

  const state = {
    data: null,
    view: "overview",
    mode: "asset",
    workspace: null,
    taskId: null,
    runKey: null,
    runDetail: null,
    loading: false,
    dataFilter: "session",
    dataPage: 1,
    entry: null,
    entryResult: null,
    assetAdd: null,
    assetEdit: null,
    assetNotice: null,
    user: null
  };

  const $ = (selector, root) => (root || document).querySelector(selector);
  const app = () => $("#app");

  function toast(message, isError) {
    const el = $("#toast");
    if (!el) return;
    el.textContent = message;
    el.className = "toast" + (isError ? " error" : "");
    el.classList.remove("hidden");
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => el.classList.add("hidden"), 4200);
  }

  async function api(path, options) {
    const init = Object.assign({ headers: { "Content-Type": "application/json" } }, options || {});
    const response = await fetch(path, init);
    let data = null;
    try {
      data = await response.json();
    } catch (e) {
      throw new Error("服务返回了非 JSON 响应（HTTP " + response.status + "）");
    }
    if (!response.ok) {
      const error = new Error(data && (data.error || data.detail) ? (data.error || data.detail) : ("HTTP " + response.status));
      error.status = response.status;
      error.data = data;
      throw error;
    }
    return data;
  }

  function withWorkspace(path) {
    if (STATIC || !state.workspace) return path;
    return path + (path.indexOf("?") >= 0 ? "&" : "?") + "workspace=" + encodeURIComponent(state.workspace);
  }

  async function loadData() {
    if (EMBEDDED) {
      state.data = EMBEDDED;
      if (!state.workspace) {
        state.workspace = EMBEDDED.workspace_id || (EMBEDDED.overview && EMBEDDED.overview.workspace_id) || null;
      }
      return;
    }
    const [overview, asset, tasks, runs, calibration, data, settings, entryOptions, assetAdmin] = await Promise.all([
      api(withWorkspace("/api/overview")),
      api(withWorkspace("/api/asset")),
      api(withWorkspace("/api/tasks")),
      api(withWorkspace("/api/runs")),
      api(withWorkspace("/api/calibration")),
      api(withWorkspace("/api/data")),
      api(withWorkspace("/api/settings")),
      api(withWorkspace("/api/entry-options")),
      api("/api/asset-admin")
    ]);
    state.data = { overview, asset, tasks, runs, calibration, data, settings, entryOptions, assetAdmin };
    state.workspace = overview.workspace_id || state.workspace;
    state.dataPage = 1;
  }

  function viewerRole() {
    return !!(state.user && state.user.role === "viewer");
  }

  function allowedViews() {
    if (STATIC || viewerRole()) return ["overview", "asset"];
    return state.mode === "developer"
      ? ["overview", "asset", "tasks", "runs", "calibration", "data", "entry", "assets", "settings"]
      : ["overview", "asset"];
  }

  function viewLabel(view) {
    return {
      overview: "概览",
      asset: "设备画像",
      tasks: "任务中心",
      runs: "运行记录",
      calibration: "评分校准",
      data: "数据与导出",
      entry: "运行记录录入",
      assets: "设备管理",
      settings: "设置"
    }[view] || view;
  }

  function renderNav() {
    const nav = $("#nav");
    if (!nav || !state.data) return;
    const views = allowedViews();
    nav.innerHTML = views.map((view) =>
      '<button type="button" class="' + (state.view === view ? "active" : "") + '" data-view="' + view + '">' + viewLabel(view) + "</button>"
    ).join("") + '<span class="nav-spacer"></span><span class="nav-note">' +
      (STATIC ? "静态报告 · 只读" : (state.mode === "developer" ? "开发者模式" : "展示模式")) + "</span>";
    nav.querySelectorAll("button[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.view = btn.getAttribute("data-view");
        if (state.view === "runs" && !state.runDetail && state.runKey && !STATIC) {
          loadRunDetail(state.runKey);
        }
        render();
      });
    });
  }

  function renderWorkspaceSelector() {
    const select = $("#workspace-select");
    if (!select || !state.data) return;
    const overview = state.data.overview || {};
    const workspaces = overview.workspaces || (state.data.settings && state.data.settings.workspaces) || [];
    select.disabled = STATIC || workspaces.length <= 1;
    const groups = {};
    workspaces.forEach((ws) => {
      const key = ws.class_name || "未分组";
      (groups[key] = groups[key] || []).push(ws);
    });
    select.innerHTML = Object.keys(groups).map((name) =>
      '<optgroup label="' + esc(name) + '">' + groups[name].map((ws) =>
        '<option value="' + esc(ws.workspace_id) + '">' +
        esc((ws.asset_name || ws.asset_id || ws.workspace_id) + " · " + (ws.asset_type_label || ws.asset_type || "")) +
        "</option>"
      ).join("") + "</optgroup>"
    ).join("");
    select.value = state.workspace || overview.workspace_id || "";
    select.onchange = switchWorkspace;
  }

  async function switchWorkspace() {
    if (STATIC) return;
    const select = $("#workspace-select");
    if (!select) return;
    state.workspace = select.value;
    state.taskId = null;
    state.runKey = null;
    state.runDetail = null;
    state.dataFilter = "session";
    state.dataPage = 1;
    state.entry = null;
    state.entryResult = null;
    state.assetAdd = null;
    state.assetEdit = null;
    state.assetNotice = null;
    if (state.view === "runs") state.view = "overview";
    try {
      await loadData();
      render();
      toast("已切换工作空间：" + state.workspace);
    } catch (err) {
      toast("切换失败：" + err.message, true);
    }
  }

  function updateTopbar() {
    renderWorkspaceSelector();
    const label = $("#mode-label");
    const toggle = $("#toggle-mode");
    const userLabel = $("#user-label");
    const logout = $("#logout-button");
    const readOnly = viewerRole();
    if (label) {
      if (STATIC) {
        label.textContent = "静态报告";
        label.className = "pill";
      } else if (readOnly) {
        label.textContent = "只读账户";
        label.className = "pill ok";
      } else {
        label.textContent = state.mode === "developer" ? "开发者模式" : "设备 / 值班经理视图";
        label.className = "pill " + (state.mode === "developer" ? "primary" : "ok");
      }
    }
    if (toggle) {
      toggle.textContent = state.mode === "developer" ? "设备 / 值班经理视图" : "开发者模式";
      toggle.disabled = readOnly || STATIC;
      toggle.style.display = (readOnly || STATIC) ? "none" : "";
    }
    if (userLabel) {
      if (STATIC || !state.user) {
        userLabel.textContent = "";
        userLabel.classList.add("hidden");
      } else {
        userLabel.textContent = (state.user.display_name || state.user.username) + " · " + (state.user.role_label || state.user.role);
        userLabel.classList.remove("hidden");
      }
    }
    if (logout) {
      logout.classList.toggle("hidden", STATIC || !state.user);
    }
  }

  function staticBanner() {
    return STATIC
      ? '<div class="static-banner">当前是静态 HTML 报告（只读）。需要运行任务或导出数据时，请在项目目录执行 <code>python -m planttrace ui</code>。</div>'
      : "";
  }

  function formatBytes(n) {
    if (n == null || !Number.isFinite(Number(n))) return "—";
    const value = Number(n);
    if (value < 1024) return value + " B";
    if (value < 1024 * 1024) return (value / 1024).toFixed(1) + " KB";
    return (value / 1024 / 1024).toFixed(2) + " MB";
  }

  const REVIEW_LABELS = {
    model_error: "模型真实错误",
    instruction_gap: "指令不充分",
    output_truncated: "输出截断",
    output_parse_error: "输出解析失败",
    environment_or_verifier: "环境或评分故障"
  };
  const RESOLUTION_TEXT = {
    fixed_prompt: "已补提示词",
    fixed_config: "已调整配置",
    kept_as_failure_sample: "保留为失败样例",
    needs_verifier_review: "需复核验证器"
  };

  function kpi(label, value, note) {
    return '<div class="kpi"><div class="kpi-label">' + esc(label) + '</div><div class="kpi-value">' +
      esc(value) + '</div>' + (note ? '<div class="kpi-note">' + esc(note) + '</div>' : "") + "</div>";
  }

  function statusBadge(passed, score, checksPassed, checksTotal) {
    if (passed === undefined || passed === null) return '<span class="badge">未运行</span>';
    if (passed) return '<span class="badge ok">通过 ' + esc(checksPassed + "/" + checksTotal) + "</span>";
    return '<span class="badge bad">未通过 ' + esc(checksPassed + "/" + checksTotal) + "</span>";
  }

  function renderOverview() {
    const data = state.data;
    const o = data.overview;
    const s = data.asset;
    const k = s.kpis || {};
    const tasks = o.tasks || [];
    const calibration = o.calibration_summary || {};
    const taskRows = tasks.map((task) =>
      "<tr><td><stable>" + esc(task.title) + "</stable><div class=\"muted-small\">" + esc(task.task_id) + "</div></td>" +
      "<td>" + esc(task.task_type) + "</td><td>" + esc(task.difficulty) + "</td>" +
      "<td>" + statusBadge(task.passed, task.score, task.checks_passed, task.checks_total) + "</td>" +
      '<td class="num">' + (task.score == null ? "—" : pct(task.score)) + "</td></tr>"
    ).join("");
    const parent = s.manager_summary || {};
    const talking = Array.isArray(parent.manager_talking_points) ? parent.manager_talking_points : [];
    const synthetic = o.workspace.synthetic !== false;
    return staticBanner() +
      '<div class="card hero"><div><h1>' + esc(o.workspace.title || "设备健康分析") + '</h1>' +
      '<div class="flex wrap gap-8"><span class="pill primary">' + esc(o.workspace.asset_type_label || o.workspace.asset_type) + '</span>' +
      '<span class="pill">' + esc(o.workspace.asset_name || "") + ' · ' + esc(o.workspace.asset_id || "") + '</span>' +
      (o.workspace.class_name ? '<span class="pill">' + esc(o.workspace.class_name) + '</span>' : "") +
      '<span class="pill ' + (synthetic ? "" : "ok") + '">' + (synthetic ? "合成数据 / Demo" : "公开数据 · " + esc(o.workspace.license || "")) + '</span></div>' +
      '<p class="muted" style="margin:12px 0 0">' + esc(o.asset_summary.summary || "") + '</p></div>' +
      '<div class="muted-small">最近会话<br><stable>' + esc(o.latest_session || "—") + '</stable></div></div>' +
      '<div class="section-title"><h2>关键指标</h2></div>' +
      '<div class="grid grid-4">' +
      kpi("总点检数", k.total_checks == null ? "—" : k.total_checks, "统计周期内") +
      kpi("整体通过率", pct(k.overall_pass_rate), "所有故障模式") +
      kpi("高风险故障模式", k.high_risk_count == null ? "—" : k.high_risk_count, "需要重点保养/复检") +
      kpi("未覆盖点检项", k.uncovered_mode_count == null ? "—" : k.uncovered_mode_count, "最近 14 天未保养/复检") +
      kpi("任务通过", (o.tasks_passed == null ? "—" : o.tasks_passed) + " / " + (o.tasks_total == null ? "—" : o.tasks_total), "最近一次会话") +
      kpi("距审核/保养", k.days_to_audit == null ? "—" : k.days_to_audit + " 天", "来自审核/保养日历") +
      "</div>" +
      '<div class="grid grid-2" style="margin-top:18px">' +
      '<div class="card"><h2>任务状态</h2><div class="table-wrap"><table class="table"><thead><tr><th>任务</th><th>类型</th><th>难度</th><th>状态</th><th class="num">score</th></tr></thead><tbody>' +
      (taskRows || '<tr><td colspan="5" class="muted">暂无任务运行结果</td></tr>') + "</tbody></table></div></div>" +
      '<div class="card"><h2>评分校准</h2>' +
      (calibration.available
        ? '<p><span class="badge ' + (calibration.all_ok ? "ok" : "warn") + '">' + (calibration.all_ok ? "四类案例符合预期" : "需要检查") + '</span></p><p class="muted">已覆盖 ' + esc(calibration.tasks_total || 0) + ' 个任务：positive / alternative 应通过，wrong / partial 应不通过。</p>'
        : '<div class="empty">尚未运行评分校准</div>') +
      (talking.length ? '<h3 style="margin-top:16px">本周摘要</h3><ul class="help-list">' + talking.slice(0, 4).map((item) => "<li>" + esc(item) + "</li>").join("") + "</ul>" : "") +
      "</div></div>";
  }

  function renderAsset() {
    const s = state.data.asset;
    const k = s.kpis || {};
    const statsById = {};
    (s.mode_stats || []).forEach((item) => { statsById[item.failure_mode_id] = item; });
    const health_indexItems = (s.mode_stats || []).map((item) => ({
      label: item.failure_mode_name,
      value: Number((s.health_index || {})[item.failure_mode_id] || 0)
    }));
    if (!health_indexItems.length) {
      Object.keys(s.health_index || {}).forEach((key) => health_indexItems.push({ label: key, value: Number(s.health_index[key] || 0) }));
    }
    const trendPoints = (s.health_trend || []).map((item) => {
      const values = Object.values(item.health_index || {}).map(Number).filter(Number.isFinite);
      const avg = values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0;
      return { label: item.date || "", value: avg };
    });
    const weakRows = (s.high_risk_modes || []).map((item) =>
      "<tr><td><stable>" + esc(item.failure_mode_name) + '</stable><div class="muted-small">' + esc(item.failure_mode_id) + "</div></td>" +
      '<td class="num">' + pct(item.pass_rate) + '</td><td class="num">' + esc(item.checks) + '</td><td class="num">' + esc(item.failed_count) + "</td>" +
      "<td>" + esc((item.evidence_dates || []).join("、")) + "</td></tr>"
    ).join("");
    const coverageRows = (s.uncovered_modes || []).map((item) =>
      '<div class="flex wrap gap-8" style="margin:8px 0"><span class="badge ' +
      (item.priority === "high" ? "bad" : (item.priority === "medium" ? "warn" : "")) + '">' + esc(item.priority || "—") + "</span>" +
      '<stable>' + esc(item.failure_mode_name) + "</stable>" +
      '<span class="muted-small">' + (item.last_performed ? ("上次保养/复检 " + esc(item.last_performed) + " · " + esc(item.days_since_maintenance) + " 天前") : "从未保养/复检") + "</span></div>"
    ).join("");
    const exam = s.audit_countdown || {};
    const parent = s.manager_summary || {};
    const talking = Array.isArray(parent.manager_talking_points) ? parent.manager_talking_points : [];
    const plan = s.maintenance_plan || {};
    return staticBanner() +
      '<div class="card profile-head"><div><h1>' + esc(s.asset_name || s.asset_id) + '</h1>' +
      '<div class="flex wrap gap-8"><span class="pill primary">' + esc(s.asset_type_label || s.asset_type) + '</span>' +
      '<span class="pill">' + esc(s.asset_id) + '</span>' +
      '<span class="pill">' + esc((s.period && (s.period.start + " 至 " + s.period.end)) || "") + '</span>' +
      (s.class_name ? '<span class="pill">' + esc(s.class_name) + '</span>' : "") +
      '<span class="pill ' + (s.synthetic === false ? "" : "ok") + '">' + (s.synthetic === false ? "公开数据 · " + esc(s.license || "") : "合成数据") + '</span></div>' +
      '<p class="muted" style="margin:12px 0 0">' + esc(k.summary || "") + '</p></div>' +
      '<div class="muted-small">数据来源<br><stable>' + esc(s.latest_session || "最近运行") + '</stable></div></div>' +
      '<div class="section-title"><h2>设备概况</h2></div>' +
      '<div class="grid grid-4">' +
      kpi("总点检数", k.total_checks == null ? "—" : k.total_checks) +
      kpi("整体通过率", pct(k.overall_pass_rate)) +
      kpi("高风险故障模式", k.high_risk_count == null ? "—" : k.high_risk_count) +
      kpi("未覆盖点检项", k.uncovered_mode_count == null ? "—" : k.uncovered_mode_count) +
      kpi("距审核/保养", k.days_to_audit == null ? "—" : k.days_to_audit + " 天") +
      "</div>" +
      '<div class="grid grid-2" style="margin-top:18px">' +
      '<div class="card"><h2>当前健康指数</h2><div class="chart">' + C.radar(health_indexItems, { title: "当前健康指数" }) + "</div></div>" +
      '<div class="card"><h2>每日平均健康指数</h2><div class="chart">' + C.lineChart(trendPoints, { title: "每日平均健康指数" }) +
      '<div class="chart-legend"><span><i class="legend-dot" style="background:#7c3aed"></i>平均健康指数</span></div></div></div>' +
      "</div>" +
      '<div class="card" style="margin-top:18px"><h2>故障模式 × 日期通过率</h2>' + C.heatmap(s.heatmap || {}) + "</div>" +
      '<div class="grid grid-2" style="margin-top:18px">' +
      '<div class="card"><h2>高风险故障模式</h2>' +
      (weakRows ? '<div class="table-wrap"><table class="table"><thead><tr><th>故障模式</th><th class="num">通过率</th><th class="num">点检</th><th class="num">异常点检</th><th>异常点检日期</th></tr></thead><tbody>' + weakRows + "</tbody></table></div>" : '<div class="empty">暂无高风险故障模式</div>') +
      "</div>" +
      '<div class="card"><h2>风险覆盖缺口</h2>' + (coverageRows || '<div class="empty">最近 14 天没有覆盖缺口</div>') + "</div>" +
      "</div>" +
      '<div class="card" style="margin-top:18px"><h2>7 天保养与点检计划</h2>' + C.planDays(plan.days || []) + "</div>" +
      '<div class="grid grid-2" style="margin-top:18px">' +
      '<div class="card"><h2>审核/保养倒计时</h2>' +
      (exam.audit_date ? '<div class="kpi-value">' + esc(exam.days_to_audit) + ' 天</div><p class="muted">' + esc(exam.audit_title || "") + ' · ' + esc(exam.audit_date) + '</p><p class="muted-small">可保养/复检 ' + esc(exam.maintenance_days_available) + ' 天 · 每天 ' + esc(exam.maintenance_minutes_per_day) + ' 分钟 · 共 ' + esc(exam.total_maintenance_minutes) + ' 分钟</p>' : '<div class="empty">暂无审核/保养数据</div>') +
      "</div>" +
      '<div class="card"><h2>值班经理摘要</h2>' +
      (talking.length ? '<ul class="help-list">' + talking.map((item) => "<li>" + esc(item) + "</li>").join("") + "</ul>" : '<div class="empty">暂无运行结果</div>') +
      (parent.summary ? '<p class="muted-small" style="margin-top:10px">' + esc(parent.summary) + "</p>" : "") +
      "</div></div>";
  }

  function renderTasks() {
    const tasks = state.data.tasks || [];
    if (!state.taskId || !tasks.some((t) => t.task_id === state.taskId)) {
      state.taskId = tasks.length ? tasks[0].task_id : null;
    }
    const active = tasks.find((t) => t.task_id === state.taskId) || null;
    const list = tasks.map((task) =>
      '<button type="button" class="task-item' + (task.task_id === state.taskId ? " active" : "") + '" data-task-id="' + esc(task.task_id) + '">' +
      "<span><stable>" + esc(task.title) + "</stable><small>" + esc(task.task_id) + " · " + esc(task.task_type) + " · " + esc(task.difficulty) + "</small></span>" +
      statusBadge(task.latest_passed, task.latest_score, task.latest_checks_passed, task.latest_checks_total) + "</button>"
    ).join("");
    const detail = active ? (
      '<div class="card task-detail"><div class="flex wrap gap-8"><h2 style="margin:0">' + esc(active.title) + '</h2><span class="badge primary">' + esc(active.task_type) + '</span></div>' +
      '<p class="muted-small">' + esc(active.task_id) + " · 设备 " + esc(active.asset_id) + " · 设备组 " + esc(active.asset_type) + " · 难度 " + esc(active.difficulty) + "</p>" +
      '<h3>任务指令</h3><div class="instruction">' + esc(active.instruction) + "</div>" +
      '<h3 style="margin-top:14px">输出文件</h3><ul class="help-list">' + (active.required_outputs || []).map((item) => "<li><code>" + esc(item) + "</code></li>").join("") + "</ul>" +
      '<h3>上下文文件</h3><ul class="help-list">' + (active.context_files || []).map((item) => "<li><code>" + esc(item) + "</code></li>").join("") + "</ul>" +
      '<h3>评分规则</h3><div class="code-block">' + esc(JSON.stringify(active.scoring || {}, null, 2)) + "</div>" +
      '<div class="flex wrap gap-8" style="margin-top:14px">' +
      '<button class="btn primary" type="button" data-action="run-reference" data-task="' + esc(active.task_id) + '"' + (STATIC ? " disabled" : "") + ">运行 ReferenceAgent</button>" +
      '<button class="btn" type="button" data-action="run-llm" data-task="' + esc(active.task_id) + '"' + (STATIC ? " disabled title=\"静态报告只读\"" : "") + ">调用真实 LLM（需确认）</button>" +
      '<button class="btn" type="button" data-action="run-llm-loop" data-task="' + esc(active.task_id) + '"' + (STATIC ? " disabled title=\"静态报告只读\"" : "") + ">工具循环 LLM（需确认）</button>" +
      (active.latest_run_key ? '<button class="btn ghost" type="button" data-action="open-run" data-run="' + esc(active.latest_run_key) + '">查看最近运行</button>' : "") +
      "</div>" + (active.latest_run_key ? '<p class="muted-small" style="margin-top:8px">最近运行：' + esc(active.latest_run_key) + "</p>" : "") +
      "</div>"
    ) : '<div class="card"><div class="empty">没有任务</div></div>';
    return staticBanner() +
      '<div class="grid" style="grid-template-columns:minmax(280px, .9fr) minmax(360px, 1.4fr)">' +
      '<div class="card"><h2>任务列表</h2><div class="task-list">' + list + "</div></div>" + detail + "</div>";
  }

  function renderRuns() {
    const runs = state.data.runs || [];
    const list = runs.map((run) =>
      '<button type="button" class="task-item' + (run.run_key === state.runKey ? " active" : "") + '" data-run-key="' + esc(run.run_key) + '">' +
      "<span><stable>" + esc(run.task_title || run.task_id) + "</stable><small>" + esc(run.agent || "") + " · " + esc(run.run_key) + "</small></span>" +
      statusBadge(run.passed, run.score, run.checks_passed, run.checks_total) + "</button>"
    ).join("");
    let detail = '<div class="card"><div class="empty">选择左侧运行查看详情</div></div>';
    if (state.runKey) {
      if (state.runDetail) {
        const d = state.runDetail;
        if (d.message) {
          detail = '<div class="card"><div class="empty">' + esc(d.message) + "</div></div>";
        } else {
          const v = d.verification || {};
          const checks = (v.checks || []).map((check) =>
            '<div class="check-row"><span class="name">' + esc(check.name) + "</span><span class=\"" +
            (check.passed ? "check-ok" : "check-fail") + "\">" + (check.passed ? "PASS" : "FAIL") + "</span>" +
            (check.detail ? '<span class="detail">' + esc(check.detail) + "</span>" : "") + "</div>"
          ).join("");
          const timeline = (d.trajectory || []).map((step) =>
            '<div class="timeline-item"><div class="tool">' + esc(step.tool) + '</div><div class="time">' + esc(step.time || "") +
            '</div><div class="detail">' + esc(JSON.stringify(step.args || {})) + " → " + esc(JSON.stringify(step.observation || {})) + "</div></div>"
          ).join("");
          const outputs = Object.keys(d.outputs || {}).map((key) =>
            '<details style="margin-top:10px"><summary><code>' + esc(key) + '</code></summary><div class="code-block">' +
            esc(JSON.stringify(d.outputs[key], null, 2)) + "</div></details>"
          ).join("");
          detail = '<div class="card"><h2>' + esc(d.run_id) + '</h2><div class="flex wrap gap-8">' +
            '<span class="badge ' + (v.passed ? "ok" : "bad") + '">' + (v.passed ? "验证通过" : "验证未通过") + '</span>' +
            '<span class="badge">score ' + esc(v.score == null ? "—" : pct(v.score)) + '</span>' +
            '<span class="badge">' + esc((d.meta || {}).agent || "") + '</span></div>' +
            '<p class="muted-small">' + esc(d.run_key) + '</p>' +
            '<h3>检查结果</h3>' + (checks || '<div class="empty">暂无检查结果</div>') +
            '<div class="flex wrap gap-8" style="margin-top:12px">' +
            '<button class="btn small" type="button" data-action="verify-run" data-run="' + esc(d.run_key) + '"' + (STATIC ? " disabled" : "") + ">重新验证</button>" +
            '<button class="btn small" type="button" data-action="export-dataset" data-run="' + esc(d.run_key) + '"' + (STATIC ? " disabled" : "") + ">导出 Dataset</button>" +
            '<button class="btn small" type="button" data-action="export-bench" data-run="' + esc(d.run_key) + '"' + (STATIC ? " disabled" : "") + ">导出 Bench</button>" +
            "</div>" +
            '<h3 style="margin-top:16px">轨迹</h3><div class="timeline">' + (timeline || '<div class="empty">暂无轨迹</div>') + "</div>" +
            '<h3 style="margin-top:16px">输出</h3>' + (outputs || '<div class="empty">暂无输出</div>') +
            (d.llm_raw_files && d.llm_raw_files.length ? '<h3 style="margin-top:16px">LLM 原始响应</h3><p class="muted-small">' + esc(d.llm_raw_files.join("、")) + "</p>" : "") +
            "</div>";
        }
      } else {
        detail = '<div class="card"><div class="empty">正在加载运行详情…</div></div>';
      }
    }
    return staticBanner() +
      '<div class="grid" style="grid-template-columns:minmax(280px, .9fr) minmax(360px, 1.4fr)">' +
      '<div class="card"><h2>最近运行</h2><div class="task-list">' + (list || '<div class="empty">暂无运行记录</div>') + "</div></div>" + detail + "</div>";
  }

  function renderCalibration() {
    const report = state.data.calibration;
    if (!report) return staticBanner() + '<div class="card"><div class="empty">尚未运行评分校准。执行 <code>python -m planttrace calibrate</code>。</div></div>';
    const rows = (report.tasks || []).map((item) => {
      const cases = item.cases || {};
      return "<tr><td><stable>" + esc(item.task_id) + '</stable><div class="muted-small">' + esc(item.task_type) + "</div></td>" +
        ["positive", "alternative", "wrong", "partial"].map((name) => {
          const c = cases[name] || {};
          return '<td class="' + (c.passed ? "check-ok" : "check-fail") + '">' + (c.passed ? "PASS" : "FAIL") +
            '<div class="muted-small">' + esc(c.score == null ? "—" : pct(c.score)) + "</div></td>";
        }).join("") + "</tr>";
    }).join("");
    return staticBanner() +
      '<div class="card"><h2>评分校准</h2><p class="muted">正例/替代解应通过；错误样例/部分完成应不通过，但部分完成会保留分数。</p>' +
      '<div class="table-wrap"><table class="table"><thead><tr><th>任务</th><th>positive</th><th>alternative</th><th>wrong</th><th>partial</th></tr></thead><tbody>' +
      rows + "</tbody></table></div></div>";
  }

  function latestDatasetSession(datasets, summary) {
    if (summary && summary.latest_dataset_session) return summary.latest_dataset_session;
    const withSession = (datasets || []).filter((item) => item.session);
    if (!withSession.length) return null;
    withSession.sort((a, b) => String(b.exported_at || b.modified_at || "").localeCompare(String(a.exported_at || a.modified_at || "")));
    return withSession[0].session;
  }

  function renderData() {
    const d = state.data.data || {};
    const s = d.summary || {};
    const datasets = d.datasets || [];
    const benches = d.benches || [];
    const calibrations = d.calibrations || [];
    const reports = d.reports || [];
    const reviews = d.reviews || {};
    const provenance = d.provenance || {};
    const prov = provenance.data || {};
    const provSource = (Array.isArray(prov.sources) && prov.sources[0]) || prov.source || {};
    const latestSession = latestDatasetSession(datasets, s);
    let filteredDatasets = datasets;
    if (state.dataFilter === "session" && latestSession) {
      filteredDatasets = datasets.filter((item) => item.session === latestSession);
    } else if (state.dataFilter === "passed") {
      filteredDatasets = datasets.filter((item) => item.passed);
    }
    const pageSize = 10;
    const totalPages = Math.max(1, Math.ceil(filteredDatasets.length / pageSize));
    const page = Math.min(Math.max(1, state.dataPage || 1), totalPages);
    state.dataPage = page;
    const pagedDatasets = filteredDatasets.slice((page - 1) * pageSize, page * pageSize);
    const datasetRows = pagedDatasets.map((item) =>
      "<tr><td><stable>" + esc(item.task_title || item.task_id) + '</stable><div class="muted-small">' + esc(item.task_id) + "</div></td>" +
      '<td><code>' + esc(item.name) + '</code><div class="muted-small">' + esc(item.path || "") + "</div></td>" +
      "<td>" + esc(item.session || "—") + '<div class="muted-small">run=' + esc(item.run_id || "—") + "</div></td>" +
      '<td class="num">' + esc(formatBytes(item.size_bytes)) + "</td>" +
      "<td>" + esc(item.exported_at || item.modified_at || "—") + "</td>" +
      '<td>' + (item.passed === false ? '<span class="badge bad">未通过</span>' : '<span class="badge ok">已通过</span>') + "</td></tr>"
    ).join("");
    const datasetFilterButtons = [["session", "仅当前会话"], ["passed", "仅通过"], ["all", "全部"]]
      .map(([value, label]) => '<button type="button" class="' + (state.dataFilter === value ? "active" : "") +
        '" data-data-filter="' + value + '">' + label + "</button>")
      .join("");
    let datasetNote;
    if (state.dataFilter === "session") {
      datasetNote = latestSession
        ? "当前会话：<code>" + esc(latestSession) + "</code>；显示 " + esc(filteredDatasets.length) + " / " + esc(datasets.length) + " 条"
        : "当前工作空间暂无会话记录，显示全部 " + esc(datasets.length) + " 条";
    } else if (state.dataFilter === "passed") {
      datasetNote = "仅显示验证通过的 Dataset；显示 " + esc(filteredDatasets.length) + " / " + esc(datasets.length) + " 条";
    } else {
      datasetNote = "显示全部会话；共 " + esc(datasets.length) + " 条";
    }
    const datasetPager = totalPages > 1
      ? '<div class="pager">' +
        '<button type="button" class="btn small" data-data-page="prev"' + (page <= 1 ? " disabled" : "") + ">上一页</button>" +
        '<span class="muted-small">第 ' + esc(page) + " / " + esc(totalPages) + " 页</span>" +
        '<button type="button" class="btn small" data-data-page="next"' + (page >= totalPages ? " disabled" : "") + ">下一页</button>" +
        "</div>"
      : "";
    const benchRows = benches.map((item) =>
      "<tr><td><stable>" + esc(item.task_title || item.task_id) + '</stable><div class="muted-small">' + esc(item.task_id) + "</div></td>" +
      '<td><code>' + esc(item.bench_dir) + '</code><div class="muted-small">' + esc(item.path || "") + "</div></td>" +
      "<td>" + (item.self_contained ? '<span class="badge ok">自包含</span>' : '<span class="badge warn">旧格式</span>') +
      (item.reference_present ? '<span class="badge">参考齐全</span>' : '<span class="badge warn">缺参考</span>') + "</td>" +
      "<td>" + esc(item.license || "—") + "</td>" +
      '<td class="num">' + esc(formatBytes(item.size_bytes)) + "</td>" +
      "<td>" + esc(item.exported_at || item.modified_at || "—") + "</td></tr>"
    ).join("");
    const calibrationRows = calibrations.map((item) =>
      "<tr><td><code>" + esc(item.name) + '</code><div class="muted-small">' + esc(item.path || "") + "</div></td>" +
      '<td class="num">' + esc(item.tasks_total) + "</td>" +
      "<td>" + (item.all_ok ? '<span class="badge ok">四类案例符合预期</span>' : '<span class="badge warn">需要检查</span>') + "</td>" +
      "<td>" + esc(item.generated_at || item.modified_at || "—") + "</td></tr>"
    ).join("");
    const reportRows = reports.map((item) =>
      "<tr><td><code>" + esc(item.name) + "</code></td><td class=\"muted-small\">" + esc(item.path || "") + "</td>" +
      '<td class="num">' + esc(formatBytes(item.size_bytes)) + "</td>" +
      "<td>" + esc(item.modified_at || "—") + "</td></tr>"
    ).join("");
    const reviewRows = (reviews.cases || []).map((item) =>
      "<tr><td><code>" + esc(item.case_id) + "</code></td><td>" + esc(item.task_id || "") + "</td><td>" + esc(item.profile || "") + "</td>" +
      "<td>" + esc(REVIEW_LABELS[item.human_label] || item.human_label || "") + "</td>" +
      "<td>" + esc(RESOLUTION_TEXT[item.resolution] || item.resolution || "") + "</td>" +
      "<td>" + (item.replayable ? "可重放" : "仅记录") + "</td></tr>"
    ).join("");
    const reviewSummary = reviews.available
      ? '<p><span class="badge ' + (reviews.review_status === "confirmed" ? "ok" : "warn") + '">' +
        esc(reviews.review_status === "confirmed" ? "已确认" : "待确认") + "</span> " +
        '<span class="badge">' + esc(reviews.cases_total) + " 条案例</span> " +
        '<span class="badge">可重放 ' + esc(reviews.replayable_total) + "</span></p>" +
        (reviews.confirmed_by ? '<p class="muted-small">确认：' + esc(reviews.confirmed_by) + " @ " + esc(reviews.confirmed_at || "") + "</p>" : "") +
        '<p class="muted-small">' + Object.keys(reviews.by_human_label || {}).map((key) => esc(REVIEW_LABELS[key] || key) + "=" + esc(reviews.by_human_label[key])).join("、") + "</p>"
      : '<div class="empty">' + esc(reviews.reason || "当前工作空间暂无失败案例复核记录") + "</div>";
    const provenanceBlock = prov && Object.keys(prov).length
      ? '<div class="table-wrap"><table class="table"><tbody>' +
        [["许可", d.license || prov.license || provSource.license || "—"], ["来源", provSource.name || "—"],
         ["来源 URL", provSource.url || "—"],
         ["引文 / 署名", prov.attribution || prov.citation || provSource.citation || "—"], ["隐私", prov.privacy || "—"],
         ["再分发", prov.redistribution || provSource.redistribution || "—"],
         ["生成方式", (prov.generation && (prov.generation.generator || "") + " · " + (prov.generation.method || "")) || "—"]]
          .map(([k, v]) => "<tr><td>" + esc(k) + "</td><td>" + esc(v) + "</td></tr>").join("") +
        "</tbody></table></div>" +
        '<details style="margin-top:10px"><summary class="muted-small">完整 provenance：<code>' + esc(provenance.path || "") + '</code></summary><div class="code-block">' + esc(JSON.stringify(prov, null, 2)) + "</div></details>"
      : '<div class="empty">当前工作空间没有 provenance 文件</div>' +
        '<p class="muted-small">provenance 路径：<code>' + esc(provenance.path || "—") + "</code></p>";
    return staticBanner() +
      '<div class="card hero"><div><h1>数据与导出 · ' + esc(d.title || d.workspace_id || "") + "</h1>" +
      '<div class="flex wrap gap-8"><span class="pill primary">' + esc(d.workspace_id || "") + "</span>" +
      '<span class="pill">' + esc(d.license || "—") + "</span>" +
      '<span class="pill ok">导出目录 ' + esc(d.exports_dir || "—") + "</span></div>" +
      '<p class="muted" style="margin:12px 0 0">Dataset、Bench、校准报告、静态报告、真实失败案例复核与 provenance / license 一览。</p></div>' +
      '<div class="muted-small">当前任务数<br><stable>' + esc(s.tasks_total == null ? "—" : s.tasks_total) + "</stable></div></div>" +
      '<div class="grid grid-4">' +
      kpi("Dataset 文件", s.datasets == null ? "—" : s.datasets, "exports/dataset") +
      kpi("Bench 任务包", s.benches == null ? "—" : s.benches, "exports/bench") +
      kpi("校准报告", s.calibrations == null ? "—" : s.calibrations, "exports/calibration") +
      kpi("静态报告", s.reports == null ? "—" : s.reports, "exports/report") +
      kpi("失败案例复核", reviews.available ? (reviews.review_status === "confirmed" ? "已确认" : "待确认") : "—", reviews.available ? (reviews.cases_total + " 条") : "无记录") +
      "</div>" +
      '<div class="card" style="margin-top:18px"><h2>Dataset 导出</h2>' +
      (datasets.length
        ? '<div class="data-toolbar"><div class="segmented">' + datasetFilterButtons + '</div>' +
          '<span class="muted-small">' + datasetNote + "</span></div>" +
          (datasetRows
            ? '<div class="table-wrap"><table class="table"><thead><tr><th>任务</th><th>文件</th><th>会话 / run</th><th class="num">大小</th><th>导出时间</th><th>验证</th></tr></thead><tbody>' + datasetRows + "</tbody></table></div>"
            : '<div class="empty">当前筛选条件下没有 Dataset。</div>') +
          datasetPager
        : '<div class="empty">当前工作空间暂无 Dataset 导出（运行任务并导出后会出现在这里）。</div>') +
      "</div>" +
      '<div class="card" style="margin-top:18px"><h2>Bench 任务包</h2>' +
      (benchRows
        ? '<div class="table-wrap"><table class="table"><thead><tr><th>任务</th><th>目录</th><th>状态</th><th>许可</th><th class="num">大小</th><th>导出时间</th></tr></thead><tbody>' + benchRows + "</tbody></table></div>"
        : '<div class="empty">当前工作空间暂无 Bench 导出。</div>') +
      "</div>" +
      '<div class="grid grid-2" style="margin-top:18px">' +
      '<div class="card"><h2>评分校准报告</h2>' +
      (calibrationRows
        ? '<div class="table-wrap"><table class="table"><thead><tr><th>文件</th><th class="num">任务数</th><th>结果</th><th>生成时间</th></tr></thead><tbody>' + calibrationRows + "</tbody></table></div>"
        : '<div class="empty">暂无当前工作空间的校准报告（可到设置页运行评分校准）。</div>') +
      '<div class="flex wrap gap-8" style="margin-top:10px"><button class="btn small" type="button" data-goto-view="calibration"' + (STATIC ? " disabled" : "") + ">查看校准明细</button></div></div>" +
      '<div class="card"><h2>静态 HTML 报告</h2>' +
      (reportRows
        ? '<div class="table-wrap"><table class="table"><thead><tr><th>文件</th><th>路径</th><th class="num">大小</th><th>修改时间</th></tr></thead><tbody>' + reportRows + "</tbody></table></div>"
        : '<div class="empty">尚未生成静态报告（python -m planttrace report）。</div>') +
      '<p class="muted-small" style="margin-top:10px">静态报告是生成时快照；重新运行任务后需重新执行 report。</p></div>' +
      "</div>" +
      '<div class="card" style="margin-top:18px"><h2>真实失败案例复核</h2>' + reviewSummary +
      (reviewRows
        ? '<div class="table-wrap"><table class="table"><thead><tr><th>案例</th><th>任务</th><th>Profile</th><th>初判</th><th>处置</th><th>重放</th></tr></thead><tbody>' + reviewRows + "</tbody></table></div>"
        : "") +
      (reviews.available ? '<p class="muted-small" style="margin-top:10px">记录：<code>' + esc(reviews.path || "reviews/failure_reviews.json") + "</code>；重放：<code>python -m planttrace reviews --replay</code></p>" : "") +
      "</div>" +
      '<div class="card" style="margin-top:18px"><h2>Provenance / License</h2>' + provenanceBlock + "</div>";
  }

  function addIsoDays(iso, days) {
    const parts = String(iso || "").split("-").map(Number);
    if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) return iso;
    const d = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + days));
    return d.toISOString().slice(0, 10);
  }

  function isoDaysBetween(start, end) {
    const a = Date.parse(String(start || "") + "T00:00:00Z");
    const b = Date.parse(String(end || "") + "T00:00:00Z");
    if (!Number.isFinite(a) || !Number.isFinite(b)) return NaN;
    return Math.round((b - a) / 86400000);
  }

  function entryRangeDays(start, end) {
    const diff = isoDaysBetween(start, end);
    return Number.isFinite(diff) && diff >= 0 ? diff + 1 : 1;
  }

  function entryToday() {
    const opt = (state.data && state.data.entryOptions) || {};
    return opt.today || todayIso();
  }

  function inferEntryPreset(start, end) {
    const diff = isoDaysBetween(start, end);
    if (diff === 0) return "day";
    if (diff === 1 || diff === 2) return "short";
    if (diff === 6) return "week";
    return "custom";
  }

  function todayIso() {
    return new Date().toISOString().slice(0, 10);
  }

  function ensureEntryState() {
    if (state.entry && state.entry.workspace === state.workspace) return state.entry;
    const opt = (state.data && state.data.entryOptions) || {};
    const def = opt.dates_default || {};
    const today = entryToday();
    let start = def.start || addIsoDays(today, -6);
    let end = def.end || today;
    if (start > today) start = today;
    if (end > today) end = today;
    if (start > end) start = end;
    const skills = opt.skills || [];
    const questions = opt.questions || [];
    const firstSkill = skills.length ? skills[0].failure_mode_id : "";
    const firstQuestion = questions.find((q) => q.failure_mode_id === firstSkill) || questions[0] || {};
    state.entry = {
      workspace: state.workspace,
      preset: inferEntryPreset(start, end),
      start: start,
      end: end,
      rows: [{
        date: start,
        failure_mode_id: firstSkill,
        check_id: firstQuestion.check_id || "",
        passed: true,
        duration_sec: 45
      }],
      reviews: [],
      align_manifest: true,
      rebuild: true
    };
    return state.entry;
  }

  function entryClampDates(entry) {
    if (isoDaysBetween(entry.start, entry.end) < 0) entry.end = entry.start;
    const fix = (item) => {
      if (!item.date || item.date < entry.start) item.date = entry.start;
      if (item.date > entry.end) item.date = entry.end;
    };
    entry.rows.forEach(fix);
    entry.reviews.forEach(fix);
  }

  function entrySkillSelect(opt, entry, value, field) {
    const skills = opt.skills || [];
    return '<select class="input entry-input" data-entry-field="' + field + '"' + (STATIC ? " disabled" : "") + ">" +
      skills.map((skill) => '<option value="' + esc(skill.failure_mode_id) + '"' + (skill.failure_mode_id === value ? " selected" : "") + ">" +
        esc(skill.name + "（" + skill.failure_mode_id + "）") + "</option>").join("") + "</select>";
  }

  function renderEntry() {
    const opt = state.data.entryOptions || {};
    const staticHtml = staticBanner();
    if (!(opt.skills || []).length || !(opt.questions || []).length) {
      return staticHtml + '<div class="card"><h2>运行记录录入</h2><div class="empty">当前工作空间缺少可用的故障模式图或点检项清单，无法用菜单录入。请先检查 manifest / snapshot。</div></div>';
    }
    const e = ensureEntryState();
    const today = entryToday();
    const dayCount = entryRangeDays(e.start, e.end);
    const skills = opt.skills || [];
    const questions = opt.questions || [];
    const bySkill = {};
    questions.forEach((q) => {
      (bySkill[q.failure_mode_id] = bySkill[q.failure_mode_id] || []).push(q);
    });
    const presets = [["day", "单日"], ["short", "2–3 天"], ["week", "一周"], ["custom", "自定义"]];
    const presetButtons = presets.map(([value, label]) =>
      '<button type="button" class="' + (e.preset === value ? "active" : "") + '" data-entry-preset="' + value + '"' + (STATIC ? " disabled" : "") + ">" + label + "</button>"
    ).join("");

    const logRows = e.rows.map((row, index) => {
      const qs = bySkill[row.failure_mode_id] || [];
      const qOptions = qs.map((q) => '<option value="' + esc(q.check_id) + '"' + (q.check_id === row.check_id ? " selected" : "") + ">" +
        esc(q.check_id + " · " + (q.severity || q.check_type || "")) + "</option>").join("");
      return '<tr data-entry-kind="logs" data-entry-index="' + index + '">' +
        '<td><input class="input entry-input" type="date" min="' + esc(e.start) + '" max="' + esc(e.end) + '" data-entry-field="date" value="' + esc(row.date) + '"' + (STATIC ? " disabled" : "") + "></td>" +
        "<td>" + entrySkillSelect(opt, e, row.failure_mode_id, "failure_mode_id") + "</td>" +
        '<td><select class="input entry-input" data-entry-field="check_id"' + (STATIC ? " disabled" : "") + ">" + qOptions + "</select></td>" +
        '<td><select class="input entry-input" data-entry-field="passed"' + (STATIC ? " disabled" : "") + ">" +
        '<option value="true"' + (row.passed ? " selected" : "") + ">通过</option>" +
        '<option value="false"' + (!row.passed ? " selected" : "") + ">未通过</option></select></td>" +
        '<td><input class="input entry-input" type="number" min="1" max="3600" step="1" data-entry-field="duration_sec" value="' + esc(row.duration_sec) + '"' + (STATIC ? " disabled" : "") + "></td>" +
        '<td><button class="btn small" type="button" data-entry-remove="logs" data-entry-index="' + index + '"' + (STATIC ? " disabled" : "") + ">移除</button></td></tr>";
    }).join("");

    const reviewRows = e.reviews.map((row, index) => {
      const actionOptions = (opt.maintenance_actions || ["定期保养", "异常复盘", "更换部件", "其他"]).slice();
      if (row.action && !actionOptions.includes(row.action)) actionOptions.push(row.action);
      return '<tr data-entry-kind="reviews" data-entry-index="' + index + '">' +
        '<td><input class="input entry-input" type="date" min="' + esc(e.start) + '" max="' + esc(e.end) + '" data-entry-field="date" value="' + esc(row.date) + '"' + (STATIC ? " disabled" : "") + "></td>" +
        "<td>" + entrySkillSelect(opt, e, row.failure_mode_id, "failure_mode_id") + "</td>" +
        '<td><select class="input entry-input" data-entry-field="action"' + (STATIC ? " disabled" : "") + ">" +
        actionOptions.map((action) => '<option value="' + esc(action) + '"' + (action === row.action ? " selected" : "") + ">" + esc(action) + "</option>").join("") + "</select></td>" +
        '<td><input class="input entry-input" type="number" min="1" max="600" step="1" data-entry-field="duration_min" value="' + esc(row.duration_min) + '"' + (STATIC ? " disabled" : "") + "></td>" +
        '<td><button class="btn small" type="button" data-entry-remove="reviews" data-entry-index="' + index + '"' + (STATIC ? " disabled" : "") + ">移除</button></td></tr>";
    }).join("");

    let resultHtml = "";
    if (state.entryResult) {
      const r = state.entryResult;
      resultHtml = '<div class="card" style="margin-top:18px;border-color:#86efac"><h2>最近一次保存</h2>' +
        "<p><stable>" + esc(r.summary || "已保存") + "</stable></p>" +
        '<p class="muted-small">日期：' + esc((r.dates || []).join("、") || "—") +
        "；点检 " + esc(r.logs_added == null ? "—" : r.logs_added) + " 条；保养/复检 " + esc(r.reviews_added == null ? "—" : r.reviews_added) +
        " 条；" + (r.manifest_aligned ? "任务窗口已对齐" : "未改任务窗口") + "；重建任务 " + esc(r.tasks_rebuilt == null ? "—" : r.tasks_rebuilt) + " 个。</p>" +
        '<div class="flex wrap gap-8"><button class="btn small" type="button" data-goto-view="tasks"' + (STATIC ? " disabled" : "") + ">去任务中心</button>" +
        '<button class="btn small" type="button" data-goto-view="calibration"' + (STATIC ? " disabled" : "") + ">查看评分校准</button></div></div>";
    }

    const existing = opt.existing || {};
    const recordSummary = "本次将追加 " + e.rows.length + " 条点检记录、" + e.reviews.length + " 条保养/复检记录（" + dayCount + " 天）";
    return staticHtml +
      '<div class="card hero"><div><h1>运行记录录入 · ' + esc(opt.asset_type_label || opt.asset_type || "") + " · " + esc(opt.asset_name || opt.asset_id || "") + "</h1>" +
      '<div class="flex wrap gap-8"><span class="pill primary">' + esc(opt.workspace_id || state.workspace) + "</span>" +
      '<span class="pill">' + esc(opt.asset_id || "") + "</span>" +
      '<span class="pill">' + esc(opt.license || "—") + "</span>" +
      '<span class="pill ok">已有日志 ' + esc(existing.logs == null ? "—" : existing.logs) + " 条</span></div>" +
      '<p class="muted" style="margin:12px 0 0">选择日期、故障模式、点检项、通过/未通过与用时；保存后自动校验并追加到当前设备快照。</p></div>' +
      '<div class="muted-small">当前时间点<br><stable>' + esc(today) + "</stable><br>默认近 7 天（截至今天）</div></div>" +
      resultHtml +
      '<div class="card" style="margin-top:18px"><h2>① 选择录入时间段</h2>' +
      '<div class="flex wrap gap-8" style="margin-bottom:10px"><div class="segmented">' + presetButtons + "</div>" +
      '<label class="muted-small">开始 <input class="input" type="date" max="' + esc(today) + '" data-entry-date="start" value="' + esc(e.start) + '"' + (STATIC ? " disabled" : "") + "></label>" +
      '<label class="muted-small">结束 <input class="input" type="date" max="' + esc(today) + '" data-entry-date="end" value="' + esc(e.end) + '"' + (STATIC ? " disabled" : "") + "></label></div>" +
      '<p class="muted-small">可选单日、2–3 天、一周或自定义；开始日期可为任意过去日期，结束日期不超过当前时间（今天 ' + esc(today) + '，服务器时间）。当前选择 ' + esc(e.start) + (e.start !== e.end ? " 至 " + esc(e.end) : "") + "，共 " + dayCount + " 天。每行点检会写入对应日期的 logs/YYYY-MM-DD.jsonl，已有记录不会被覆盖。</p></div>" +
      '<div class="card" style="margin-top:18px"><h2>② 录入点检记录</h2>' +
      '<p class="muted">每行记录一次点检。点检项下拉会按所选故障模式过滤；同一点检项可以多次出现。</p>' +
      '<div class="table-wrap"><table class="table entry-table"><thead><tr><th>日期</th><th>故障模式</th><th>点检项</th><th>结果</th><th>用时（秒）</th><th></th></tr></thead><tbody>' +
      (logRows || '<tr><td colspan="6" class="muted">还没有点检记录，请点击下方按钮添加。</td></tr>') +
      "</tbody></table></div>" +
      '<div class="flex wrap gap-8" style="margin-top:10px"><button class="btn" type="button" data-entry-add="logs"' + (STATIC ? " disabled" : "") + ">+ 添加一条点检</button>" +
      '<span class="muted-small">当前 ' + e.rows.length + " 条；建议先填同一故障模式多次点检，便于周度健康诊断识别高风险项。</span></div></div>" +
      '<div class="card" style="margin-top:18px"><details' + (e.reviews.length ? " open" : "") + "><summary><stable>③ 保养/复检记录（可选）</stable> " +
      '<span class="muted-small">当前 ' + e.reviews.length + " 条；用于覆盖缺口与时间审计</span></summary>" +
      '<div class="table-wrap" style="margin-top:12px"><table class="table entry-table"><thead><tr><th>日期</th><th>故障模式</th><th>保养动作</th><th>时长（分钟）</th><th></th></tr></thead><tbody>' +
      (reviewRows || '<tr><td colspan="5" class="muted">未添加保养/复检记录（可不填）。</td></tr>') +
      "</tbody></table></div>" +
      '<div class="flex wrap gap-8" style="margin-top:10px"><button class="btn" type="button" data-entry-add="reviews"' + (STATIC ? " disabled" : "") + ">+ 添加保养/复检记录</button></div></details></div>" +
      '<div class="card" style="margin-top:18px"><h2>④ 保存与重建</h2>' +
      '<label class="flex" style="margin:8px 0"><input type="checkbox" data-entry-option="align_manifest"' + (e.align_manifest ? " checked" : "") + (STATIC ? " disabled" : "") + "> 将任务分析周期对齐到本次日期范围（推荐；同时更新 manifest 的 period / as_of / daily 日期）</label>" +
      '<label class="flex" style="margin:8px 0"><input type="checkbox" data-entry-option="rebuild"' + (e.rebuild ? " checked" : "") + (STATIC ? " disabled" : "") + "> 保存后重新生成当前工作空间的任务与隐藏参考（推荐）</label>" +
      '<div class="flex wrap gap-8" style="margin-top:12px"><button class="btn primary" type="button" data-action="save-entry"' + (STATIC ? " disabled" : "") + ">保存录入" + (e.rebuild ? "并重建" : "") + "</button>" +
      '<span class="muted-small">' + esc(recordSummary) + "</span></div>" +
      '<p class="muted-small" style="margin-top:10px">写入 snapshot/logs 与 snapshot/maintenance_history.csv；不会调用网络模型。保存后可到“任务中心”运行任务，或在“评分校准”重新生成参考校准。</p></div>';
  }

  async function saveEntry() {
    if (STATIC) return toast("静态报告只读，请在本地 UI 中录入数据", true);
    const e = ensureEntryState();
    const opt = state.data.entryOptions || {};
    if (!e.rows.length && !e.reviews.length) {
      toast("至少需要一条点检记录或保养/复检记录", true);
      return;
    }
    const today = entryToday();
    if (e.start > today || e.end > today) {
      toast("日期不能晚于当前时间（" + today + "）", true);
      return;
    }
    state.loading = true;
    toast("正在保存录入并重建任务 …");
    try {
      const payload = {
        workspace: state.workspace,
        asset_id: opt.asset_id,
        start_date: e.start,
        end_date: e.end,
        logs: e.rows.map((row) => ({
          date: row.date,
          failure_mode_id: row.failure_mode_id,
          check_id: row.check_id,
          passed: row.passed === true,
          duration_sec: Number(row.duration_sec),
          attempt: 1
        })),
        reviews: e.reviews.map((row) => ({
          date: row.date,
          failure_mode_id: row.failure_mode_id,
          action: row.action,
          duration_min: Number(row.duration_min)
        })),
        align_manifest: !!e.align_manifest,
        rebuild: !!e.rebuild
      };
      const result = await api("/api/entry", { method: "POST", body: JSON.stringify(payload) });
      state.entryResult = result;
      state.entry = null;
      toast(result.summary || "数据已保存");
      await loadData();
      state.view = "entry";
      render();
    } catch (err) {
      toast("保存失败：" + err.message, true);
    } finally {
      state.loading = false;
    }
  }

  function assetAdminData() {
    return (state.data && state.data.assetAdmin) || { templates: [], classes: [], assets: [] };
  }

  function assetTemplate(templateId) {
    return (assetAdminData().templates || []).find((item) => item.workspace_id === templateId) || null;
  }

  function assetClassesForSubject(asset_type) {
    const key = String(asset_type || "").toLowerCase();
    return (assetAdminData().classes || []).filter((item) =>
      !item.asset_type || !key || String(item.asset_type).toLowerCase() === key
    );
  }

  function assetClassOptions(asset_type, selected) {
    const classes = assetClassesForSubject(asset_type);
    return classes.map((item) =>
      '<option value="' + esc(item.class_id) + '"' + (selected === item.class_id ? " selected" : "") + ">" +
      esc(item.name + "（" + item.asset_count + " 台设备）") + "</option>"
    ).join("") + '<option value="__new__"' + (selected === "__new__" ? " selected" : "") + ">＋ 新建设备组</option>";
  }

  function assetDefaults(template) {
    const d = (template && template.defaults) || {};
    return {
      model: d.model || "",
      audit_title: d.audit_title || "",
      preferred_maintenance_minutes_per_day: String(d.preferred_maintenance_minutes_per_day || 30)
    };
  }

  function resetAssetAdd(templateId) {
    const templates = assetAdminData().templates || [];
    if (!templates.length) return null;
    const template = templates.find((item) => item.workspace_id === templateId) || templates[0];
    const defaults = assetDefaults(template);
    const classes = assetClassesForSubject(template.asset_type);
    state.assetAdd = {
      template_id: template.workspace_id,
      asset_id: "",
      asset_name: "",
      model: defaults.model,
      audit_title: defaults.audit_title,
      preferred_maintenance_minutes_per_day: defaults.preferred_maintenance_minutes_per_day,
      workspace_id: "",
      class_id: classes.length ? classes[0].class_id : "__new__",
      class_name: "",
      new_class_id: ""
    };
    return state.assetAdd;
  }

  function ensureAssetAdd() {
    const templates = assetAdminData().templates || [];
    if (!templates.length) return null;
    if (state.assetAdd && templates.some((item) => item.workspace_id === state.assetAdd.template_id)) {
      return state.assetAdd;
    }
    return resetAssetAdd(templates[0].workspace_id);
  }

  function applyAssetTemplate(form) {
    const template = assetTemplate(form.template_id);
    if (!template) return;
    const defaults = assetDefaults(template);
    form.model = defaults.model;
    form.audit_title = defaults.audit_title;
    form.preferred_maintenance_minutes_per_day = defaults.preferred_maintenance_minutes_per_day;
    const classes = assetClassesForSubject(template.asset_type);
    if (!classes.some((item) => item.class_id === form.class_id)) {
      form.class_id = classes.length ? classes[0].class_id : "__new__";
    }
  }

  function assetRow(workspaceId) {
    return (assetAdminData().assets || []).find((row) => row.workspace_id === workspaceId) || null;
  }

  function renderAssets() {
    const admin = assetAdminData();
    const templates = admin.templates || [];
    const classes = admin.classes || [];
    const rows = admin.assets || [];
    const noticeHtml = state.assetNotice
      ? '<div class="card" style="margin-top:18px;border-color:#86efac"><stable>' + esc(state.assetNotice.text || "") + "</stable></div>"
      : "";

    let editHtml = "";
    if (state.assetEdit) {
      const ed = state.assetEdit;
      const newClass = ed.class_id === "__new__";
      const editField = (field, label, value, type, extra) =>
        "<label>" + esc(label) + '<input class="input" ' + (extra || "") + (type ? ' type="' + type + '"' : "") +
        ' data-asset-edit-field="' + field + '" value="' + esc(value) + '"></label>';
      editHtml = '<div class="card" style="margin-top:18px;border-color:#c7d2fe"><h2>编辑设备 · ' + esc(ed.asset_name || ed.workspace_id) + "</h2>" +
        '<p class="muted-small">不可修改：workspace_id <code>' + esc(ed.workspace_id) + "</code>、设备ID <code>" + esc(ed.asset_id) +
        "</code>、设备组 " + esc(ed.asset_type_label || ed.asset_type || "") + "。修改画像字段后会重建该工作空间的任务与参考。</p>" +
        '<div class="asset-form">' +
        editField("asset_name", "设备名称 *", ed.asset_name) +
        editField("model", "设备型号", ed.model) +
        editField("audit_title", "下次审核/保养", ed.audit_title) +
        editField("preferred_maintenance_minutes_per_day", "每日建议保养分钟", ed.preferred_maintenance_minutes_per_day, "number", 'min="1" max="600"') +
        '<label>所属设备组<select class="input" data-asset-edit-field="class_id">' + assetClassOptions(ed.asset_type, ed.class_id) + "</select></label>" +
        (newClass
          ? editField("class_name", "新设备组名称 *", ed.class_name) + editField("new_class_id", "新设备组 ID（可选）", ed.new_class_id)
          : "") +
        "</div>" +
        '<div class="flex wrap gap-8" style="margin-top:12px"><button class="btn primary" type="button" data-action="save-asset"' + (STATIC ? " disabled" : "") + ">保存修改</button>" +
        '<button class="btn" type="button" data-action="cancel-asset-edit"' + (STATIC ? " disabled" : "") + ">取消</button></div></div>";
    }

    let addHtml = "";
    const add = templates.length ? ensureAssetAdd() : null;
    if (add) {
      const template = assetTemplate(add.template_id) || templates[0];
      const templateOptions = templates.map((item) =>
        '<option value="' + esc(item.workspace_id) + '"' + (item.workspace_id === add.template_id ? " selected" : "") + ">" +
        esc((item.asset_type_label || item.asset_type || "") + " · " + item.title + "（" + item.workspace_id + "）") + "</option>"
      ).join("");
      const newClass = add.class_id === "__new__";
      const addField = (field, label, value, type, extra, placeholder) =>
        "<label>" + esc(label) + '<input class="input" ' + (extra || "") + (type ? ' type="' + type + '"' : "") +
        ' data-asset-add-field="' + field + '" value="' + esc(value) + '"' +
        (placeholder ? ' placeholder="' + esc(placeholder) + '"' : "") + "></label>";
      addHtml = '<div class="card" style="margin-top:18px"><h2>添加设备</h2>' +
        '<p class="muted">选择设备组模板后克隆结构并清空运行记录（点检日志、保养/复检记录、incoming 日志内容）；设备画像健康指数归零；任务周期对齐到最近 7 天；自动重建 tasks/reference。</p>' +
        '<div class="asset-form">' +
        '<label>设备组模板<select class="input" data-asset-add-field="template_id">' + templateOptions + "</select></label>" +
        addField("asset_id", "设备 ID *", add.asset_id, "", "", "如 CNC-02") +
        addField("asset_name", "设备名称 *", add.asset_name, "", "", "设备名称") +
        addField("model", "设备型号", add.model) +
        addField("audit_title", "下次审核/保养", add.audit_title) +
        addField("preferred_maintenance_minutes_per_day", "每日建议保养分钟", add.preferred_maintenance_minutes_per_day, "number", 'min="1" max="600"') +
        addField("workspace_id", "workspace_id *（手动填写）", add.workspace_id, "", "", "如 cnc_m002") +
        '<label>所属设备组<select class="input" data-asset-add-field="class_id">' + assetClassOptions(template ? template.asset_type : "", add.class_id) + "</select></label>" +
        (newClass
          ? addField("class_name", "新设备组名称 *", add.class_name, "", "", "如 CNC 设备组 2") +
            addField("new_class_id", "新设备组 ID（可选，留空自动生成）", add.new_class_id, "", "", "如 cnc_group2")
          : "") +
        "</div>" +
        '<div class="flex wrap gap-8" style="margin-top:12px"><button class="btn primary" type="button" data-action="create-asset"' + (STATIC ? " disabled" : "") + ">添加设备</button>" +
        '<span class="muted-small">设备ID 全局唯一且创建后不可改；workspace_id 全局唯一、手动填写且创建后不可改；可选已有设备组或现场新建设备组。</span></div></div>';
    } else {
      addHtml = '<div class="card" style="margin-top:18px"><h2>添加设备</h2><div class="empty">没有可用的设备模板（需要在注册表中将设备工作空间标记 template）。</div></div>';
    }

    const rowHtml = rows.map((row) => {
      const badges = [];
      if (row.workspace_id === state.workspace) badges.push('<span class="badge ok">当前</span>');
      if (row.template) badges.push('<span class="badge">模板</span>');
      if (row.protected && !row.template) badges.push('<span class="badge warn">受保护</span>');
      if (row.origin === "ui_asset") badges.push('<span class="badge ok">UI 新建</span>');
      const delTitle = row.deletable
        ? "删除该设备（移入 workspaces/_deleted/，可恢复）"
        : "内置模板、默认或导入工作空间受保护，仅通过设备管理新建的设备可删除";
      return "<tr><td><stable>" + esc(row.class_name) + '</stable><div class="muted-small">' + esc(row.class_asset_type || row.asset_type || "") + "</div></td>" +
        "<td><stable>" + esc(row.asset_name) + '</stable><div class="muted-small"><code>' + esc(row.asset_id) + "</code></div></td>" +
        "<td>" + esc(row.model || "—") + '<div class="muted-small">' + esc(row.audit_title || "—") + "</div></td>" +
        "<td><code>" + esc(row.workspace_id) + '</code><div class="muted-small">' + esc(row.title || "") + "</div>" +
        '<div class="muted-small">日志 ' + esc(row.log_count == null ? "—" : row.log_count) + " · 任务 " + esc(row.task_count == null ? "—" : row.task_count) + "</div></td>" +
        "<td>" + (badges.join(" ") || '<span class="badge">内置</span>') + "</td>" +
        '<td><div class="flex wrap gap-8"><button class="btn small" type="button" data-asset-edit-open="' + esc(row.workspace_id) + '"' + (STATIC ? " disabled" : "") + ">编辑</button>" +
        '<button class="btn small" type="button" data-asset-delete="' + esc(row.workspace_id) + '"' + (STATIC || !row.deletable ? " disabled" : "") +
        ' title="' + esc(delTitle) + '">删除</button></div></td></tr>';
    }).join("");

    return staticBanner() +
      '<div class="card hero"><div><h1>设备管理</h1>' +
      '<div class="flex wrap gap-8"><span class="pill primary">' + esc(rows.length) + " 设备</span>" +
      '<span class="pill">' + esc(classes.length) + " 设备组</span>" +
      '<span class="pill">' + esc(templates.length) + " 模板</span>" +
      '<span class="pill ok">当前：' + esc(state.workspace || "") + "</span></div>" +
      '<p class="muted" style="margin:12px 0 0">通过可视化表单添加设备、设置画像信息与设备组；克隆设备模板结构并清空运行记录，无需手写 manifest/registry。</p></div></div>' +
      noticeHtml + editHtml + addHtml +
      '<div class="card" style="margin-top:18px"><h2>已注册设备</h2>' +
      '<p class="muted">内置模板/默认/导入工作空间受保护不可删除；通过本页添加的设备可编辑和删除（删除时移入 <code>workspaces/_deleted/</code>，可恢复；运行与导出产物保留）。</p>' +
      '<div class="table-wrap"><table class="table"><thead><tr><th>设备组</th><th>设备</th><th>设备型号 / 下次审核/保养</th><th>工作空间</th><th>标识</th><th>操作</th></tr></thead><tbody>' +
      (rowHtml || '<tr><td colspan="6" class="muted">暂无已注册设备</td></tr>') + "</tbody></table></div></div>";
  }

  function startAssetEdit(workspaceId) {
    const row = assetRow(workspaceId);
    if (!row) return toast("未找到设备记录", true);
    const classes = assetClassesForSubject(row.asset_type);
    const currentValid = classes.some((item) => item.class_id === row.class_id);
    state.assetEdit = {
      workspace_id: row.workspace_id,
      asset_id: row.asset_id,
      asset_name: row.asset_name,
      asset_type: row.asset_type,
      asset_type_label: row.asset_type_label,
      model: row.model || "",
      audit_title: row.audit_title || "",
      preferred_maintenance_minutes_per_day: String(row.preferred_maintenance_minutes_per_day || 30),
      class_id: currentValid ? row.class_id : (classes.length ? classes[0].class_id : "__new__"),
      class_name: "",
      new_class_id: ""
    };
    render();
  }

  async function createAsset() {
    if (STATIC) return toast("静态报告只读，请在本地 UI 中添加设备", true);
    const form = ensureAssetAdd();
    if (!form) return toast("没有可用的设备组模板", true);
    const payload = {
      template_workspace_id: form.template_id,
      workspace_id: form.workspace_id,
      asset_id: form.asset_id,
      asset_name: form.asset_name,
      model: form.model,
      audit_title: form.audit_title,
      preferred_maintenance_minutes_per_day: form.preferred_maintenance_minutes_per_day,
      class_mode: form.class_id === "__new__" ? "new" : "existing",
      class_id: form.class_id === "__new__" ? "" : form.class_id,
      new_class_name: form.class_name,
      new_class_id: form.new_class_id
    };
    state.loading = true;
    toast("正在创建设备工作空间并重建任务 …");
    let result = null;
    try {
      result = await api("/api/assets/create", { method: "POST", body: JSON.stringify(payload) });
    } catch (err) {
      toast("添加设备失败：" + err.message, true);
      state.loading = false;
      return;
    }
    state.loading = false;
    state.assetNotice = { text: result.summary || "设备已添加" };
    state.assetAdd = null;
    state.assetEdit = null;
    state.taskId = null;
    state.runKey = null;
    state.runDetail = null;
    state.entry = null;
    state.entryResult = null;
    state.dataFilter = "session";
    state.dataPage = 1;
    state.workspace = result.workspace_id;
    try {
      await loadData();
    } catch (err) {
      toast("设备已添加，但刷新界面失败：" + err.message, true);
    }
    state.view = "assets";
    render();
    toast("已添加设备：" + (result.asset_name || result.workspace_id));
  }

  async function saveAssetEdit() {
    if (STATIC) return toast("静态报告只读，请在本地 UI 中编辑设备", true);
    const ed = state.assetEdit;
    if (!ed) return;
    const payload = {
      workspace_id: ed.workspace_id,
      asset_name: ed.asset_name,
      model: ed.model,
      audit_title: ed.audit_title,
      preferred_maintenance_minutes_per_day: ed.preferred_maintenance_minutes_per_day,
      class_mode: ed.class_id === "__new__" ? "new" : "existing",
      class_id: ed.class_id === "__new__" ? "" : ed.class_id,
      new_class_name: ed.class_name,
      new_class_id: ed.new_class_id
    };
    state.loading = true;
    toast("正在保存设备信息并重建任务 …");
    try {
      const result = await api("/api/assets/update", { method: "POST", body: JSON.stringify(payload) });
      state.assetNotice = { text: result.summary || "设备信息已更新" };
      state.assetEdit = null;
      await loadData();
      render();
      toast("已保存设备信息");
    } catch (err) {
      toast("保存失败：" + err.message, true);
    } finally {
      state.loading = false;
    }
  }

  async function deleteAsset(workspaceId) {
    if (STATIC) return toast("静态报告只读，请在本地 UI 中删除设备", true);
    const row = assetRow(workspaceId);
    if (!row) return toast("未找到设备记录", true);
    if (!row.deletable) return toast("该设备受保护，不可删除", true);
    const ok = window.confirm(
      "确定删除设备 " + row.asset_name + "（" + workspaceId + "）？\n" +
      "将移除设备组注册，并把工作空间移动到 workspaces/_deleted/（可恢复）；运行与导出产物保留。"
    );
    if (!ok) return;
    const typed = window.prompt("请输入 workspace_id 以确认删除：", "");
    if (typed !== workspaceId) {
      if (typed !== null) toast("确认值不匹配，已取消删除", true);
      return;
    }
    state.loading = true;
    toast("正在删除设备工作空间 …");
    try {
      const result = await api("/api/assets/delete", {
        method: "POST",
        body: JSON.stringify({ workspace_id: workspaceId, confirm: typed })
      });
      state.assetNotice = { text: result.summary || "设备已删除" };
      state.assetEdit = null;
      state.assetAdd = null;
      if (state.workspace === workspaceId) {
        const info = await api("/api/workspaces");
        const ids = (info.workspaces || []).map((item) => item.workspace_id);
        const fallback = info.default_workspace && ids.includes(info.default_workspace)
          ? info.default_workspace
          : ids[0];
        if (fallback) {
          state.workspace = fallback;
          state.taskId = null;
          state.runKey = null;
          state.runDetail = null;
          state.entry = null;
          state.entryResult = null;
          state.dataFilter = "session";
          state.dataPage = 1;
        }
      }
      await loadData();
      render();
      toast("已删除设备：" + workspaceId);
    } catch (err) {
      toast("删除失败：" + err.message, true);
    } finally {
      state.loading = false;
    }
  }

  function renderSettings() {
    const s = state.data.settings;
    const llm = s.llm || {};
    const workspaces = s.workspaces || [];
    const workspaceRows = workspaces.map((ws) =>
      "<tr><td>" + esc(ws.class_name || "未分组") + "</td><td><stable>" + esc(ws.asset_name || ws.asset_id) +
      '</stable><div class="muted-small">' + esc(ws.asset_id) + "</div></td><td><code>" + esc(ws.workspace_id) +
      '</code><div class="muted-small">' + esc(ws.asset_type_label || ws.asset_type) + " · " + esc(ws.task_count) + " 任务</div></td><td>" +
      esc(ws.license || "—") + '<div class="muted-small">' + esc(ws.source_type || "") + "</div></td></tr>"
    ).join("");
    return staticBanner() +
      '<div class="grid grid-2">' +
      '<div class="card"><h2>LLM 配置（只读）</h2>' +
      '<p><span class="badge ' + (llm.api_key_configured ? "ok" : "warn") + '">API Key ' + (llm.api_key_configured ? "已配置" : "未配置") + "</span></p>" +
      '<div class="table-wrap"><table class="table"><tbody>' +
      [["Base URL", llm.base_url], ["Model", llm.model], ["Reasoning effort", llm.reasoning_effort], ["Thinking", llm.thinking], ["Max tokens", llm.max_tokens], ["JSON mode", llm.json_mode]]
        .map(([k, v]) => "<tr><td>" + esc(k) + "</td><td>" + esc(v == null || v === "" ? "—" : v) + "</td></tr>").join("") +
      "</tbody></table></div><p class=\"muted-small\" style=\"margin-top:10px\">" + esc(s.note || "") + "</p>" +
      '<p class="muted-small">真实模型调用必须在任务中心显式点击并确认；默认使用 ReferenceAgent。</p></div>' +
      '<div class="card"><h2>当前工作空间</h2><div class="table-wrap"><table class="table"><tbody>' +
      [["工作空间", s.workspace_id], ["Manifest", s.manifest], ["Snapshot", s.snapshot], ["设备组", s.asset_type], ["设备", s.asset_id],
       ["许可", s.license], ["任务数", s.task_count], ["运行数", s.runs_count], ["任务目录", s.tasks_dir], ["参考目录", s.reference_dir]]
        .map(([k, v]) => "<tr><td>" + esc(k) + "</td><td><code>" + esc(v == null ? "—" : v) + "</code></td></tr>").join("") +
      "</tbody></table></div></div></div>" +
      '<div class="card" style="margin-top:18px"><h2>设备组 / 设备 / 工作空间</h2><p class="muted">顶部“设备组/设备”选择器可切换；每个工作空间有独立的 manifest、任务目录、参考输出与许可。</p>' +
      '<div class="table-wrap"><table class="table"><thead><tr><th>设备组</th><th>设备</th><th>工作空间</th><th>许可 / 类型</th></tr></thead><tbody>' +
      (workspaceRows || '<tr><td colspan="4" class="muted">暂无工作空间</td></tr>') + "</tbody></table></div></div>" +
      '<div class="grid grid-2" style="margin-top:18px">' +
      '<div class="card"><h2>数据上传（开发者）</h2>' +
      '<p class="muted">写入当前工作空间的 <code>snapshot/</code>；只接受文本数据文件（≤4 MB）。上传后需要重新生成任务。</p>' +
      '<div class="upload-row"><input id="upload-file" type="file" accept=".json,.jsonl,.csv,.md,.txt"' + (STATIC ? " disabled" : "") + '>' +
      '<input id="upload-path" class="input" type="text" placeholder="如 logs/2026-12-22.jsonl" value=""' + (STATIC ? " disabled" : "") + '>' +
      '<button class="btn primary" type="button" data-action="upload-data"' + (STATIC ? " disabled" : "") + ">上传并校验</button>" +
      '<button class="btn" type="button" data-action="build-workspace"' + (STATIC ? " disabled" : "") + ">重新生成任务</button></div>" +
      '<p class="muted-small" id="upload-note">支持 logs/*.jsonl、incoming/*.jsonl、maintenance_history.csv、check_items.csv、asset_profile.json、failure_mode_graph.json、inspection_standard/*.md、calendar/*.md、reports/*.md。路径请填完整的目标相对路径（如 logs/2026-12-22.jsonl）。</p>' +
      '<p class="muted-small">上传会替换同名快照输入；上传前已有运行不受影响，但重新生成任务后旧参考输出会更新。</p></div>' +
      '<div class="card"><h2>评分校准（当前工作空间）</h2>' +
      '<p class="muted">对当前工作空间的任务运行正例/替代解/错误样例/部分完成校准。</p>' +
      '<button class="btn primary" type="button" data-action="calibrate-workspace"' + (STATIC ? " disabled" : "") + ">运行评分校准</button>" +
      '<p class="muted-small" style="margin-top:10px">校准只使用 ReferenceAgent 与变异案例，不调用真实模型。</p></div></div>' +
      '<div class="card" style="margin-top:18px"><h2>Manifest 编辑（开发者）</h2>' +
      '<p class="muted">保存后先校验再写入 manifest，并立即重新生成 tasks/ 与 reference/。' + (STATIC ? "静态报告只读。" : "") + "</p>" +
      '<textarea id="manifest-editor" class="manifest-editor" spellcheck="false"' + (STATIC ? " readonly" : "") + ">" + esc(s.manifest_json || "{}") + "</textarea>" +
      '<div class="flex wrap gap-8" style="margin-top:10px">' +
      '<button class="btn primary" type="button" data-action="save-manifest"' + (STATIC ? " disabled" : "") + ">保存并重新生成任务</button>" +
      '<button class="btn" type="button" data-action="build-workspace"' + (STATIC ? " disabled" : "") + ">仅重新生成任务</button></div>" +
      '<p class="muted-small">校验规则：snapshot 必须在项目内、tasks 只允许已知任务类型、task_id 不能重复；未知字段会被保留。</p></div>';
  }

  function renderMain() {
    if (!state.data) return;
    const views = allowedViews();
    if (!views.includes(state.view)) state.view = "overview";
    let html = "";
    if (state.view === "overview") html = renderOverview();
    else if (state.view === "asset") html = renderAsset();
    else if (state.view === "tasks") html = renderTasks();
    else if (state.view === "runs") html = renderRuns();
    else if (state.view === "calibration") html = renderCalibration();
    else if (state.view === "data") html = renderData();
    else if (state.view === "entry") html = renderEntry();
    else if (state.view === "assets") html = renderAssets();
    else if (state.view === "settings") html = renderSettings();
    app().innerHTML = html;
    bindMainEvents();
  }

  function bindMainEvents() {
    document.querySelectorAll("[data-task-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.taskId = btn.getAttribute("data-task-id");
        render();
      });
    });
    document.querySelectorAll("[data-action='run-reference'], [data-action='run-llm'], [data-action='run-llm-loop']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const taskId = btn.getAttribute("data-task");
        const action = btn.getAttribute("data-action");
        runTask(taskId, action === "run-llm" ? "llm" : (action === "run-llm-loop" ? "llm_loop" : "reference"));
      });
    });
    const uploadFile = $("#upload-file");
    if (uploadFile) {
      uploadFile.addEventListener("change", () => {
        const pathInput = $("#upload-path");
        if (pathInput && !pathInput.value.trim() && uploadFile.files && uploadFile.files[0]) {
          pathInput.value = uploadFile.files[0].name;
        }
      });
    }
    document.querySelectorAll("[data-action='save-manifest']").forEach((btn) => {
      btn.addEventListener("click", saveManifest);
    });
    document.querySelectorAll("[data-action='build-workspace']").forEach((btn) => {
      btn.addEventListener("click", buildWorkspace);
    });
    document.querySelectorAll("[data-action='upload-data']").forEach((btn) => {
      btn.addEventListener("click", uploadData);
    });
    document.querySelectorAll("[data-action='calibrate-workspace']").forEach((btn) => {
      btn.addEventListener("click", calibrateWorkspace);
    });
    document.querySelectorAll("[data-goto-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.view = btn.getAttribute("data-goto-view");
        render();
      });
    });
    document.querySelectorAll("[data-data-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.dataFilter = btn.getAttribute("data-data-filter");
        state.dataPage = 1;
        render();
      });
    });
    document.querySelectorAll("[data-data-page]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const direction = btn.getAttribute("data-data-page") === "next" ? 1 : -1;
        state.dataPage = Math.max(1, (state.dataPage || 1) + direction);
        render();
      });
    });
    document.querySelectorAll("[data-action='open-run']").forEach((btn) => {
      btn.addEventListener("click", () => openRun(btn.getAttribute("data-run")));
    });
    document.querySelectorAll("[data-run-key]").forEach((btn) => {
      btn.addEventListener("click", () => openRun(btn.getAttribute("data-run-key")));
    });
    document.querySelectorAll("[data-action='verify-run']").forEach((btn) => {
      btn.addEventListener("click", () => verifyRun(btn.getAttribute("data-run")));
    });
    document.querySelectorAll("[data-action='export-dataset'], [data-action='export-bench']").forEach((btn) => {
      btn.addEventListener("click", () => exportRun(btn.getAttribute("data-run"), btn.getAttribute("data-action") === "export-bench" ? "bench" : "dataset"));
    });

    // ---- guided data entry (developer) ----
    document.querySelectorAll("[data-entry-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const entry = ensureEntryState();
        const preset = btn.getAttribute("data-entry-preset");
        entry.preset = preset;
        if (preset !== "custom") {
          const today = entryToday();
          const offset = preset === "day" ? 0 : (preset === "short" ? 2 : 6);
          entry.start = addIsoDays(today, -offset);
          entry.end = today;
        }
        entryClampDates(entry);
        render();
      });
    });
    document.querySelectorAll("[data-entry-date]").forEach((input) => {
      input.addEventListener("change", () => {
        const entry = ensureEntryState();
        const which = input.getAttribute("data-entry-date");
        const today = entryToday();
        if (which === "start") entry.start = input.value;
        if (which === "end") entry.end = input.value;
        if (!entry.start || !entry.end) return;
        if (entry.start > today) entry.start = today;
        if (entry.end > today) entry.end = today;
        if (isoDaysBetween(entry.start, entry.end) < 0) {
          if (which === "start") entry.end = entry.start;
          else entry.start = entry.end;
        }
        entry.preset = inferEntryPreset(entry.start, entry.end);
        entryClampDates(entry);
        render();
      });
    });
    document.querySelectorAll("[data-entry-field]").forEach((control) => {
      control.addEventListener("change", () => {
        const tr = control.closest("tr[data-entry-kind]");
        if (!tr) return;
        const kind = tr.getAttribute("data-entry-kind");
        const index = Number(tr.getAttribute("data-entry-index"));
        const field = control.getAttribute("data-entry-field");
        const entry = ensureEntryState();
        const row = kind === "logs" ? entry.rows[index] : entry.reviews[index];
        if (!row) return;
        if (field === "passed") {
          row.passed = control.value === "true";
        } else if (field === "duration_sec" || field === "duration_min") {
          row[field] = Number(control.value);
        } else {
          row[field] = control.value;
          if (kind === "logs" && field === "failure_mode_id") {
            const options = ((state.data.entryOptions || {}).questions || []).filter((q) => q.failure_mode_id === row.failure_mode_id);
            row.check_id = options.length ? options[0].check_id : "";
          }
        }
        render();
      });
    });
    document.querySelectorAll("[data-entry-remove]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const entry = ensureEntryState();
        const kind = btn.getAttribute("data-entry-remove");
        const index = Number(btn.getAttribute("data-entry-index"));
        if (kind === "logs") entry.rows.splice(index, 1);
        else entry.reviews.splice(index, 1);
        render();
      });
    });
    document.querySelectorAll("[data-entry-add]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const entry = ensureEntryState();
        const opt = state.data.entryOptions || {};
        const kind = btn.getAttribute("data-entry-add");
        const skills = opt.skills || [];
        const questions = opt.questions || [];
        if (kind === "logs") {
          const last = entry.rows[entry.rows.length - 1];
          const date = last ? last.date : entry.start;
          const skillId = last ? last.failure_mode_id : (skills.length ? skills[0].failure_mode_id : "");
          const options = questions.filter((q) => q.failure_mode_id === skillId);
          entry.rows.push({
            date: date,
            failure_mode_id: skillId,
            check_id: last && last.check_id ? last.check_id : (options.length ? options[0].check_id : ""),
            passed: true,
            duration_sec: 45
          });
        } else {
          entry.reviews.push({
            date: entry.start,
            failure_mode_id: skills.length ? skills[0].failure_mode_id : "",
            action: (opt.maintenance_actions && opt.maintenance_actions[0]) || "定期保养",
            duration_min: 20
          });
        }
        render();
      });
    });
    document.querySelectorAll("[data-entry-option]").forEach((checkbox) => {
      checkbox.addEventListener("change", () => {
        const entry = ensureEntryState();
        const key = checkbox.getAttribute("data-entry-option");
        entry[key] = checkbox.checked;
        render();
      });
    });
    document.querySelectorAll("[data-action='save-entry']").forEach((btn) => {
      btn.addEventListener("click", saveEntry);
    });

    // ---- asset management (developer) ----
    document.querySelectorAll("[data-asset-add-field]").forEach((control) => {
      const field = control.getAttribute("data-asset-add-field");
      control.addEventListener("input", () => {
        const form = ensureAssetAdd();
        if (form) form[field] = control.value;
      });
      control.addEventListener("change", () => {
        const form = ensureAssetAdd();
        if (!form) return;
        form[field] = control.value;
        if (field === "template_id") applyAssetTemplate(form);
        if (field === "template_id" || field === "class_id") render();
      });
    });
    document.querySelectorAll("[data-asset-edit-field]").forEach((control) => {
      const field = control.getAttribute("data-asset-edit-field");
      control.addEventListener("input", () => {
        if (state.assetEdit) state.assetEdit[field] = control.value;
      });
      control.addEventListener("change", () => {
        if (!state.assetEdit) return;
        state.assetEdit[field] = control.value;
        if (field === "class_id") render();
      });
    });
    document.querySelectorAll("[data-asset-edit-open]").forEach((btn) => {
      btn.addEventListener("click", () => startAssetEdit(btn.getAttribute("data-asset-edit-open")));
    });
    document.querySelectorAll("[data-asset-delete]").forEach((btn) => {
      btn.addEventListener("click", () => deleteAsset(btn.getAttribute("data-asset-delete")));
    });
    document.querySelectorAll("[data-action='create-asset']").forEach((btn) => {
      btn.addEventListener("click", createAsset);
    });
    document.querySelectorAll("[data-action='save-asset']").forEach((btn) => {
      btn.addEventListener("click", saveAssetEdit);
    });
    document.querySelectorAll("[data-action='cancel-asset-edit']").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.assetEdit = null;
        render();
      });
    });
  }

  async function runTask(taskId, agent) {
    if (STATIC) return toast("静态报告只读，请在本地 UI 中运行任务", true);
    if (agent === "llm" || agent === "llm_loop") {
      const mode = agent === "llm_loop" ? "工具循环 LLM（多轮读文件/计算/写输出，调用次数更多）" : "单轮 LLM";
      const ok = window.confirm("将调用真实模型（" + mode + "），可能产生 API 费用，耗时数秒到数十秒甚至更久。确认继续？");
      if (!ok) return;
    }
    state.loading = true;
    toast("正在运行 " + taskId + " …");
    try {
      const result = await api("/api/run", {
        method: "POST",
        body: JSON.stringify({
          task_id: taskId,
          workspace: state.workspace,
          agent: agent,
          confirm: agent !== "reference"
        })
      });
      toast("运行完成：" + (result.run_key || ""));
      await loadData();
      state.runKey = result.run_key;
      state.runDetail = null;
      state.view = "runs";
      if (result.run_key) await loadRunDetail(result.run_key);
      render();
    } catch (err) {
      toast("运行失败：" + err.message, true);
    } finally {
      state.loading = false;
    }
  }

  async function openRun(runKey) {
    state.runKey = runKey;
    state.view = "runs";
    if (STATIC) {
      state.runDetail = { message: "静态报告只包含最近运行摘要；交互详情请在本地 UI 中查看。" };
      render();
      return;
    }
    state.runDetail = null;
    render();
    await loadRunDetail(runKey);
  }

  async function loadRunDetail(runKey) {
    if (STATIC) return;
    try {
      state.runDetail = await api("/api/run?key=" + encodeURIComponent(runKey));
      render();
    } catch (err) {
      state.runDetail = { message: "加载失败：" + err.message };
      render();
    }
  }

  async function verifyRun(runKey) {
    if (STATIC) return;
    try {
      const result = await api("/api/verify", { method: "POST", body: JSON.stringify({ run_key: runKey }) });
      toast(result.passed ? "验证通过" : "验证未通过");
      await loadRunDetail(runKey);
      await loadData();
      render();
    } catch (err) {
      toast("验证失败：" + err.message, true);
    }
  }

  async function exportRun(runKey, format) {
    if (STATIC) return;
    try {
      const result = await api("/api/export", { method: "POST", body: JSON.stringify({ run_key: runKey, format: format }) });
      toast("已导出：" + result.path);
    } catch (err) {
      toast("导出失败：" + err.message, true);
    }
  }

  async function saveManifest() {
    if (STATIC) return;
    const editor = $("#manifest-editor");
    if (!editor) return;
    let parsed;
    try {
      parsed = JSON.parse(editor.value);
    } catch (err) {
      return toast("Manifest JSON 解析失败：" + err.message, true);
    }
    if (!window.confirm("保存 manifest 并重新生成当前工作空间的 tasks/reference？这会覆盖任务定义与隐藏参考答案。")) return;
    try {
      const result = await api("/api/manifest", {
        method: "POST",
        body: JSON.stringify({ workspace: state.workspace, manifest: parsed })
      });
      const count = result.built && result.built.tasks ? result.built.tasks.length : 0;
      toast("已保存并重新生成 " + count + " 个任务");
      await loadData();
      render();
    } catch (err) {
      toast("保存失败：" + err.message, true);
    }
  }

  async function buildWorkspace() {
    if (STATIC) return;
    try {
      const result = await api("/api/build", {
        method: "POST",
        body: JSON.stringify({ workspace: state.workspace })
      });
      toast("已重新生成 " + ((result.tasks || []).length) + " 个任务");
      await loadData();
      render();
    } catch (err) {
      toast("重新生成失败：" + err.message, true);
    }
  }

  async function uploadData() {
    if (STATIC) return;
    const fileInput = $("#upload-file");
    const file = fileInput && fileInput.files && fileInput.files[0];
    if (!file) return toast("请先选择要上传的文件", true);
    const pathInput = $("#upload-path");
    const filename = ((pathInput && pathInput.value) || file.name).trim();
    let content;
    try {
      content = await file.text();
    } catch (err) {
      return toast("读取文件失败：" + err.message, true);
    }
    try {
      const result = await api("/api/upload", {
        method: "POST",
        body: JSON.stringify({ workspace: state.workspace, filename: filename, content: content })
      });
      toast("已上传：" + result.path + (result.rows == null ? "" : "（" + result.rows + " 行）") + "；请重新生成任务");
      const note = $("#upload-note");
      if (note) note.textContent = result.note || "上传成功";
    } catch (err) {
      toast("上传失败：" + err.message, true);
    }
  }

  async function calibrateWorkspace() {
    if (STATIC) return;
    toast("正在运行评分校准…");
    try {
      const result = await api("/api/calibrate", {
        method: "POST",
        body: JSON.stringify({ workspace: state.workspace })
      });
      const tasks = (result.report && result.report.tasks) || [];
      toast("校准完成：" + tasks.length + " 个任务");
      await loadData();
      render();
    } catch (err) {
      toast("校准失败：" + err.message, true);
    }
  }

  function render() {
    updateTopbar();
    renderNav();
    renderMain();
  }

  async function renderLogin(message) {
    state.data = null;
    state.user = null;
    state.mode = "asset";
    document.body.classList.add("login-mode");
    const nav = $("#nav");
    if (nav) nav.innerHTML = "";
    const select = $("#workspace-select");
    if (select) select.disabled = true;
    let status = { configured: true, bootstrap_hint: "" };
    try {
      status = await api("/api/auth/status");
    } catch (err) {
      status = { configured: true, bootstrap_hint: "" };
    }
    const hint = status.configured
      ? "使用本地账户登录。登录、权限与数据变更会写入本地审计日志。"
      : "尚未配置本地用户。请在项目目录执行 <code>" + esc(status.bootstrap_hint || "python -m planttrace user create admin --role admin") + "</code>，再刷新页面。";
    app().innerHTML =
      '<div class="card login-card">' +
      "<h2>登录 PlantTrace</h2>" +
      '<p class="muted-small">' + (message ? esc(message) + "<br>" : "") + hint + "</p>" +
      (status.configured
        ? '<form id="login-form" class="login-form">' +
          '<label>用户名<input id="login-username" class="input" name="username" autocomplete="username" required></label>' +
          '<label>密码<input id="login-password" class="input" name="password" type="password" autocomplete="current-password" required></label>' +
          '<button class="btn primary" type="submit">登录</button>' +
          '<span id="login-error" class="muted-small login-error"></span>' +
          "</form>"
        : "") +
      "</div>";
    const form = $("#login-form");
    if (form) {
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const button = form.querySelector("button[type=submit]");
        const errorEl = $("#login-error");
        if (errorEl) errorEl.textContent = "";
        if (button) button.disabled = true;
        try {
          const result = await api("/api/auth/login", {
            method: "POST",
            body: JSON.stringify({
              username: $("#login-username").value,
              password: $("#login-password").value
            })
          });
          state.user = result.user;
          state.mode = "asset";
          document.body.classList.remove("login-mode");
          await loadData();
          render();
          toast("已登录：" + (state.user.display_name || state.user.username));
        } catch (err) {
          if (errorEl) errorEl.textContent = err.message;
          if (button) button.disabled = false;
        }
      });
    }
  }

  async function logout() {
    try {
      await api("/api/auth/logout", { method: "POST" });
    } catch (err) {
      /* session may already be expired; still return to the login screen */
    }
    state.workspace = null;
    state.taskId = null;
    state.runKey = null;
    state.runDetail = null;
    await renderLogin("已退出登录");
  }

  async function init() {
    try {
      if (STATIC && EMBEDDED) {
        state.workspace = EMBEDDED.workspace_id || (EMBEDDED.overview && EMBEDDED.overview.workspace_id) || null;
      }
      if (!STATIC) {
        try {
          const me = await api("/api/auth/me");
          state.user = me.user;
        } catch (err) {
          if (err.status === 401) {
            await renderLogin();
            return;
          }
          throw err;
        }
      }
      await loadData();
      if (STATIC) {
        state.mode = "asset";
      }
      render();
    } catch (err) {
      app().innerHTML = '<div class="card"><div class="empty">加载失败：' + esc(err.message) + "</div></div>";
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const toggle = $("#toggle-mode");
    if (toggle) {
      toggle.addEventListener("click", () => {
        if (STATIC || viewerRole()) return;
        state.mode = state.mode === "developer" ? "asset" : "developer";
        if (!allowedViews().includes(state.view)) state.view = "overview";
        render();
      });
    }
    const logoutButton = $("#logout-button");
    if (logoutButton) {
      logoutButton.addEventListener("click", logout);
    }
    init();
  });
})();
