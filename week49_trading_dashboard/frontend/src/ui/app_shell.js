/**
 * PulseTrade Terminal Application Shell
 * Coordinates WatchlistBar, ChartCanvas, OrderBookPanel, OrderTicket,
 * PortfolioBlotter, JWT Auth modal, and Socket.IO live streaming.
 */

import { ChartCanvas } from "/src/ui/chart_canvas.js";
import { OrderBookPanel } from "/src/ui/order_book.js";
import { OrderTicket } from "/src/ui/order_ticket.js";
import { PortfolioBlotter } from "/src/ui/portfolio_blotter.js";
import { WatchlistBar } from "/src/ui/watchlist_bar.js";

class TradingTerminalApp {
  constructor() {
    this.theme = localStorage.getItem("pulsetrade_theme") || "dark";
    this.token = localStorage.getItem("pulsetrade_token") || null;
    this.user = null;
    this.activeSymbol = "AAPL";
    this.authMode = "login";
    this.socket = null;

    this.applyTheme();

    this.watchlist = new WatchlistBar({
      container: document.getElementById("watchlistStrip"),
      onSelectSymbol: (symbol) => this.selectSymbol(symbol),
    });

    this.chart = new ChartCanvas({
      container: document.getElementById("chartPanel"),
    });

    this.orderBook = new OrderBookPanel({
      container: document.getElementById("orderBookPanel"),
      onSelectPrice: (price) => this.orderTicket.setLimitPrice(price),
    });

    this.orderTicket = new OrderTicket({
      container: document.getElementById("orderTicketPanel"),
      getToken: () => this.token,
      onRequireAuth: () => this.openAuthModal(),
      onOrderSubmitted: async () => {
        await Promise.all([
          this.orderBook.load(this.activeSymbol),
          this.blotter.refresh(),
        ]);
      },
    });

    this.blotter = new PortfolioBlotter({
      container: document.getElementById("blotterPanel"),
      getToken: () => this.token,
      onDataUpdated: (summary) => this.updateHeaderMetrics(summary),
    });

    this.bindEvents();
    this.bootstrap();
  }

  applyTheme() {
    document.body.className = `theme-${this.theme}`;
  }

  toggleTheme() {
    this.theme = this.theme === "dark" ? "light" : "dark";
    localStorage.setItem("pulsetrade_theme", this.theme);
    this.applyTheme();
  }

  bindEvents() {
    document
      .getElementById("themeToggleBtn")
      ?.addEventListener("click", () => this.toggleTheme());

    document
      .getElementById("stepTickBtn")
      ?.addEventListener("click", () => this.stepMarketTick());

    document
      .getElementById("authModalBtn")
      ?.addEventListener("click", () => {
        if (this.token) {
          this.signOut();
        } else {
          this.openAuthModal();
        }
      });

    document
      .getElementById("closeAuthModalBtn")
      ?.addEventListener("click", () => this.closeAuthModal());

    document
      .getElementById("toggleAuthModeBtn")
      ?.addEventListener("click", () => this.toggleAuthMode());

    document
      .getElementById("authForm")
      ?.addEventListener("submit", (e) => {
        e.preventDefault();
        this.handleAuthSubmit(e.target);
      });
  }

  async bootstrap() {
    await this.watchlist.load();
    await this.selectSymbol(this.activeSymbol);
    await this.verifySession();
    this.initSocket();
  }

  async selectSymbol(symbol) {
    const prev = this.activeSymbol;
    this.activeSymbol = symbol;
    this.watchlist.setActiveSymbol(symbol);
    await Promise.all([
      this.chart.load(symbol),
      this.orderBook.load(symbol),
    ]);
    const asset = this.watchlist.getAsset(symbol);
    this.orderTicket.setContext({
      symbol,
      lastPrice: asset ? asset.last_price : 0.0,
    });
    this.resubscribeSymbol(prev, symbol);
  }

  async stepMarketTick() {
    try {
      const res = await fetch("/api/market/tick", { method: "POST" });
      const payload = await res.json();
      if (payload.status === "success") {
        (payload.data?.ticks || []).forEach((tick) => {
          this.watchlist.applyTick(tick);
          this.chart.applyLiveTick(tick);
        });
        const asset = this.watchlist.getAsset(this.activeSymbol);
        if (asset) {
          this.orderTicket.setContext({ lastPrice: asset.last_price });
        }
        await this.blotter.refresh();
      }
    } catch (err) {
      // Ignore transient error
    }
  }

  async verifySession() {
    const authBtn = document.getElementById("authModalBtn");
    if (!this.token) {
      if (authBtn) authBtn.textContent = "Sign In";
      return;
    }

    try {
      const res = await fetch("/api/auth/me", {
        headers: { Authorization: `Bearer ${this.token}` },
      });
      const payload = await res.json();
      if (!res.ok || payload.status !== "success") {
        this.signOut();
        return;
      }
      this.user = payload.data.user;
      if (authBtn) authBtn.textContent = `Sign Out (${this.user.username})`;
      await this.blotter.refresh();
      if (this.socket && this.socket.connected) {
        this.socket.emit("subscribe", {
          channel: "portfolio",
          user_id: this.user.id,
        });
      }
    } catch (err) {
      // Keep token on transient network issue
    }
  }

