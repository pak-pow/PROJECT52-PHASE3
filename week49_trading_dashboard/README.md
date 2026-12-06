# PulseTrade - Real-Time Stock Trading Dashboard (Week 49)

PulseTrade is a full-stack real-time stock trading terminal built with Flask, Flask-SocketIO, SQLite (WAL mode), a price-time priority limit order matching engine, pure-Python technical indicators, and a modular zero-build ES6 + HTML5 Canvas frontend.

---

## 1. Architectural Overview

```
+-------------------------------------------------------------------+
|                   PulseTrade System Architecture                  |
|                                                                   |
|  Terminal Frontend (ES6 Modules + HTML5 Canvas)                   |
|  - WatchlistBar, ChartCanvas (Candles + Indicators),              |
|    OrderBookPanel (L2 Depth), OrderTicket, PortfolioBlotter       |
|                                |                                  |
|                                v                                  |
|  REST & Socket.IO Gateway (Flask + JWT Bearer + Rooms)            |
|  - /api/auth/*     /api/market/*     /api/orders/*                |
|  - /api/portfolio/*  /api/watchlist/*  /api/health                |
|  - Socket.IO: ticker:<sym>, orderbook:<sym>, trades:<sym>,        |
|               portfolio:<user_id>                                 |
|                                |                                  |
|                                v                                  |
|  Trading & Market Engines (SQLite WAL)                            |
|  - MarketSimulator (GBM Ticks + 1m/5m/15m/1h/1d Candle Aggregator)|
|  - IndicatorEngine (SMA, EMA, RSI, MACD, Bollinger Bands, VWAP)   |
|  - OrderBook & MatchingEngine (Price-Time Priority, Stop Triggers)|
|  - PortfolioService (Reservations, Settlement, Cost Basis, P&L)   |
+-------------------------------------------------------------------+
```

---

## 2. Database Schema (SQLite WAL)

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `users` | Trader accounts and cash balances | `id`, `username`, `email`, `password_hash`, `role`, `cash_balance`, `reserved_cash` |
| `assets` | Tradable equities and live quotes | `symbol`, `name`, `sector`, `last_price`, `prev_close`, `bid_price`, `ask_price`, `volume` |
| `orders` | Order lifecycle & fill tracking | `id`, `user_id`, `symbol`, `side`, `order_type`, `quantity`, `filled_quantity`, `limit_price`, `stop_price`, `status` |
| `trades` | Executed trade tape prints | `id`, `symbol`, `buy_order_id`, `sell_order_id`, `buyer_id`, `seller_id`, `price`, `quantity` |
| `positions` | Equity holdings & realized P&L | `id`, `user_id`, `symbol`, `quantity`, `reserved_quantity`, `avg_cost`, `realized_pnl` |
| `candles` | Multi-timeframe OHLCV bars | `id`, `symbol`, `timeframe`, `bucket_ts`, `open`, `high`, `low`, `close`, `volume` |
| `watchlists` | User-tracked ticker symbols | `id`, `user_id`, `symbol` |

---

## 3. REST API & Socket.IO Reference

### Authentication
- `POST /api/auth/register` — Register a trader account (`$100,000.00` initial paper cash) and return JWT.
- `POST /api/auth/login` — Authenticate by username or email and return JWT.
- `GET /api/auth/me` — Retrieve authenticated trader profile.

### Market Data & Indicators
- `GET /api/market/assets` — List all 8 seeded equities with live quotes.
- `GET /api/market/assets/<symbol>/candles?timeframe=1m&limit=120` — Chronological OHLCV bars (`1m`, `5m`, `15m`, `1h`, `1d`).
- `GET /api/market/assets/<symbol>/indicators?timeframe=1m&limit=120` — `SMA 20`, `EMA 12/26`, `RSI 14`, `MACD (12,26,9)`, `Bollinger (20,2)`, and `VWAP`.
- `GET /api/market/assets/<symbol>/orderbook?levels=10` — Aggregated L2 bid/ask depth ladder with spread and mid-price.
- `GET /api/market/assets/<symbol>/trades?limit=50` — Recent executed trade prints.
- `POST /api/market/tick` — Step all assets by one simulated GBM tick and broadcast updates.

### Orders, Portfolio & Watchlist (JWT Required)
- `GET /api/orders` — List trader orders (`?status=open` optional).
- `POST /api/orders` — Submit `MARKET`, `LIMIT`, `STOP`, or `STOP_LIMIT` order with atomic reservation and settlement.
- `DELETE /api/orders/<id>` — Cancel open order and release reserved cash/shares.
- `GET /api/portfolio/summary` — Mark-to-market total equity, available cash, unrealized/realized P&L, and positions.
- `GET /api/portfolio/positions` — Open equity holdings.
- `GET /api/portfolio/trades` — Trader's executed fill history.
- `GET / POST / DELETE /api/watchlist` — Manage tracked symbols.

### Socket.IO Events
- Client emit: `subscribe` / `unsubscribe` with `{"channel": "ticker|orderbook|trades|portfolio", "symbol": "AAPL" | "user_id": 1}`.
- Server emit: `ticker_update`, `orderbook_update`, `trade_executed`, `portfolio_update`.

---

## 4. Running & Quality Gates

```bash
cd week49_trading_dashboard/backend
python -m pytest -v --cov=app --cov-report=term-missing
python -m flake8 --config=.flake8 app tests
python -m black --check app tests
python -m isort --check --profile black app tests
python -m bandit -r app
```
