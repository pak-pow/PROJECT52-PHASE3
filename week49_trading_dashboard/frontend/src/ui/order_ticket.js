/**
 * PulseTrade Order Entry Ticket Component
 * Handles BUY/SELL order entry across MARKET, LIMIT, STOP, and STOP_LIMIT.
 */

export class OrderTicket {
  /**
   * @param {Object} options
   * @param {HTMLElement} options.container
   * @param {Function} [options.getToken]
   * @param {Function} [options.onOrderSubmitted]
   * @param {Function} [options.onRequireAuth]
   */
  constructor(options = {}) {
    this.container = options.container;
    this.getToken = options.getToken || (() => null);
    this.onOrderSubmitted = options.onOrderSubmitted || (() => {});
    this.onRequireAuth = options.onRequireAuth || (() => {});
    this.symbol = "AAPL";
    this.side = "BUY";
    this.orderType = "MARKET";
    this.lastPrice = 0.0;
    this.availableCash = 0.0;
    this.render();
  }

  setContext({ symbol, lastPrice, availableCash }) {
    if (symbol) this.symbol = symbol;
    if (lastPrice !== undefined) this.lastPrice = Number(lastPrice);
    if (availableCash !== undefined) this.availableCash = Number(availableCash);
    this.updateSummary();
    const titleEl = document.getElementById("ticketSymbolLabel");
    if (titleEl) titleEl.textContent = this.symbol;
  }

  setLimitPrice(price) {
    this.orderType = "LIMIT";
    this.render();
    const limitInput = document.getElementById("ticketLimitPrice");
    if (limitInput) {
      limitInput.value = Number(price).toFixed(2);
      this.updateSummary();
    }
  }

  render() {
    if (!this.container) return;
    const showLimit =
      this.orderType === "LIMIT" || this.orderType === "STOP_LIMIT";
    const showStop =
      this.orderType === "STOP" || this.orderType === "STOP_LIMIT";

    this.container.innerHTML = `
      <div class="panel-header">
        <span class="panel-title">Order Ticket</span>
        <strong id="ticketSymbolLabel">${this.symbol}</strong>
      </div>
      <div class="side-tabs">
        <button type="button" class="side-tab buy ${
          this.side === "BUY" ? "active" : ""
        }" data-side="BUY">BUY</button>
        <button type="button" class="side-tab sell ${
          this.side === "SELL" ? "active" : ""
        }" data-side="SELL">SELL</button>
      </div>
      <form id="orderTicketForm" class="ticket-form">
        <div class="form-group">
          <label for="ticketOrderType">Order Type</label>
          <select id="ticketOrderType" name="order_type">
            ${["MARKET", "LIMIT", "STOP", "STOP_LIMIT"]
              .map(
                (t) =>
                  `<option value="${t}" ${
                    t === this.orderType ? "selected" : ""
                  }>${t}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="form-group">
          <label for="ticketQuantity">Quantity (Shares)</label>
          <input type="number" id="ticketQuantity" name="quantity" step="0.01" min="0.01" value="5" required />
        </div>
        ${
          showLimit
            ? `<div class="form-group">
                 <label for="ticketLimitPrice">Limit Price ($)</label>
                 <input type="number" id="ticketLimitPrice" name="limit_price" step="0.01" min="0.01" value="${
                   this.lastPrice ? this.lastPrice.toFixed(2) : "100.00"
                 }" required />
               </div>`
            : ""
        }
        ${
          showStop
            ? `<div class="form-group">
                 <label for="ticketStopPrice">Stop Price ($)</label>
                 <input type="number" id="ticketStopPrice" name="stop_price" step="0.01" min="0.01" value="${
                   this.lastPrice ? this.lastPrice.toFixed(2) : "100.00"
                 }" required />
               </div>`
            : ""
        }
        <div class="ticket-summary">
          <span>Est. Notional:</span>
          <strong id="ticketEstNotional">$0.00</strong>
        </div>
        <div class="ticket-summary">
          <span>Buying Power:</span>
          <strong id="ticketBuyingPower">$${this.availableCash.toFixed(2)}</strong>
        </div>
        <button type="submit" class="btn ${
          this.side === "BUY" ? "btn-buy" : "btn-sell"
        }">
          Place ${this.side} Order
        </button>
        <div id="ticketFeedback" class="feedback-msg" aria-live="polite"></div>
      </form>
    `;

    this.container.querySelectorAll(".side-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        this.side = tab.getAttribute("data-side");
        this.render();
      });
    });

    const typeSel = document.getElementById("ticketOrderType");
    if (typeSel) {
      typeSel.addEventListener("change", () => {
        this.orderType = typeSel.value;
        this.render();
      });
    }

    ["ticketQuantity", "ticketLimitPrice", "ticketStopPrice"].forEach((id) => {
      document.getElementById(id)?.addEventListener("input", () => {
        this.updateSummary();
      });
    });

    document
      .getElementById("orderTicketForm")
      ?.addEventListener("submit", async (e) => {
        e.preventDefault();
        await this.submit(e.target);
      });

    this.updateSummary();
  }

  updateSummary() {
    const qtyEl = document.getElementById("ticketQuantity");
    const limEl = document.getElementById("ticketLimitPrice");
    const estEl = document.getElementById("ticketEstNotional");
    const bpEl = document.getElementById("ticketBuyingPower");

    const qty = Number(qtyEl?.value || 0);
    const px = limEl ? Number(limEl.value || 0) : this.lastPrice;
    if (estEl) estEl.textContent = `$${(qty * px).toFixed(2)}`;
    if (bpEl) bpEl.textContent = `$${this.availableCash.toFixed(2)}`;
  }

  async submit(form) {
    const feedback = document.getElementById("ticketFeedback");
    const token = this.getToken();
    if (!token) {
      this.onRequireAuth();
      return;
    }

    const fd = new FormData(form);
    const payload = {
      symbol: this.symbol,
      side: this.side,
      order_type: this.orderType,
      quantity: Number(fd.get("quantity")),
    };
    if (fd.get("limit_price")) payload.limit_price = Number(fd.get("limit_price"));
    if (fd.get("stop_price")) payload.stop_price = Number(fd.get("stop_price"));

    if (feedback) {
      feedback.className = "feedback-msg";
      feedback.textContent = "Routing order...";
    }

    try {
      const res = await fetch("/api/orders", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok || data.status !== "success") {
        if (feedback) {
          feedback.classList.add("error");
          feedback.textContent = data.message || "Order rejected.";
        }
        return;
      }

      if (feedback) {
        feedback.classList.add("success");
        feedback.textContent = `Order #${data.data.order.id} ${data.data.order.status}.`;
      }
      this.onOrderSubmitted(data.data);
    } catch (err) {
      if (feedback) {
        feedback.classList.add("error");
        feedback.textContent = "Network error submitting order.";
      }
    }
  }
}
