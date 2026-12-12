/**
 * PulseTest Module Coverage Heatmap Panel
 * Displays per-module statement coverage bars and test case breakdown.
 */

export class CoveragePanel {
  constructor(options = {}) {
    this.container = options.container;
    this.run = null;
    this.coverage = [];
    this.cases = [];
  }

  async loadRun(runId) {
    if (!runId || !this.container) return;
    const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/cases`);
    const payload = await res.json();
    if (payload.status === "success") {
      this.run = payload.data.run;
      this.coverage = payload.data.coverage || [];
      this.cases = payload.data.cases || [];
      this.render();
    }
  }

  render() {
    if (!this.container) return;
    const barsHtml =
      this.coverage.length > 0
        ? this.coverage
            .map((c) => {
              const pct = Number(c.coverage_pct || 0);
              return `
                <div class="cov-row">
                  <div class="cov-meta">
                    <span>${c.module_name}</span>
                    <span>${pct.toFixed(1)}% (${c.statements - c.missed}/${c.statements})</span>
                  </div>
                  <div class="cov-bar-track">
                    <div class="cov-bar-fill ${pct < 90 ? "warn" : ""}" style="width: ${Math.min(100, pct)}%"></div>
                  </div>
                </div>`;
            })
            .join("")
        : '<p class="muted">No coverage rows for this run.</p>';

    const casesHtml =
      this.cases.length > 0
        ? `<div class="table-wrap">
             <table class="data-table">
               <thead><tr><th>Test Case</th><th>Tier</th><th>Status</th><th>Duration</th></tr></thead>
               <tbody>
                 ${this.cases
                   .slice(0, 10)
                   .map(
                     (tc) => `<tr>
                       <td>${tc.node_id}</td>
                       <td>${tc.suite_tier}</td>
                       <td><span class="status-badge ${tc.status}">${tc.status}</span></td>
                       <td>${Number(tc.duration_ms).toFixed(1)} ms</td>
                     </tr>`
                   )
                   .join("")}
               </tbody>
             </table>
           </div>`
        : "";

    this.container.innerHTML = `
      <div class="panel-header">
        <span class="panel-title">Coverage & Cases ${this.run ? `(Run #${this.run.id})` : ""}</span>
      </div>
      ${barsHtml}
      ${casesHtml}
    `;
  }
}
