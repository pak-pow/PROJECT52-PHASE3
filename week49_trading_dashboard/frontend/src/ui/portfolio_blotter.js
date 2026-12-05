/**
 * PulseTrade Portfolio Blotter Component
 * Renders tabbed Positions, Open Orders (with Cancel), and Trade History.
 */

export class PortfolioBlotter {
  /**
   * @param {Object} options
   * @param {HTMLElement} options.container
   * @param {Function} [options.getToken]
   * @param {Function} [options.onDataUpdated]
   */
  constructor(options = {}) {
    this.container = options.container;
    this.getToken = options.getToken || (() => null);
    this.onDataUpdated = options.onDataUpdated || (() => {});
    this.activeTab = "positions";
    this.summary = null;
    this.orders = [];
    this.trades = [];
    this.render();
  }

  async refresh() {
    const token = this.getToken();
    if (!token) {
      this.summary = null;
      this.orders = [];
      this.trades = [];
      this.render();
      return;
    }

    const headers = { Authorization: `Bearer ${token}` };
    try {
      const [sumRes, ordRes, trRes] = await Promise.all([
        fetch("/api/portfolio/summary", { headers }),
        fetch("/api/orders", { headers }),
        fetch("/api/portfolio/trades", { headers }),
      ]);
      const sumData = await sumRes.json();
      const ordData = await ordRes.json();
      const trData = await trRes.json();

      if (sumData.status === "success") {
        this.summary = sumData.data.portfolio;
        this.onDataUpdated(this.summary);
      }
      this.orders = Array.isArray(ordData?.data?.orders)
        ? ordData.data.orders
        : [];
      this.trades = Array.isArray(trData?.data?.trades)
        ? trData.data.trades
        : [];
      this.render();
    } catch (err) {
      // Retain existing state on transient error
    }
  }

  render() {
    if (!this.container) return;
    const token = this.getToken();

    let bodyHtml = "";
    if (!token) {
      bodyHtml =
        '<p class="metric-label">Sign in to view positions, open orders, and fills.</p>';
    } else if (this.activeTab === "positions") {
      const positions = this.summary?.positions || [];
      bodyHtml =
        positions.length > 0
          ? `<table class="data-table">
               <thead><tr><th>Symbol</th><th>Qty</th><th>Avg Cost</th><th>Last</th><th>Mkt Value</th><th>Unrealized P&L</th></tr></thead>
               <tbody>
                 ${positions
                   .map((p) => {
                     const pnl = Number(p.unrealized_pnl || 0);
                     const cls = pnl >= 0 ? "pos-change" : "neg-change";
                     return `<tr>
                       <td><strong>${p.symbol}</strong></td>
                       <td>${Number(p.quantity).toFixed(2)}</td>
                       <td>$${Number(p.avg_cost).toFixed(2)}</td>
                       <td>$${Number(p.last_price).toFixed(2)}</td>
                       <td>$${Number(p.market_value).toFixed(2)}</td>
                       <td class="${cls}">$${pnl.toFixed(2)} (${Number(
                       p.unrealized_pnl_pct
                     ).toFixed(2)}%)</td>
                     </tr>`;
                   })
                   .join("")}
               </tbody>
             </table>`
          : '<p class="metric-label">No open equity positions.</p>';
    } else if (this.activeTab === "orders") {
      bodyHtml =
        this.orders.length > 0
          ? `<table class="data-table">
               <thead><tr><th>ID</th><th>Symbol</th><th>Side</th><th>Type</th><th>Qty</th><th>Price</th><th>Status</th><th>Action</th></tr></thead>
               <tbody>
                 ${this.orders
                   .map((o) => {
                     const canCancel =
                       o.status === "open" || o.status === "partially_filled";
                     return `<tr>
                       <td>#${o.id}</td>
                       <td>${o.symbol}</td>
                       <td class="${
                         o.side === "BUY" ? "pos-change" : "neg-change"
                       }">${o.side}</td>
                       <td>${o.order_type}</td>
                       <td>${o.filled_quantity}/${o.quantity}</td>
                       <td>${
                         o.limit_price
                           ? `$${Number(o.limit_price).toFixed(2)}`
                           : "MKT"
                       }</td>
                       <td>${o.status}</td>
                       <td>${
                         canCancel
                           ? `<button type="button" class="btn btn-xs cancel-order-btn" data-oid="${o.id}">Cancel</button>`
                           : "-"
                       }</td>
                     </tr>`;
                   })
                   .join("")}
               </tbody>
             </table>`
          : '<p class="metric-label">No orders placed yet.</p>';
    } else {
      bodyHtml =
        this.trades.length > 0
          ? `<table class="data-table">
               <thead><tr><th>ID</th><th>Symbol</th><th>Price</th><th>Qty</th><th>Executed</th></tr></thead>
               <tbody>
                 ${this.trades
                   .map(
                     (t) => `<tr>
                       <td>#${t.id}</td>
                       <td>${t.symbol}</td>
                       <td>$${Number(t.price).toFixed(2)}</td>
                       <td>${Number(t.quantity).toFixed(2)}</td>
                       <td>${String(t.executed_at || "")}</td>
                     </tr>`
                   )
                   .join("")}
               </tbody>
             </table>`
          : '<p class="metric-label">No executed trades yet.</p>';
    }

    this.container.innerHTML = `
      <div class="panel-header">
        <span class="panel-title">Portfolio & Blotter</span>
        <div class="blotter-tabs">
          <button type="button" class="btn btn-xs blotter-tab ${
            this.activeTab === "positions" ? "active" : ""
          }" data-tab="positions">Positions</button>
          <button type="button" class="btn btn-xs blotter-tab ${
            this.activeTab === "orders" ? "active" : ""
          }" data-tab="orders">Orders</button>
          <button type="button" class="btn btn-xs blotter-tab ${
            this.activeTab === "trades" ? "active" : ""
          }" data-tab="trades">Trades</button>
        </div>
      </div>
      <div class="table-scroll">${bodyHtml}</div>
    `;

    this.container.querySelectorAll(".blotter-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.activeTab = btn.getAttribute("data-tab");
        this.render();
      });
    });

    this.container.querySelectorAll(".cancel-order-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const oid = btn.getAttribute("data-oid");
        await fetch(`/api/orders/${encodeURIComponent(oid)}`, {
          method: "DELETE",
          headers: { Authorization: `Bearer ${this.getToken()}` },
        });
        await this.refresh();
      });
    });
  }
}
