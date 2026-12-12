/**
 * PulseTest Flaky & Quality Gate Panel
 * Displays regressions, flaky tests, and CI/CD quality gate policy evaluation.
 */

export class FlakyGatePanel {
  constructor(options = {}) {
    this.container = options.container;
    this.bannerEl = options.bannerEl;
    this.regressions = [];
    this.flakyTests = [];
    this.evaluation = null;
  }

  async load() {
    const [flakyRes, gateRes] = await Promise.all([
      fetch("/api/flaky"),
      fetch("/api/gates/evaluate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          policy: "production",
          lint_issues: 0,
          security_issues: 0,
        }),
      }),
    ]);
    const flakyData = await flakyRes.json();
    const gateData = await gateRes.json();

    this.regressions = flakyData?.data?.regressions || [];
    this.flakyTests = flakyData?.data?.flaky_tests || [];
    this.evaluation = gateData?.data?.evaluation || null;
    this.renderBanner();
    this.render();
  }

  renderBanner() {
    if (!this.bannerEl || !this.evaluation) return;
    const passed = Boolean(this.evaluation.passed);
    this.bannerEl.className = `gate-banner ${passed ? "pass" : "fail"}`;
    const checksHtml = (this.evaluation.checks || [])
      .map(
        (c) =>
          `<span class="status-badge ${c.passed ? "pass" : "fail"}">${c.name}: ${c.actual}</span>`
      )
      .join(" ");

    this.bannerEl.innerHTML = `
      <div>
        <strong>Quality Gate (${this.evaluation.policy}):</strong>
        <span class="status-badge ${passed ? "pass" : "fail"}">${
      passed ? "PASSED" : "BLOCKED"
    }</span>
      </div>
      <div class="header-controls">${checksHtml}</div>
    `;
  }

  render() {
    if (!this.container) return;
    const flakyRows =
      this.flakyTests.length > 0
        ? `<table class="data-table">
             <thead><tr><th>Test Node</th><th>Transitions</th><th>Score</th></tr></thead>
             <tbody>
               ${this.flakyTests
                 .map(
                   (f) => `<tr>
                     <td>${f.node_id}</td>
                     <td>${f.transitions}</td>
                     <td>${Number(f.flakiness_score).toFixed(2)}</td>
                   </tr>`
                 )
                 .join("")}
             </tbody>
           </table>`
        : '<p class="muted">Zero flaky tests detected across recent runs.</p>';

    const regRows =
      this.regressions.length > 0
        ? `<table class="data-table">
             <thead><tr><th>Regressed Node</th><th>Tier</th></tr></thead>
             <tbody>
               ${this.regressions
                 .map(
                   (r) =>
                     `<tr><td>${r.node_id}</td><td>${r.suite_tier}</td></tr>`
                 )
                 .join("")}
             </tbody>
           </table>`
        : '<p class="muted">Zero regressions detected against previous run.</p>';

    this.container.innerHTML = `
      <div class="panel-header">
        <span class="panel-title">Regressions & Flaky Tests</span>
        <button type="button" class="btn btn-xs" id="refreshGatesBtn">Re-Evaluate</button>
      </div>
      ${regRows}
      ${flakyRows}
    `;

    document
      .getElementById("refreshGatesBtn")
      ?.addEventListener("click", () => this.load());
  }
}
