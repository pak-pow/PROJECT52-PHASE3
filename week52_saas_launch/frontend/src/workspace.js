import { apiRequest, escapeHtml, formatCurrency, getToken } from "./api.js";

function invoiceBadge(status) {
  if (status === "paid") return "badge-ok";
  if (status === "sent" || status === "draft") return "badge-low";
  return "badge-out";
}

export async function renderWorkspace(root, ctx) {
  if (!getToken()) {
    root.innerHTML = `
      <div class="card stack">
        <h2 style="margin: 0;">Freelancer Client & Invoice Workspace</h2>
        <p style="color: var(--muted);">
          Sign in or register to manage clients, generate multi-line invoices, and track payments.
        </p>
        <div>
          <button class="btn btn-primary" id="wsSignInBtn" type="button">Sign In / Try Demo</button>
        </div>
      </div>
    `;
    root.querySelector("#wsSignInBtn").addEventListener("click", () => ctx.openAuthModal("login"));
    return;
  }

  async function loadWorkspace() {
    try {
      const [clientsData, invoicesData, subData] = await Promise.all([
        apiRequest("/api/clients"),
        apiRequest("/api/invoices"),
        apiRequest("/api/billing/subscription"),
      ]);
      const clients = clientsData.clients || [];
      const invoices = invoicesData.invoices || [];
      const sub = subData.subscription || {};

      root.innerHTML = `
        <section class="stack">
          <div class="kpi-grid">
            <div class="card">
              <div class="kpi-label">Active Plan</div>
              <div class="kpi-value">${escapeHtml(sub.plan_name || "Starter Free")}</div>
            </div>
            <div class="card">
              <div class="kpi-label">Clients Used</div>
              <div class="kpi-value">${sub.clients_used || 0} / ${sub.max_clients || 3}</div>
            </div>
            <div class="card">
              <div class="kpi-label">Monthly Invoices</div>
              <div class="kpi-value">${sub.invoices_this_month || 0} / ${sub.max_invoices_per_month || 5}</div>
            </div>
          </div>

          <div class="grid-2">
            <div class="card stack">
              <h3 style="margin: 0;">Add Client</h3>
              <form id="createClientForm" class="stack">
                <input class="input" id="clientName" placeholder="Client Name" required>
                <input class="input" id="clientEmail" type="email" placeholder="Billing Email" required>
                <input class="input" id="clientCompany" placeholder="Company (optional)">
                <button class="btn btn-primary" type="submit">Create Client</button>
              </form>
              <h4 style="margin: 0.5rem 0 0;">Client Directory (${clients.length})</h4>
              ${
                clients.length
                  ? `<table class="table">
                      <thead><tr><th>Name</th><th>Email</th><th>Company</th></tr></thead>
                      <tbody>
                        ${clients
                          .map(
                            (c) => `
                            <tr>
                              <td>${escapeHtml(c.name)}</td>
                              <td>${escapeHtml(c.email)}</td>
                              <td>${escapeHtml(c.company || "-")}</td>
                            </tr>
                          `
                          )
                          .join("")}
                      </tbody>
                    </table>`
                  : '<p style="color: var(--muted);">No clients yet.</p>'
              }
            </div>

            <div class="card stack">
              <h3 style="margin: 0;">Create Invoice</h3>
              ${
                clients.length
                  ? `<form id="createInvoiceForm" class="stack">
                      <select class="select" id="invClientId" required>
                        ${clients
                          .map(
                            (c) => `<option value="${c.id}">${escapeHtml(c.name)} (${escapeHtml(c.email)})</option>`
                          )
                          .join("")}
                      </select>
                      <input class="input" id="invDesc" placeholder="Line item description" required>
                      <div class="row">
                        <input class="input" id="invQty" type="number" min="1" value="1" placeholder="Qty" style="flex: 1;" required>
                        <input class="input" id="invPrice" type="number" step="0.01" min="0" value="150" placeholder="Unit Price ($)" style="flex: 1;" required>
                      </div>
                      <div class="row">
                        <input class="input" id="invDiscount" type="number" step="0.01" min="0" value="0" placeholder="Discount ($)" style="flex: 1;">
                        <input class="input" id="invDueDate" type="date" style="flex: 1;">
                      </div>
                      <button class="btn btn-primary" type="submit">Generate Draft Invoice</button>
                    </form>`
                  : '<p style="color: var(--muted);">Add a client first to create an invoice.</p>'
              }
            </div>
          </div>

          <div class="card stack">
            <div class="row">
              <h3 style="margin: 0;">Invoices (${invoices.length})</h3>
              <button class="btn btn-sm" id="refreshWsBtn" type="button">Refresh</button>
            </div>
            ${
              invoices.length
                ? `<table class="table">
                    <thead>
                      <tr><th>Invoice #</th><th>Client</th><th>Total</th><th>Status</th><th>Actions</th></tr>
                    </thead>
                    <tbody>
                      ${invoices
                        .map(
                          (inv) => `
                          <tr>
                            <td><strong>${escapeHtml(inv.invoice_number)}</strong></td>
                            <td>${escapeHtml(inv.client_name)}</td>
                            <td>${formatCurrency(inv.total_amount)}</td>
                            <td><span class="badge ${invoiceBadge(inv.status)}">${escapeHtml(inv.status)}</span></td>
                            <td>
                              <div class="row" style="justify-content: flex-start; gap: 0.35rem;">
                                ${
                                  inv.status === "draft"
                                    ? `<button class="btn btn-sm btn-primary inv-action" data-id="${inv.id}" data-action="send">Send</button>`
                                    : ""
                                }
                                ${
                                  inv.status === "sent" || inv.status === "overdue"
                                    ? `<button class="btn btn-sm btn-primary inv-action" data-id="${inv.id}" data-action="pay">Mark Paid</button>`
                                    : ""
                                }
                                ${
                                  inv.status === "draft" || inv.status === "sent" || inv.status === "overdue"
                                    ? `<button class="btn btn-sm btn-danger inv-action" data-id="${inv.id}" data-action="void">Void</button>`
                                    : '<span style="color: var(--muted);">Settled</span>'
                                }
                              </div>
                            </td>
                          </tr>
                        `
                        )
                        .join("")}
                    </tbody>
                  </table>`
                : '<p style="color: var(--muted);">No invoices created yet.</p>'
            }
          </div>
        </section>
      `;

      root.querySelector("#refreshWsBtn")?.addEventListener("click", loadWorkspace);

      root.querySelector("#createClientForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await apiRequest("/api/clients", {
            method: "POST",
            body: JSON.stringify({
              name: root.querySelector("#clientName").value.trim(),
              email: root.querySelector("#clientEmail").value.trim(),
              company: root.querySelector("#clientCompany").value.trim(),
            }),
          });
          ctx.showToast("Client created.", "success");
          await loadWorkspace();
        } catch (err) {
          ctx.showToast(err.message, "error");
        }
      });

      root.querySelector("#createInvoiceForm")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await apiRequest("/api/invoices", {
            method: "POST",
            body: JSON.stringify({
              client_id: Number(root.querySelector("#invClientId").value),
              discount_amount: Number(root.querySelector("#invDiscount").value || 0),
              due_date: root.querySelector("#invDueDate").value || "",
              items: [
                {
                  description: root.querySelector("#invDesc").value.trim(),
                  quantity: Number(root.querySelector("#invQty").value),
                  unit_price: Number(root.querySelector("#invPrice").value),
                },
              ],
            }),
          });
          ctx.showToast("Draft invoice generated.", "success");
          await loadWorkspace();
        } catch (err) {
          ctx.showToast(err.message, "error");
        }
      });

      root.querySelectorAll(".inv-action").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await apiRequest(`/api/invoices/${btn.dataset.id}/${btn.dataset.action}`, {
              method: "POST",
            });
            ctx.showToast(`Invoice updated (${btn.dataset.action}).`, "success");
            await loadWorkspace();
          } catch (err) {
            ctx.showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      root.innerHTML = `<div class="card">${escapeHtml(err.message)}</div>`;
    }
  }

  await loadWorkspace();
}
