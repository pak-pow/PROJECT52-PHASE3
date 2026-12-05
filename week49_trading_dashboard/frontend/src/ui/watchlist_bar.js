/**
 * PulseTrade Watchlist & Live Ticker Strip Component
 * Displays live equity prices, % change, and symbol selection.
 */

export class WatchlistBar {
  /**
   * @param {Object} options
   * @param {HTMLElement} options.container
   * @param {Function} [options.onSelectSymbol]
   */
  constructor(options = {}) {
    this.container = options.container;
    this.onSelectSymbol = options.onSelectSymbol || (() => {});
    this.assets = [];
    this.activeSymbol = "AAPL";
  }

  async load() {
    try {
      const res = await fetch("/api/market/assets");
      const payload = await res.json();
      if (payload.status === "success") {
        this.assets = payload.data.assets || [];
        this.render();
      }
    } catch (err) {
      // Ignore transient fetch failure
    }
  }

  setActiveSymbol(symbol) {
    this.activeSymbol = symbol;
    this.render();
  }

  applyTick(tick) {
    if (!tick) return;
    const item = this.assets.find((a) => a.symbol === tick.symbol);
    if (item) {
      item.last_price = tick.last_price;
      item.bid_price = tick.bid_price;
      item.ask_price = tick.ask_price;
      this.render();
    }
  }

  getAsset(symbol) {
    return this.assets.find((a) => a.symbol === symbol) || null;
  }

  render() {
    if (!this.container) return;
    this.container.innerHTML = this.assets
      .map((a) => {
        const last = Number(a.last_price);
        const prev = Number(a.prev_close || last);
        const pct = prev > 0 ? ((last - prev) / prev) * 100 : 0;
        const cls = pct >= 0 ? "pos-change" : "neg-change";
        const sign = pct >= 0 ? "+" : "";
        return `
          <div class="ticker-chip ${
            a.symbol === this.activeSymbol ? "active" : ""
          }" data-symbol="${a.symbol}">
            <strong>${a.symbol}</strong>
            <span>$${last.toFixed(2)}</span>
            <span class="${cls}">${sign}${pct.toFixed(2)}%</span>
          </div>`;
      })
      .join("");

    this.container.querySelectorAll("[data-symbol]").forEach((chip) => {
      chip.addEventListener("click", () => {
        const sym = chip.getAttribute("data-symbol");
        this.activeSymbol = sym;
        this.render();
        this.onSelectSymbol(sym);
      });
    });
  }
}
