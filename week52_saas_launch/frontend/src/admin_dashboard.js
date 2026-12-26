import {
  apiRequest,
  escapeHtml,
  formatCurrency,
  getToken,
  getUser,
} from "./api.js";

export async function renderAdminDashboard(root, ctx) {
  const user = getUser();
  if (!getToken() || !user || user.role !== "admin") {
    root.innerHTML = `
      <div class="card stack">
        <h2 style="margin: 0;">Admin SaaS Operations</h2>
        <p style="color: var(--muted);">
          Administrator credentials are required to view MRR analytics, email outbox logs, and system metrics.
        </p>
        <div><button class="btn btn-primary" id="adminLoginBtn" type="button">Sign In as Admin</button></div>
      </div>
    `;
    root.querySelector("#adminLoginBtn").addEventListener("click", () => ctx.openAuthModal("login"));
    return;
  }

  async function loadAdmin() {
    try {
      const [dashboard, metrics] = await Promise.all([
        apiRequest("/api/admin/analytics"),
        apiRequest("/api/metrics"),
      ]);
      const kpis = dashboard.kpis || {};
      const vol = dashboard.invoice_volume || {};
      const users = dashboard.users || [];
      const emails = dashboard.recent_emails || [];

      root.innerHTML = `
        <section class="stack">
          <div class="row">
            <h2 style="margin: 0;">SaaS Analytics & Observability</h2>
            <button class="btn btn-sm" id="adminRefreshBtn" type="button">Refresh</button>
          </div>

          <div class="kpi-grid">
            <div class="card"><div class="kpi-label">MRR</div><div class="kpi-value">${formatCurrency(kpis.mrr)}</div></div>
            <div class="card"><div class="kpi-label">ARR</div><div class="kpi-value">${formatCurrency(kpis.arr)}</div></div>
            <div class="card"><div class="kpi-label">Paid Subscribers</div><div class="kpi-value">${kpis.active_paid_subscribers || 0}</div></div>
            <div class="card"><div class="kpi-label">Churn Rate</div><div class="kpi-value">${Number(kpis.churn_rate_pct || 0).toFixed(1)}%</div></div>
          </div>

          <div class="grid-2">
            <div class="card stack">
              <h3 style="margin: 0;">Invoice Volume</h3>
              <div class="row"><span>Paid Volume</span><strong>${formatCurrency(vol.paid_volume)}</strong></div>
              <div class="row"><span>Outstanding</span><strong>${formatCurrency(vol.outstanding_volume)}</strong></div>
              <div class="row"><span>Total Invoices</span><strong>${vol.total_invoices || 0}</strong></div>
            </div>

            <div class="card stack">
              <h3 style="margin: 0;">Runtime HTTP Metrics</h3>
              <div class="row"><span>Total Requests</span><strong>${metrics.total_requests || 0}</strong></div>
              <div class="row"><span>Avg Latency</span><strong>${metrics.avg_latency_ms || 0} ms</strong></div>
              <div class="row"><span>2xx/3xx vs 4xx/5xx</span><strong>${metrics.status_2xx_3xx || 0} / ${(metrics.status_4xx || 0) + (metrics.status_5xx || 0)}</strong></div>
            </div>
          </div>

          <div class="card stack">
            <h3 style="margin: 0;">Registered Users (${users.length})</h3>
            <table class="table">
              <thead><tr><th>User</th><th>Role</th><th>Plan</th><th>Clients</th><th>Invoices</th></tr></thead>
              <tbody>
                ${users
                  .map(
                    (u) => `
                    <tr>
                      <td>${escapeHtml(u.username)}</td>
                      <td>${escapeHtml(u.role)}</td>
                      <td><span class="badge badge-ok">${escapeHtml(u.plan_slug)} (${escapeHtml(u.subscription_status)})</span></td>
                      <td>${u.client_count}</td>
                      <td>${u.invoice_count}</td>
                    </tr>
                  `
                  )
                  .join("")}
              </tbody>
            </table>
          </div>

          <div class="card stack">
            <h3 style="margin: 0;">Transactional Email Outbox (${emails.length})</h3>
            ${
              emails.length
                ? `<table class="table">
                    <thead><tr><th>Template</th><th>Recipient</th><th>Subject</th><th>Status</th></tr></thead>
                    <tbody>
                      ${emails
                        .map(
                          (e) => `
                          <tr>
                            <td>${escapeHtml(e.template_name)}</td>
                            <td>${escapeHtml(e.recipient_email)}</td>
                            <td>${escapeHtml(e.subject)}</td>
                            <td><span class="badge ${e.status === "sent" ? "badge-ok" : "badge-out"}">${escapeHtml(e.status)}</span></td>
                          </tr>
                        `
                        )
                        .join("")}
                    </tbody>
                  </table>`
                : '<p style="color: var(--muted);">No emails queued yet.</p>'
            }
          </div>
        </section>
      `;

      root.querySelector("#adminRefreshBtn").addEventListener("click", loadAdmin);
    } catch (err) {
      root.innerHTML = `<div class="card">${escapeHtml(err.message)}</div>`;
    }
  }

  await loadAdmin();
}
