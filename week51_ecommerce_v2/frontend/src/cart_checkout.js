import { apiRequest, escapeHtml, formatCurrency, getToken } from "./api.js";

let activePromo = "";
let pendingIdempotencyKey = "";

function ensureIdempotencyKey() {
  if (!pendingIdempotencyKey) {
    pendingIdempotencyKey = `chk-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  }
  return pendingIdempotencyKey;
}

export async function renderCartCheckout(root, ctx) {
  if (!getToken()) {
    root.innerHTML = `
      <div class="card stack">
        <h2 style="margin: 0;">Shopping Cart</h2>
        <p>Sign in to manage your cart and complete checkout.</p>
        <div><button class="btn btn-primary" id="cartSignInBtn">Sign In</button></div>
      </div>
    `;
    root.querySelector("#cartSignInBtn").addEventListener("click", () => ctx.openAuthModal("login"));
    return;
  }

  async function loadCart() {
    try {
      const qs = activePromo ? `?promo_code=${encodeURIComponent(activePromo)}` : "";
      const quote = await apiRequest(`/api/cart${qs}`);
      const items = quote.items || [];

      if (!items.length) {
        root.innerHTML = `
          <div class="card stack">
            <h2 style="margin: 0;">Your Cart is Empty</h2>
            <p>Browse the storefront to add hardware and accessories.</p>
            <div><button class="btn btn-primary" id="goStoreBtn">Browse Storefront</button></div>
          </div>
        `;
        root.querySelector("#goStoreBtn").addEventListener("click", () => ctx.navigateTo("storefront"));
        return;
      }

      root.innerHTML = `
        <div class="cart-layout">
          <div class="card stack">
            <h2 style="margin: 0;">Cart Items</h2>
            <table class="table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Price</th>
                  <th>Qty</th>
                  <th>Total</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                ${items
                  .map(
                    (item) => `
                    <tr>
                      <td>
                        <strong>${escapeHtml(item.name)}</strong><br>
                        <small style="color: var(--muted);">${escapeHtml(item.sku)}</small>
                      </td>
                      <td>${formatCurrency(item.price)}</td>
                      <td>
                        <div class="row" style="justify-content: flex-start; gap: 0.35rem;">
                          <button class="btn btn-sm qty-dec" data-id="${item.product_id}" data-qty="${item.quantity}">-</button>
                          <span>${item.quantity}</span>
                          <button class="btn btn-sm qty-inc" data-id="${item.product_id}" data-qty="${item.quantity}">+</button>
                        </div>
                      </td>
                      <td>${formatCurrency(item.line_total)}</td>
                      <td>
                        <button class="btn btn-sm btn-danger remove-item" data-id="${item.product_id}">Remove</button>
                      </td>
                    </tr>
                  `
                  )
                  .join("")}
              </tbody>
            </table>
          </div>

          <div class="card stack">
            <h2 style="margin: 0;">Order Summary</h2>
            <div class="row">
              <input class="input" id="promoInput" type="text" value="${escapeHtml(activePromo)}" placeholder="Promo (e.g. PULSE10)" style="flex: 1;">
              <button class="btn btn-sm" id="applyPromoBtn" type="button">Apply</button>
            </div>
            <div class="row"><span>Subtotal</span><strong>${formatCurrency(quote.subtotal)}</strong></div>
            <div class="row"><span>Discount</span><strong>-${formatCurrency(quote.discount_amount)}</strong></div>
            <div class="row"><span>Shipping</span><strong>${formatCurrency(quote.shipping_fee)}</strong></div>
            <div class="row"><span>Tax (8%)</span><strong>${formatCurrency(quote.tax_amount)}</strong></div>
            <hr style="border: 0; border-top: 1px solid var(--border); width: 100%;">
            <div class="row" style="font-size: 1.15rem;"><span>Total</span><strong>${formatCurrency(quote.total_amount)}</strong></div>
            <form id="checkoutForm" class="stack">
              <input class="input" id="shippingAddress" type="text" placeholder="Shipping address (min 5 chars)" required>
              <button class="btn btn-primary" type="submit">Place Idempotent Order</button>
            </form>
          </div>
        </div>
      `;

      root.querySelectorAll(".qty-dec").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const pid = Number(btn.dataset.id);
          const nextQty = Number(btn.dataset.qty) - 1;
          try {
            if (nextQty <= 0) {
              await apiRequest(`/api/cart?product_id=${pid}`, { method: "DELETE" });
            } else {
              await apiRequest("/api/cart", {
                method: "POST",
                body: JSON.stringify({ product_id: pid, quantity: nextQty }),
              });
            }
            await ctx.refreshCartBadge();
            await loadCart();
          } catch (err) {
            ctx.showToast(err.message, "error");
          }
        });
      });

      root.querySelectorAll(".qty-inc").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const pid = Number(btn.dataset.id);
          const nextQty = Number(btn.dataset.qty) + 1;
          try {
            await apiRequest("/api/cart", {
              method: "POST",
              body: JSON.stringify({ product_id: pid, quantity: nextQty }),
            });
            await ctx.refreshCartBadge();
            await loadCart();
          } catch (err) {
            ctx.showToast(err.message, "error");
          }
        });
      });

      root.querySelectorAll(".remove-item").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await apiRequest(`/api/cart?product_id=${btn.dataset.id}`, {
              method: "DELETE",
            });
            await ctx.refreshCartBadge();
            await loadCart();
          } catch (err) {
            ctx.showToast(err.message, "error");
          }
        });
      });

      root.querySelector("#applyPromoBtn").addEventListener("click", async () => {
        const candidate = root.querySelector("#promoInput").value.trim().toUpperCase();
        try {
          await apiRequest("/api/cart/quote", {
            method: "POST",
            body: JSON.stringify({ promo_code: candidate || null }),
          });
          activePromo = candidate;
          ctx.showToast(candidate ? `Promo ${candidate} applied.` : "Promo cleared.", "success");
          await loadCart();
        } catch (err) {
          ctx.showToast(err.message, "error");
        }
      });

      root.querySelector("#checkoutForm").addEventListener("submit", async (event) => {
        event.preventDefault();
        const address = root.querySelector("#shippingAddress").value.trim();
        try {
          const res = await apiRequest("/api/orders/checkout", {
            method: "POST",
            headers: { "Idempotency-Key": ensureIdempotencyKey() },
            body: JSON.stringify({
              shipping_address: address,
              promo_code: activePromo || null,
            }),
          });
          pendingIdempotencyKey = "";
          activePromo = "";
          await ctx.refreshCartBadge();
          ctx.showToast(`Order #${res.order.id} placed successfully.`, "success");
          await ctx.navigateTo("orders");
        } catch (err) {
          ctx.showToast(err.message, "error");
        }
      });
    } catch (err) {
      activePromo = "";
      root.innerHTML = `<div class="card">${escapeHtml(err.message)}</div>`;
    }
  }

  await loadCart();
}
