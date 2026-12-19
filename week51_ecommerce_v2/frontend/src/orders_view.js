import { apiRequest, escapeHtml, formatCurrency, getToken } from "./api.js";

function statusBadgeClass(status) {
  if (status === "delivered" || status === "paid") return "badge-ok";
  if (status === "processing" || status === "shipped" || status === "pending") {
    return "badge-low";
  }
  return "badge-out";
}

export async function renderOrdersView(root, ctx) {
  if (!getToken()) {
    root.innerHTML = `
      <div class="card stack">
        <h2 style="margin: 0;">Order History</h2>
        <p>Sign in to view your orders and fulfillment status.</p>
        <div><button class="btn btn-primary" id="ordersSignInBtn">Sign In</button></div>
      </div>
    `;
    root.querySelector("#ordersSignInBtn").addEventListener("click", () => ctx.openAuthModal("login"));
    return;
  }

  async function loadOrders() {
    try {
      const data = await apiRequest("/api/orders");
      const orders = data.orders || [];
      if (!orders.length) {
        root.innerHTML = '<div class="card">You have not placed any orders yet.</div>';
        return;
      }

      root.innerHTML = `
        <section class="stack">
          <div class="row">
            <h2 style="margin: 0;">Your Orders</h2>
            <button class="btn btn-sm" id="refreshOrdersBtn" type="button">Refresh</button>
          </div>
          ${orders
            .map((ord) => {
              const canCancel = ["pending", "paid", "processing"].includes(ord.status);
              return `
                <article class="card stack">
                  <div class="row">
                    <div>
                      <strong>Order #${ord.id}</strong>
                      <span style="color: var(--muted); font-size: 0.82rem; margin-left: 0.5rem;">
                        ${escapeHtml(ord.created_at || "")}
                      </span>
                    </div>
                    <span class="badge ${statusBadgeClass(ord.status)}">${escapeHtml(ord.status)}</span>
                  </div>
                  <div style="font-size: 0.85rem; color: var(--muted);">
                    Ship to: ${escapeHtml(ord.shipping_address || "N/A")}
                    ${ord.promo_code ? ` | Promo: ${escapeHtml(ord.promo_code)}` : ""}
                  </div>
                  <table class="table">
                    <thead>
                      <tr><th>Item</th><th>Qty</th><th>Unit</th><th>Line Total</th></tr>
                    </thead>
                    <tbody>
                      ${(ord.items || [])
                        .map(
                          (item) => `
                          <tr>
                            <td>${escapeHtml(item.product_name)} (${escapeHtml(item.sku)})</td>
                            <td>${item.quantity}</td>
                            <td>${formatCurrency(item.unit_price)}</td>
                            <td>${formatCurrency(item.line_total)}</td>
                          </tr>
                        `
                        )
                        .join("")}
                    </tbody>
                  </table>
                  <div class="row">
                    <strong>Total: ${formatCurrency(ord.total_amount)}</strong>
                    ${
                      canCancel
                        ? `<button class="btn btn-sm btn-danger cancel-order-btn" data-id="${ord.id}">Cancel Order</button>`
                        : ""
                    }
                  </div>
                </article>
              `;
            })
            .join("")}
        </section>
      `;

      root.querySelector("#refreshOrdersBtn").addEventListener("click", loadOrders);
      root.querySelectorAll(".cancel-order-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await apiRequest(`/api/orders/${btn.dataset.id}/cancel`, {
              method: "POST",
            });
            ctx.showToast(`Order #${btn.dataset.id} canceled.`, "success");
            await loadOrders();
          } catch (err) {
            ctx.showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      root.innerHTML = `<div class="card">${escapeHtml(err.message)}</div>`;
    }
  }

  await loadOrders();
}
