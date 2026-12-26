import { apiRequest, escapeHtml, formatCurrency, getToken } from "./api.js";

export async function renderBillingPortal(root, ctx) {
  async function loadBilling() {
    try {
      const plansData = await apiRequest("/api/billing/plans");
      const plans = plansData.plans || [];
      let sub = null;
      if (getToken()) {
        const subData = await apiRequest("/api/billing/subscription");
        sub = subData.subscription;
      }

      root.innerHTML = `
        <section class="stack">
          <div class="row">
            <h2 style="margin: 0;">Subscription Billing & Plans</h2>
            ${
              sub && sub.status === "active"
                ? '<button class="btn btn-sm btn-danger" id="cancelSubBtn" type="button">Cancel Subscription</button>'
                : ""
            }
          </div>

          ${
            sub
              ? `<div class="card row">
                  <div>
                    <strong>Current Plan:</strong> ${escapeHtml(sub.plan_name)}
                    <span class="badge ${sub.status === "active" ? "badge-ok" : "badge-out"}" style="margin-left: 0.5rem;">
                      ${escapeHtml(sub.status)}
                    </span>
                  </div>
                  <div style="color: var(--muted); font-size: 0.88rem;">
                    Clients: ${sub.clients_used}/${sub.max_clients} | Monthly Invoices: ${sub.invoices_this_month}/${sub.max_invoices_per_month}
                  </div>
                </div>`
              : '<div class="card">Sign in to manage your active subscription tier.</div>'
          }

          <div class="grid-3">
            ${plans
              .map((plan) => {
                const isCurrent = sub && sub.plan_slug === plan.slug && sub.status === "active";
                return `
                  <article class="card stack" style="justify-content: space-between;">
                    <div class="stack">
                      <div class="row">
                        <h3 style="margin: 0;">${escapeHtml(plan.name)}</h3>
                        ${isCurrent ? '<span class="badge badge-ok">Current</span>' : ""}
                      </div>
                      <div class="kpi-value">${formatCurrency(plan.price_monthly)}<span style="font-size: 0.85rem; color: var(--muted);">/mo</span></div>
                      <ul style="margin: 0; padding-left: 1.2rem; color: var(--muted); font-size: 0.88rem;">
                        ${(plan.features || []).map((f) => `<li>${escapeHtml(f)}</li>`).join("")}
                      </ul>
                    </div>
                    <button
                      class="btn ${isCurrent ? "" : "btn-primary"} select-plan-btn"
                      data-slug="${escapeHtml(plan.slug)}"
                      ${isCurrent ? "disabled" : ""}
                    >
                      ${isCurrent ? "Active Plan" : `Switch to ${escapeHtml(plan.name)}`}
                    </button>
                  </article>
                `;
              })
              .join("")}
          </div>
        </section>
      `;

      root.querySelector("#cancelSubBtn")?.addEventListener("click", async () => {
        try {
          await apiRequest("/api/billing/cancel", { method: "POST" });
          ctx.showToast("Subscription canceled.", "success");
          await loadBilling();
        } catch (err) {
          ctx.showToast(err.message, "error");
        }
      });

      root.querySelectorAll(".select-plan-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          if (!getToken()) {
            ctx.openAuthModal("login");
            ctx.showToast("Please sign in to switch plans.");
            return;
          }
          try {
            await apiRequest("/api/billing/subscribe", {
              method: "POST",
              body: JSON.stringify({ plan_slug: btn.dataset.slug }),
            });
            ctx.showToast(`Switched to ${btn.dataset.slug} plan.`, "success");
            await loadBilling();
          } catch (err) {
            ctx.showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      root.innerHTML = `<div class="card">${escapeHtml(err.message)}</div>`;
    }
  }

  await loadBilling();
}