  signOut() {
    this.token = null;
    this.user = null;
    localStorage.removeItem("pulsetrade_token");
    const authBtn = document.getElementById("authModalBtn");
    if (authBtn) authBtn.textContent = "Sign In";
    this.updateHeaderMetrics(null);
    this.blotter.refresh();
  }

  updateHeaderMetrics(summary) {
    const eqEl = document.getElementById("hdrTotalEquity");
    const cashEl = document.getElementById("hdrAvailCash");
    const pnlEl = document.getElementById("hdrUnrealizedPnl");
    if (!summary) {
      if (eqEl) eqEl.textContent = "$0.00";
      if (cashEl) cashEl.textContent = "$0.00";
      if (pnlEl) pnlEl.textContent = "$0.00";
      this.orderTicket.setContext({ availableCash: 0.0 });
      return;
    }
    if (eqEl) eqEl.textContent = `$${Number(summary.total_equity).toFixed(2)}`;
    if (cashEl)
      cashEl.textContent = `$${Number(summary.available_cash).toFixed(2)}`;
    if (pnlEl) {
      const pnl = Number(summary.unrealized_pnl || 0);
      pnlEl.textContent = `$${pnl.toFixed(2)}`;
      pnlEl.className = `metric-value ${
        pnl >= 0 ? "pos-change" : "neg-change"
      }`;
    }
    this.orderTicket.setContext({ availableCash: summary.available_cash });
  }

  openAuthModal() {
    document.getElementById("authModal")?.classList.remove("hidden");
  }

  closeAuthModal() {
    document.getElementById("authModal")?.classList.add("hidden");
  }

  toggleAuthMode() {
    this.authMode = this.authMode === "login" ? "register" : "login";
    const isReg = this.authMode === "register";
    document.getElementById("authModalTitle").textContent = isReg
      ? "Register Trader Account"
      : "Trader Sign In";
    document.getElementById("authSubmitBtn").textContent = isReg
      ? "Register"
      : "Sign In";
    document.getElementById("toggleAuthModeBtn").textContent = isReg
      ? "Switch to Sign In"
      : "Switch to Register";
    document.getElementById("authEmailGroup").style.display = isReg
      ? "flex"
      : "none";
  }

  async handleAuthSubmit(form) {
    const feedback = document.getElementById("authFeedback");
    const fd = new FormData(form);
    const isReg = this.authMode === "register";
    const endpoint = isReg ? "/api/auth/register" : "/api/auth/login";
    const body = isReg
      ? {
          username: String(fd.get("username") || "").trim(),
          email: String(fd.get("email") || "").trim(),
          password: String(fd.get("password") || ""),
        }
      : {
          username: String(fd.get("username") || "").trim(),
          password: String(fd.get("password") || ""),
        };

    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok || data.status !== "success") {
        if (feedback) {
          feedback.className = "feedback-msg error";
          feedback.textContent = data.message || "Authentication failed.";
        }
        return;
      }

      this.token = data.data.token;
      localStorage.setItem("pulsetrade_token", this.token);
      this.closeAuthModal();
      await this.verifySession();
    } catch (err) {
      if (feedback) {
        feedback.className = "feedback-msg error";
        feedback.textContent = "Network error.";
      }
    }
  }

  initSocket() {
    if (typeof window.io !== "function") return;
    this.socket = window.io();

    this.socket.on("connect", () => {
      this.resubscribeSymbol(null, this.activeSymbol);
      if (this.user) {
        this.socket.emit("subscribe", {
          channel: "portfolio",
          user_id: this.user.id,
        });
      }
    });

    this.socket.on("ticker_update", (tick) => {
      this.watchlist.applyTick(tick);
      this.chart.applyLiveTick(tick);
    });

    this.socket.on("orderbook_update", (snap) => {
      this.orderBook.updateSnapshot(snap);
    });

    this.socket.on("trade_executed", (trade) => {
      this.orderBook.prependTrade(trade);
    });

    this.socket.on("portfolio_update", (summary) => {
      this.updateHeaderMetrics(summary);
      this.blotter.refresh();
    });
  }

  resubscribeSymbol(oldSym, newSym) {
    if (!this.socket || !this.socket.connected) return;
    if (oldSym && oldSym !== newSym) {
      ["ticker", "orderbook", "trades"].forEach((ch) => {
        this.socket.emit("unsubscribe", { channel: ch, symbol: oldSym });
      });
    }
    ["ticker", "orderbook", "trades"].forEach((ch) => {
      this.socket.emit("subscribe", { channel: ch, symbol: newSym });
    });
  }
}

document.addEventListener("DOMContentLoaded", () => {
  window.pulseTradeApp = new TradingTerminalApp();
});
