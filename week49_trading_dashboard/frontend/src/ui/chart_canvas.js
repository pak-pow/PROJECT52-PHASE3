/**
 * PulseTrade HTML5 Canvas Candlestick & Indicator Chart
 * Renders OHLCV candlesticks, volume histogram, SMA/EMA/Bollinger/VWAP overlays,
 * and interactive crosshair inspection.
 */

export class ChartCanvas {
  /**
   * @param {Object} options
   * @param {HTMLElement} options.container
   */
  constructor(options = {}) {
    this.container = options.container;
    this.symbol = "AAPL";
    this.timeframe = "1m";
    this.candles = [];
    this.indicators = null;
    this.overlays = {
      sma_20: true,
      ema_12: false,
      bollinger: false,
      vwap: true,
    };
    this.hoverIndex = null;
    this.renderShell();
  }

  renderShell() {
    if (!this.container) return;
    this.container.innerHTML = `
      <div class="panel-header">
        <div>
          <span class="panel-title" id="chartSymbolTitle">AAPL</span>
          <span class="chart-ohlc-readout" id="chartOhlcReadout">Loading candles...</span>
        </div>
        <div class="chart-toolbar">
          <div class="tf-group" id="chartTfGroup">
            ${["1m", "5m", "15m", "1h", "1d"]
              .map(
                (tf) =>
                  `<button type="button" class="btn btn-xs tf-btn ${
                    tf === this.timeframe ? "active" : ""
                  }" data-tf="${tf}">${tf}</button>`
              )
              .join("")}
          </div>
          <div class="indicator-group">
            <label><input type="checkbox" data-ind="sma_20" checked /> SMA20</label>
            <label><input type="checkbox" data-ind="ema_12" /> EMA12</label>
            <label><input type="checkbox" data-ind="bollinger" /> BB</label>
            <label><input type="checkbox" data-ind="vwap" checked /> VWAP</label>
          </div>
        </div>
      </div>
      <div class="chart-canvas-wrap">
        <canvas id="candleChartCanvas"></canvas>
      </div>
    `;

    this.canvas = document.getElementById("candleChartCanvas");
    this.readout = document.getElementById("chartOhlcReadout");
    this.titleEl = document.getElementById("chartSymbolTitle");

    this.container.querySelectorAll(".tf-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.timeframe = btn.getAttribute("data-tf");
        this.container.querySelectorAll(".tf-btn").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
        this.load(this.symbol, this.timeframe);
      });
    });

    this.container.querySelectorAll("[data-ind]").forEach((cb) => {
      cb.addEventListener("change", () => {
        this.overlays[cb.getAttribute("data-ind")] = cb.checked;
        this.draw();
      });
    });

    if (this.canvas) {
      this.canvas.addEventListener("mousemove", (e) => this.handleMouseMove(e));
      this.canvas.addEventListener("mouseleave", () => {
        this.hoverIndex = null;
        this.updateReadout(this.candles[this.candles.length - 1]);
        this.draw();
      });
      window.addEventListener("resize", () => this.draw());
    }
  }

  /**
   * Fetch OHLCV candles and indicators for symbol/timeframe.
   * @param {string} symbol
   * @param {string} [timeframe]
   */
  async load(symbol, timeframe = this.timeframe) {
    this.symbol = symbol;
    this.timeframe = timeframe;
    if (this.titleEl) this.titleEl.textContent = `${symbol} (${timeframe})`;

    try {
      const [cRes, iRes] = await Promise.all([
        fetch(
          `/api/market/assets/${encodeURIComponent(
            symbol
          )}/candles?timeframe=${encodeURIComponent(timeframe)}&limit=100`
        ),
        fetch(
          `/api/market/assets/${encodeURIComponent(
            symbol
          )}/indicators?timeframe=${encodeURIComponent(timeframe)}&limit=100`
        ),
      ]);
      const cPayload = await cRes.json();
      const iPayload = await iRes.json();
      this.candles = Array.isArray(cPayload?.data?.candles)
        ? cPayload.data.candles
        : [];
      this.indicators = iPayload?.data?.indicators || null;
      this.updateReadout(this.candles[this.candles.length - 1]);
      this.draw();
    } catch (err) {
      if (this.readout) this.readout.textContent = "Failed to load chart data.";
    }
  }

  /**
   * Append or update latest candle bar on live tick.
   * @param {Object} tick
   */
  applyLiveTick(tick) {
    if (!tick || tick.symbol !== this.symbol || this.candles.length === 0) {
      return;
    }
    const last = this.candles[this.candles.length - 1];
    const px = Number(tick.last_price);
    last.close = px;
    last.high = Math.max(Number(last.high), px);
    last.low = Math.min(Number(last.low), px);
    last.volume = Number(last.volume) + Number(tick.volume_delta || 0);
    if (this.hoverIndex === null) this.updateReadout(last);
    this.draw();
  }

  updateReadout(bar) {
    if (!this.readout) return;
    if (!bar) {
      this.readout.textContent = "No candle data";
      return;
    }
    this.readout.textContent = `O: ${Number(bar.open).toFixed(2)}  H: ${Number(
      bar.high
    ).toFixed(2)}  L: ${Number(bar.low).toFixed(2)}  C: ${Number(
      bar.close
    ).toFixed(2)}  V: ${Number(bar.volume)}`;
  }

  handleMouseMove(event) {
    if (!this.canvas || this.candles.length === 0) return;
    const rect = this.canvas.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const padLeft = 10;
    const plotW = Math.max(1, rect.width - 70);
    const ratio = (x - padLeft) / plotW;
    const idx = Math.max(
      0,
      Math.min(this.candles.length - 1, Math.floor(ratio * this.candles.length))
    );
    this.hoverIndex = idx;
    this.updateReadout(this.candles[idx]);
    this.draw();
  }

  draw() {
    if (!this.canvas) return;
    const rect = this.canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const width = Math.max(300, Math.floor(rect.width));
    const height = Math.max(200, Math.floor(rect.height));

    if (
      this.canvas.width !== Math.floor(width * dpr) ||
      this.canvas.height !== Math.floor(height * dpr)
    ) {
      this.canvas.width = Math.floor(width * dpr);
      this.canvas.height = Math.floor(height * dpr);
    }

    const ctx = this.canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    if (this.candles.length === 0) return;

    const padLeft = 10;
    const padRight = 60;
    const padTop = 16;
    const padBottom = 24;
    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;
    const priceH = plotH * 0.78;
    const volTop = padTop + priceH + 8;
    const volH = plotH * 0.2;

    let minP = Infinity;
    let maxP = -Infinity;
    let maxVol = 1;
    for (const c of this.candles) {
      minP = Math.min(minP, Number(c.low));
      maxP = Math.max(maxP, Number(c.high));
      maxVol = Math.max(maxVol, Number(c.volume));
    }
    const rangeP = Math.max(0.01, maxP - minP);
    minP -= rangeP * 0.05;
    maxP += rangeP * 0.05;

    const yForPrice = (p) =>
      padTop + ((maxP - p) / (maxP - minP)) * priceH;
    const stepX = plotW / this.candles.length;
    const bodyW = Math.max(2, stepX * 0.62);

    // Price grid lines
    ctx.strokeStyle = "rgba(139, 148, 158, 0.16)";
    ctx.fillStyle = "#8b949e";
    ctx.font = "11px monospace";
    for (let i = 0; i <= 4; i++) {
      const p = minP + ((maxP - minP) * i) / 4;
      const y = yForPrice(p);
      ctx.beginPath();
      ctx.moveTo(padLeft, y);
      ctx.lineTo(width - padRight, y);
      ctx.stroke();
      ctx.fillText(p.toFixed(2), width - padRight + 6, y + 4);
    }

    // Candlesticks + volume bars
    this.candles.forEach((bar, idx) => {
      const cx = padLeft + idx * stepX + stepX / 2;
      const open = Number(bar.open);
      const close = Number(bar.close);
      const high = Number(bar.high);
      const low = Number(bar.low);
      const up = close >= open;
      const color = up ? "#22c55e" : "#ef4444";

      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(cx, yForPrice(high));
      ctx.lineTo(cx, yForPrice(low));
      ctx.stroke();

      const yOpen = yForPrice(open);
      const yClose = yForPrice(close);
      const top = Math.min(yOpen, yClose);
      const barH = Math.max(1.5, Math.abs(yClose - yOpen));
      ctx.fillRect(cx - bodyW / 2, top, bodyW, barH);

      // Volume
      const vh = (Number(bar.volume) / maxVol) * volH;
      ctx.globalAlpha = 0.35;
      ctx.fillRect(cx - bodyW / 2, volTop + (volH - vh), bodyW, vh);
      ctx.globalAlpha = 1.0;
    });

    // Indicator lines
    const drawLine = (series, color) => {
      if (!Array.isArray(series)) return;
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      let started = false;
      series.forEach((val, idx) => {
        if (val === null || val === undefined) return;
        const x = padLeft + idx * stepX + stepX / 2;
        const y = yForPrice(Number(val));
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else {
          ctx.lineTo(x, y);
        }
      });
      ctx.stroke();
      ctx.lineWidth = 1;
    };

    if (this.indicators) {
      if (this.overlays.sma_20) drawLine(this.indicators.sma_20, "#3b82f6");
      if (this.overlays.ema_12) drawLine(this.indicators.ema_12, "#eab308");
      if (this.overlays.vwap) drawLine(this.indicators.vwap, "#a855f7");
      if (this.overlays.bollinger && this.indicators.bollinger) {
        drawLine(this.indicators.bollinger.upper, "rgba(56, 189, 248, 0.7)");
        drawLine(this.indicators.bollinger.lower, "rgba(56, 189, 248, 0.7)");
      }
    }

    // Hover crosshair
    if (this.hoverIndex !== null) {
      const hx = padLeft + this.hoverIndex * stepX + stepX / 2;
      ctx.strokeStyle = "rgba(255, 255, 255, 0.35)";
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(hx, padTop);
      ctx.lineTo(hx, padTop + plotH);
      ctx.stroke();
      ctx.setLineDash([]);
    }
  }
}
