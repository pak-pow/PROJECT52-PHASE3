/**
 * PulseTest Run Overview Component
 * Displays test run history and triggers suite execution.
 */

export class RunOverviewPanel {
  constructor(options = {}) {
    this.container = options.container;
    this.onSelectRun = options.onSelectRun || (() => {});
    this.onRunCompleted = options.onRunCompleted || (() => {});
    this.runs = [];
    this.suites = [];
    this.selectedRunId = null;
  }

  async load() {
    const [suitesRes, runsRes] = await Promise.all([
      fetch("/api/suites"),
      fetch("/api/runs?limit=15"),
    ]);
    const suitesData = await suitesRes.json();
    const runsData = await runsRes.json();
    this.suites = suitesData?.data?.suites || [];
    this.runs = runsData?.data?.runs || [];
    if (!this.selectedRunId && this.runs.length > 0) {
      this.selectedRunId = this.runs[0].id;
    }
    this.render();
    if (this.selectedRunId) {
      this.onSelectRun(this.selectedRunId);
    }
  }

  async triggerSuite(suiteName) {
    const btn = document.getElementById("triggerSuiteBtn");
    if (btn) btn.disabled = true;
    try {
      const res = await fetch("/api/runs/trigger", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ suite_name: suiteName, trigger_source: "ui" }),
      });
      const data = await res.json();
      if (res.ok && data.status === "success") {
        this.selectedRunId = data.data.run.id;
        await this.load();
        this.onRunCompleted();
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  render() {
    if (!this.container) return;
    const optionsHtml = this.suites
      .map((s) => `<option value="${s.name}">${s.name}</option>`)
      .join("");

    const rowsHtml =
      this.runs.length > 0
        ? this.runs
            .map(
              (r) => `
            <tr class="clickable" data-run-id="${r.id}">
              <td>#${r.id}</td>
              <td>${r.suite_name}</td>
              <td><span class="status-badge ${r.status}">${r.status}</span></td>
              <td>${r.passed_tests}/${r.total_tests}</td>
              <td>${Number(r.coverage_pct).toFixed(1)}%</td>
              <td>${Number(r.duration_ms).toFixed(1)} ms</td>
            </tr>`
            )
            .join("")
        : '<tr><td colspan="6" class="muted">No test runs recorded yet.</td></tr>';

    this.container.innerHTML = `
      <div class="panel-header">
        <span class="panel-title">Test Run History</span>
        <div class="header-controls">
          <select id="suiteSelectInput" class="suite-select">${optionsHtml}</select>
          <button type="button" class="btn btn-primary btn-xs" id="triggerSuiteBtn">Run Suite</button>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>ID</th><th>Suite</th><th>Status</th><th>Pass</th><th>Cov</th><th>Time</th></tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    `;

    document
      .getElementById("triggerSuiteBtn")
      ?.addEventListener("click", () => {
        const sel = document.getElementById("suiteSelectInput");
        this.triggerSuite(sel ? sel.value : "full_pyramid");
      });

    this.container.querySelectorAll("[data-run-id]").forEach((row) => {
      row.addEventListener("click", () => {
        this.selectedRunId = Number(row.getAttribute("data-run-id"));
        this.onSelectRun(this.selectedRunId);
      });
    });
  }
}
