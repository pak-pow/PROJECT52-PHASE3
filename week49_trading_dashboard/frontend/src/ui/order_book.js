/**
 * PulseTrade Level-2 Order Book & Recent Prints Component
 * Renders bid/ask depth ladder with cumulative volume bars and spread readout.
 */

export class OrderBookPanel {
  /**
   * @param {Object} options
   * @param {HTMLElement} options.container
   * @param {Function} [options.onSelectPrice] - Callback(price) on row click
   */
  constructor(options = {}) {
    this.container = options.container;
    this.onSelectPrice = options.onSelectPrice || (() => {});
    this.symbol = "AAPL";
    this.snapshot = { bids: [], asks: [], spread: null, mid_price: null };
    this.trades = [];
  }

  async load(symbol) {
    this.symbol = symbol;
    try {
      const [obRes, trRes] = await Promise.all([
        fetch(
          `/api/market/assets/${encodeURIComponent(symbol)}/orderbook?levels=8`
        ),
        fetch(
          `/api/market/assets/${encodeURIComponent(symbol)}/trades?limit=8`
        ),
      ]);
      const obPayload = await obRes.json();
      const trPayload = await trRes.json();
      this.snapshot = obPayload?.data?.orderbook || {
        bids: [],
        asks: [],
        spread: null,
        mid_price: null,
      };
      this.trades = Array.isArray(trPayload?.data?.trades)
        ? trPayload.data.trades
        : [];
      this.render();
    } catch (err) {
      if (this.container) {
        this.container.innerHTML =
          '<p class="feedback-msg error">Order book unavailable.</p>';
      }
    }
  }

  updateSnapshot(snapshot) {
    if (!snapshot || snapshot.symbol !== this.symbol) return;
    this.snapshot = snapshot;
    this.render();
  }

  prependTrade(trade) {
    if (!trade || trade.symbol !== this.symbol) return;
    this.trades = [trade, ...this.trades].slice(0, 8);
    this.render();
  }

  render() {
    if (!this.container) return;
    const asks = [...(this.snapshot.asks || [])].reverse();
    const bids = this.snapshot.bids || [];
    const maxCum = Math.max(
      1,
      ...asks.map((a) => Number(a.cumulative || 0)),
      ...bids.map((b) => Number(b.cumulative || 0))
    );

    const renderRow = (lvl, side) => {
      const pct = Math.min(100, (Number(lvl.cumulative || 0) / maxCum) * 100);
      return `
        <div class="ob-row ${side}" data-price="${Number(lvl.price).toFixed(2)}">
          <div class="ob-depth-bar" style="width: ${pct.toFixed(1)}%"></div>
          <span class="ob-price">${Number(lvl.price).toFixed(2)}</span>
          <span>${Number(lvl.quantity).toFixed(2)}</span>
          <span>${Number(lvl.cumulative).toFixed(2)}</span>
        </div>`;
    };

    const spreadTxt =
      this.snapshot.spread !== null && this.snapshot.spread !== undefined
        ? `Spread: $${Number(this.snapshot.spread).toFixed(2)} | Mid: $${Number(
            this.snapshot.mid_price
          ).toFixed(2)}`
        : "No resting spread";

    const tradesHtml =
      this.trades.length > 0
        ? this.trades
            .map(
              (t) => `
            <div class="ob-row">
              <span>$${Number(t.price).toFixed(2)}</span>
              <span>${Number(t.quantity).toFixed(2)}</span>
              <span>${String(t.executed_at || "").slice(11, 19)}</span>
            </div>`
            )
            .join("")
        : '<div class="ob-row"><span>No prints yet</span></div>';

    this.container.innerHTML = `
      <div class="panel-header">
        <span class="panel-title">L2 Order Book (${this.symbol})</span>
      </div>
      <div class="ob-table">
        <div class="ob-row ob-head">
          <span>Price</span><span>Size</span><span>Total</span>
        </div>
        ${
          asks.length > 0
            ? asks.map((a) => renderRow(a, "ask")).join("")
            : '<div class="ob-row"><span>No resting asks</span></div>'
        }
        <div class="ob-spread-bar">${spreadTxt}</div>
        ${
          bids.length > 0
            ? bids.map((b) => renderRow(b, "bid")).join("")
            : '<div class="ob-row"><span>No resting bids</span></div>'
        }
      </div>
      <div class="panel-header">
        <span class="panel-title">Recent Tape</span>
      </div>
      <div class="ob-table">${tradesHtml}</div>
    `;

    this.container.querySelectorAll("[data-price]").forEach((row) => {
      row.addEventListener("click", () => {
        this.onSelectPrice(Number(row.getAttribute("data-price")));
      });
    });
  }
}
