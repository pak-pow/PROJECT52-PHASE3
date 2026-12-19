import {
  apiRequest,
  escapeHtml,
  formatCurrency,
  getToken,
  getUser,
} from "./api.js";

const NEXT_FSM_OPTIONS = {
  pending: ["paid", "canceled"],
  paid: ["processing", "canceled", "refunded"],
  processing: ["shipped", "canceled"],
  shipped: ["delivered"],
  delivered: ["refunded"],
  canceled: [],
  refunded: [],
};

export async function renderAdminPanel(root, ctx) {
  const user = getUser();
  if (!getToken() || !user || user.role !== "admin") {
    root.innerHTML = `
      <div class="card stack">
        <h2 style="margin: 0;">Admin Workbench</h2>
        <p>Administrator credentials are required to access analytics, SKU restock, and order FSM controls.</p>
        <div><button class="btn btn-primary" id="adminSignInBtn">Sign In as Admin</button></div>
      </div>
    `;
    root.querySelector("#adminSignInBtn").addEventListener("click", () => ctx.openAuthModal("login"));
    return;
  }

  async function loadAdmin() {
    try {
      const [analytics, lowStock, ordersData] = await Promise.all([
        apiRequest("/api/admin/analytics"),
        apiRequest("/api/admin/low-stock"),
        apiRequest("/api/admin/orders"),
      ]);

      const rev = analytics.revenue || {};
      const lowItems = lowStock.low_stock_items || [];
      const orders = ordersData.orders || [];
      const topSkus = analytics.top_skus || [];

      root.innerHTML = `
        <section class="stack">
          <div class="row">
            <h2 style="margin: 0;">Admin Operations & Revenue Analytics</h2>
            <button class="btn btn-sm" id="adminRefreshBtn" type="button">Refresh</button>
          </div>

          <div class="kpi-grid">
            <div class="card"><div class="kpi-label">Gross Revenue</div><div class="kpi-value">${formatCurrency(rev.gross_revenue)}</div></div>
            <div class="card"><div class="kpi-label">Net Revenue</div><div class="kpi-value">${formatCurrency(rev.net_revenue)}</div></div>
            <div class="card"><div class="kpi-label">Active Orders</div><div class="kpi-value">${rev.active_orders || 0}</div></div>
            <div class="card"><div class="kpi-label">Average Order Value</div><div class="kpi-value">${formatCurrency(rev.average_order_value)}</div></div>
          </div>

          <div class="admin-grid">
            <div class="card stack">
              <h3 style="margin: 0;">Low-Stock Alerts (${lowItems.length})</h3>
              ${
                lowItems.length
                  ? `
                <table class="table">
                  <thead><tr><th>SKU</th><th>Product</th><th>Avail</th><th>Action</th></tr></thead>
                  <tbody>
                    ${lowItems
                      .map(
                        (item) => `
                        <tr>
                          <td>${escapeHtml(item.sku)}</td>
                          <td>${escapeHtml(item.name)}</td>
                          <td><span class="badge badge-low">${item.available_stock}</span></td>
                          <td><button class="btn btn-sm btn-primary restock-btn" data-id="${item.id}">+10 Restock</button></td>
                        </tr>
                      `
                      )
                      .join("")}
                  </tbody>
                </table>
              `
                  : "<p style=\"color: var(--muted);\">All active SKUs are above low-stock thresholds.</p>"
              }
            </div>

            <div class="card stack">
              <h3 style="margin: 0;">Create Catalog SKU</h3>
              <form id="createSkuForm" class="stack">
                <div class="row">
                  <input class="input" id="newSku" placeholder="SKU (e.g. HUB-USB-09)" required style="flex: 1;">
                  <input class="input" id="newCategory" placeholder="Category" required style="flex: 1;">
                </div>
                <input class="input" id="newName" placeholder="Product Name" required>
                <div class="row">
                  <input class="input" id="newPrice" type="number" step="0.01" placeholder="Price ($)" required style="flex: 1;">
                  <input class="input" id="newStock" type="number" placeholder="Initial Stock" required style="flex: 1;">
                </div>
                <button class="btn btn-primary" type="submit">Create Product</button>
              </form>
            </div>
          </div>

          <div class="card stack">
            <h3 style="margin: 0;">Top Selling SKUs</h3>
            ${
              topSkus.length
                ? `
              <table class="table">
                <thead><tr><th>SKU</th><th>Product</th><th>Units Sold</th><th>Revenue</th></tr></thead>
                <tbody>
                  ${topSkus
                    .map(
                      (s) => `
                      <tr>
                        <td>${escapeHtml(s.sku)}</td>
                        <td>${escapeHtml(s.product_name)}</td>
                        <td>${s.units_sold}</td>
                        <td>${formatCurrency(s.revenue)}</td>
                      </tr>
                    `
                    )
                    .join("")}
                </tbody>
              </table>
            `
                : "<p style=\"color: var(--muted);\">No completed order items yet.</p>"
            }
          </div>

          <div class="card stack">
            <h3 style="margin: 0;">Order Fulfillment FSM (${orders.length})</h3>
            ${
              orders.length
                ? `
              <table class="table">
                <thead><tr><th>ID</th><th>User</th><th>Total</th><th>Status</th><th>Transition</th></tr></thead>
                <tbody>
                  ${orders
                    .map((ord) => {
                      const nexts = NEXT_FSM_OPTIONS[ord.status] || [];
                      return `
                        <tr>
                          <td>#${ord.id}</td>
                          <td>User ${ord.user_id}</td>
                          <td>${formatCurrency(ord.total_amount)}</td>
                          <td><span class="badge badge-low">${escapeHtml(ord.status)}</span></td>
                          <td>
                            <div class="row" style="justify-content: flex-start; gap: 0.35rem;">
                              ${
                                nexts.length
                                  ? nexts
                                      .map(
                                        (st) => `
                                      <button class="btn btn-sm fsm-btn" data-id="${ord.id}" data-status="${st}">
                                        ${escapeHtml(st)}
                                      </button>
                                    `
                                      )
                                      .join("")
                                  : '<span style="color: var(--muted);">Terminal</span>'
                              }
                            </div>
                          </td>
                        </tr>
                      `;
                    })
                    .join("")}
                </tbody>
              </table>
            `
                : "<p style=\"color: var(--muted);\">No orders found.</p>"
            }
          </div>
        </section>
      `;

      root.querySelector("#adminRefreshBtn").addEventListener("click", loadAdmin);

      root.querySelectorAll(".restock-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await apiRequest(`/api/products/${btn.dataset.id}/restock`, {
              method: "POST",
              body: JSON.stringify({ quantity: 10, note: "Admin quick restock" }),
            });
            ctx.showToast("Restocked +10 units.", "success");
            await loadAdmin();
          } catch (err) {
            ctx.showToast(err.message, "error");
          }
        });
      });

      root.querySelector("#createSkuForm").addEventListener("submit", async (event) => {
        event.preventDefault();
        try {
          await apiRequest("/api/products", {
            method: "POST",
            body: JSON.stringify({
              sku: root.querySelector("#newSku").value.trim(),
              category: root.querySelector("#newCategory").value.trim(),
              name: root.querySelector("#newName").value.trim(),
              price: Number(root.querySelector("#newPrice").value),
              stock: Number(root.querySelector("#newStock").value),
            }),
          });
          ctx.showToast("New SKU created.", "success");
          await loadAdmin();
        } catch (err) {
          ctx.showToast(err.message, "error");
        }
      });

      root.querySelectorAll(".fsm-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await apiRequest(`/api/admin/orders/${btn.dataset.id}/status`, {
              method: "PUT",
              body: JSON.stringify({ status: btn.dataset.status }),
            });
            ctx.showToast(
              `Order #${btn.dataset.id} -> ${btn.dataset.status}`,
              "success"
            );
            await loadAdmin();
          } catch (err) {
            ctx.showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      root.innerHTML = `<div class="card">${escapeHtml(err.message)}</div>`;
    }
  }

  await loadAdmin();
}
