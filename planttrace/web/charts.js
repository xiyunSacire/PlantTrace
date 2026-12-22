/* PlantTrace charts: dependency-free SVG/HTML helpers. */
(function () {
  "use strict";

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function clamp01(value) {
    const n = Number(value);
    if (!Number.isFinite(n)) return 0;
    return Math.max(0, Math.min(1, n));
  }

  function pct(value) {
    if (value == null || !Number.isFinite(Number(value))) return "—";
    return Math.round(Number(value) * 100) + "%";
  }

  function radar(items, options) {
    options = options || {};
    const data = Array.isArray(items) ? items : [];
    const size = 330;
    const cx = 165;
    const cy = 165;
    const radius = 104;
    const n = Math.max(1, data.length);
    const point = (index, value) => {
      const angle = -Math.PI / 2 + (index * 2 * Math.PI) / n;
      const r = radius * clamp01(value);
      return [cx + Math.cos(angle) * r, cy + Math.sin(angle) * r];
    };
    const grid = [0.25, 0.5, 0.75, 1].map((level) => {
      const pts = data.map((_, i) => point(i, level).map((v) => v.toFixed(1)).join(",")).join(" ");
      return '<polygon points="' + pts + '" fill="none" stroke="#e2e8f0" stroke-width="1"/>';
    }).join("");
    const axes = data.map((_, i) => {
      const [x, y] = point(i, 1);
      return '<line x1="' + cx + '" y1="' + cy + '" x2="' + x.toFixed(1) + '" y2="' + y.toFixed(1) + '" stroke="#e2e8f0" stroke-width="1"/>';
    }).join("");
    const valuePts = data.map((item, i) => point(i, item.value).map((v) => v.toFixed(1)).join(",")).join(" ");
    const dots = data.map((item, i) => {
      const [x, y] = point(i, item.value);
      return '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="3.5" fill="#5b5bd6" stroke="#fff" stroke-width="1.5"><title>' +
        esc(item.label) + ": " + pct(item.value) + "</title></circle>";
    }).join("");
    const labels = data.map((item, i) => {
      const angle = -Math.PI / 2 + (i * 2 * Math.PI) / n;
      const lx = cx + Math.cos(angle) * (radius + 26);
      const ly = cy + Math.sin(angle) * (radius + 22);
      const anchor = lx < cx - 8 ? "end" : (lx > cx + 8 ? "start" : "middle");
      return '<text x="' + lx.toFixed(1) + '" y="' + ly.toFixed(1) + '" text-anchor="' + anchor +
        '" font-size="11" fill="#475569">' + esc(item.label) + "</text>" +
        '<text x="' + lx.toFixed(1) + '" y="' + (ly + 13).toFixed(1) + '" text-anchor="' + anchor +
        '" font-size="10" fill="#94a3b8">' + pct(item.value) + "</text>";
    }).join("");
    return '<svg viewBox="0 0 ' + size + " " + size + '" role="img" aria-label="' + esc(options.title || "健康指数雷达图") + '">' +
      grid + axes + '<polygon points="' + valuePts + '" fill="rgba(91,91,214,.18)" stroke="#5b5bd6" stroke-width="2"/>' +
      dots + labels + "</svg>";
  }

  function lineChart(points, options) {
    options = options || {};
    const data = Array.isArray(points) ? points : [];
    const width = 620;
    const height = 270;
    const left = 42;
    const right = 18;
    const top = 18;
    const bottom = 42;
    const plotW = width - left - right;
    const plotH = height - top - bottom;
    const n = data.length;
    const xFor = (i) => n <= 1 ? left + plotW / 2 : left + (plotW * i) / (n - 1);
    const yFor = (v) => top + plotH * (1 - clamp01(v));
    const yTicks = [0, 0.25, 0.5, 0.75, 1].map((v) => {
      const y = yFor(v);
      return '<line x1="' + left + '" y1="' + y.toFixed(1) + '" x2="' + (width - right) + '" y2="' + y.toFixed(1) +
        '" stroke="#e8edf5" stroke-width="1"/><text x="' + (left - 8) + '" y="' + (y + 4).toFixed(1) +
        '" text-anchor="end" font-size="10" fill="#94a3b8">' + Math.round(v * 100) + "%</text>";
    }).join("");
    if (!n) return '<div class="empty">暂无趋势数据</div>';
    const linePts = data.map((item, i) => xFor(i).toFixed(1) + "," + yFor(item.value).toFixed(1)).join(" ");
    const area = n <= 1 ? "" : "M " + linePts + " L " + xFor(n - 1).toFixed(1) + "," + (top + plotH) +
      " L " + xFor(0).toFixed(1) + "," + (top + plotH) + " Z";
    const dots = data.map((item, i) => {
      const x = xFor(i).toFixed(1);
      const y = yFor(item.value).toFixed(1);
      return '<circle cx="' + x + '" cy="' + y + '" r="3.5" fill="#7c3aed" stroke="#fff" stroke-width="1.5"><title>' +
        esc(item.label) + ": " + pct(item.value) + "</title></circle>";
    }).join("");
    const xLabels = data.map((item, i) => {
      const step = Math.max(1, Math.ceil(n / 7));
      if (i % step !== 0 && i !== n - 1) return "";
      return '<text x="' + xFor(i).toFixed(1) + '" y="' + (height - 14) + '" text-anchor="middle" font-size="10" fill="#94a3b8">' +
        esc(String(item.label).slice(5)) + "</text>";
    }).join("");
    return '<svg viewBox="0 0 ' + width + " " + height + '" role="img" aria-label="' + esc(options.title || "健康指数趋势") + '">' +
      yTicks +
      (area ? '<path d="' + area + '" fill="rgba(124,58,237,.10)"/>' : "") +
      '<polyline points="' + linePts + '" fill="none" stroke="#7c3aed" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>' +
      dots + xLabels + "</svg>";
  }

  function barChart(items, options) {
    options = options || {};
    const data = Array.isArray(items) ? items : [];
    if (!data.length) return '<div class="empty">暂无数据</div>';
    return data.map((item) => {
      const value = clamp01(item.value);
      const threshold = item.threshold == null ? options.threshold : item.threshold;
      const low = threshold != null ? value < threshold : value < 0.6;
      const marker = threshold == null ? "" :
        '<span style="position:absolute;left:' + (clamp01(threshold) * 100).toFixed(1) + '%;top:0;bottom:0;width:2px;background:#334155;opacity:.55"></span>';
      return '<div class="bar-row" title="' + esc(item.label) + ": " + pct(item.value) + '">' +
        '<div class="bar-label">' + esc(item.label) + "</div>" +
        '<div class="bar-track">' + marker + '<div class="bar-fill' + (low ? " low" : "") + '" style="width:' + (value * 100).toFixed(1) + '%"></div></div>' +
        '<div class="bar-value">' + pct(item.value) + "</div></div>";
    }).join("");
  }

  function heatColor(value) {
    if (value == null || !Number.isFinite(Number(value))) return "#f1f5f9";
    const v = clamp01(value);
    const hue = v * 120;
    return "hsl(" + hue.toFixed(0) + ", 62%, 42%)";
  }

  function heatmap(data, options) {
    options = options || {};
    if (!data || !Array.isArray(data.dates) || !Array.isArray(data.skills)) {
      return '<div class="empty">暂无热力图数据</div>';
    }
    const dates = data.dates;
    const skills = data.skills;
    const cells = data.cells || [];
    const map = {};
    cells.forEach((cell) => { map[cell.date + "|" + cell.failure_mode_id] = cell; });
    const cols = "150px repeat(" + Math.max(1, dates.length) + ", minmax(48px, 1fr))";
    const header = '<div class="heatmap" style="grid-template-columns:' + cols + '">' +
      '<div class="heat-label">故障模式</div>' +
      dates.map((d) => '<div class="heat-label" style="text-align:center">' + esc(String(d).slice(5)) + "</div>").join("") +
      skills.map((skill) => {
        const row = '<div class="heat-label" title="' + esc(skill.failure_mode_name) + '">' + esc(skill.failure_mode_name) + "</div>";
        const cellsHtml = dates.map((d) => {
          const cell = map[d + "|" + skill.failure_mode_id];
          if (!cell || cell.pass_rate == null) {
            return '<div class="heat-cell empty" title="' + esc(d + " " + skill.failure_mode_name + " 无记录") + '">—</div>';
          }
          const title = d + " " + skill.failure_mode_name + "：" + cell.passed + "/" + cell.checks + "（" + pct(cell.pass_rate) + "）";
          return '<div class="heat-cell" style="background:' + heatColor(cell.pass_rate) + '" title="' + esc(title) + '">' +
            Math.round(cell.pass_rate * 100) + "</div>";
        }).join("");
        return row + cellsHtml;
      }).join("") + "</div>";
    return header;
  }

  function planDays(days) {
    const list = Array.isArray(days) ? days : [];
    if (!list.length) return '<div class="empty">暂无保养与点检计划</div>';
    return '<div class="day-grid">' + list.map((day) => {
      const items = (day.items || []).map((item) =>
        '<div class="day-item"><b>' + esc(item.failure_mode_name || item.failure_mode_id) + " · " + esc(item.minutes) + " 分钟</b>" +
        esc(item.activity || "") + "</div>"
      ).join("");
      return '<div class="day-card"><div class="date">' + esc(day.date) + '</div><div class="minutes">' +
        esc(day.total_minutes) + " 分钟</div>" + (items || '<div class="muted-small">休息 / 暂无安排</div>') + "</div>";
    }).join("") + "</div>";
  }

  window.PlantTraceCharts = { esc, pct, radar, lineChart, barChart, heatmap, planDays };
})();
