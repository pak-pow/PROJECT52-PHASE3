/**
 * PulseTest AST Mutation Panel
 * Displays mutation score KPIs, mutant breakdown, and campaign trigger.
 */

export class MutationPanel {
  constructor(options = {}) {
    this.container = options.container;
    this.onMutationCompleted = options.onMutationCompleted || (() => {});
    this.latest = null;
  }

  async load() {
    const res = await fetch("/api/mutations");
    const payload = await res.json();
    const list = payload?.data?.mutations || [];
    this.latest = list.length > 0 ? list[0] : null;
    this.render();
  }

  async runCampaign() {
    const btn = document.getElementById("runMutationBtn");
    if (btn) btn.disabled = true;
    try {
      const res = await fetch("/api/mutations/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ max_mutants: 12 }),
      });
      const payload = await res.json();
      if (res.ok && payload.status === "success") {
        this.latest = payload.data.mutation;
        this.render();
        this.onMutationCompleted();
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  render() {
    if (!this.container) return;
    const m = this.latest;
    const details = Array.isArray(m?.details) ? m.details : [];

    const kpis = m
      ? `<div class="kpi-row">
           <div class="kpi-box"><div class="kpi-val">${Number(m.mutation_score).toFixed(1)}%</div><div class="kpi-lbl">Mutation Score</div></div>
           <div class="kpi-box"><div class="kpi-val">${m.killed_mutants}</div><div class="kpi-lbl">Killed</div></div>
           <div class="kpi-box"><div class="kpi-val">${m.survived_mutants}</div><div class="kpi-lbl">Survived</div></div>
         </div>`
      : '<p class="muted">No AST mutation campaign run yet.</p>';

    const tableHtml =
      details.length > 0
        ? `<div class="table-wrap">
             <table class="data-table">
               <thead><tr><th>#</th><th>Type</th><th>Line</th><th>Change</th><th>Status</th></tr></thead>
               <tbody>
                 ${details
                   .map(
                     (d) => `<tr>
                       <td>${d.mutant_id}</td>
                       <td>${d.operator_type}</td>
                       <td>L${d.line}</td>
                       <td>${d.original} -> ${d.mutated}</td>
                       <td><span class="status-badge ${d.status}">${d.status}</span></td>
                     </tr>`
                   )
                   .join("")}
               </tbody>
             </table>
           </div>`
        : "";

    this.container.innerHTML = `
      <div class="panel-header">
        <span class="panel-title">AST Mutation Engine</span>
        <button type="button" class="btn btn-primary btn-xs" id="runMutationBtn">Run Mutants</button>
      </div>
      ${kpis}
      ${tableHtml}
    `;

    document
      .getElementById("runMutationBtn")
      ?.addEventListener("click", () => this.runCampaign());
  }
}
