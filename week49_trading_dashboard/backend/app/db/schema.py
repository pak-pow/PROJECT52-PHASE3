"""SQLite schema DDL and database initializer for PulseTrade."""

from contextlib import closing
from pathlib import Path
from typing import Union

from app.db.connection import get_db_connection

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'trader' CHECK (role IN ('trader', 'admin')),
    cash_balance REAL NOT NULL DEFAULT 100000.0 CHECK (cash_balance >= 0.0),
    reserved_cash REAL NOT NULL DEFAULT 0.0 CHECK (reserved_cash >= 0.0),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS assets (
    symbol TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sector TEXT NOT NULL,
    last_price REAL NOT NULL CHECK (last_price > 0.0),
    prev_close REAL NOT NULL CHECK (prev_close > 0.0),
    bid_price REAL NOT NULL CHECK (bid_price > 0.0),
    ask_price REAL NOT NULL CHECK (ask_price > 0.0),
    volume INTEGER NOT NULL DEFAULT 0 CHECK (volume >= 0),
    volatility REAL NOT NULL DEFAULT 0.02 CHECK (volatility > 0.0),
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('BUY', 'SELL')),
    order_type TEXT NOT NULL CHECK (
        order_type IN ('MARKET', 'LIMIT', 'STOP', 'STOP_LIMIT')
    ),
    quantity REAL NOT NULL CHECK (quantity > 0.0),
    filled_quantity REAL NOT NULL DEFAULT 0.0 CHECK (filled_quantity >= 0.0),
    limit_price REAL,
    stop_price REAL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (
        status IN ('open', 'partially_filled', 'filled', 'canceled', 'rejected')
    ),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (symbol) REFERENCES assets(symbol) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    buy_order_id INTEGER,
    sell_order_id INTEGER,
    buyer_id INTEGER,
    seller_id INTEGER,
    price REAL NOT NULL CHECK (price > 0.0),
    quantity REAL NOT NULL CHECK (quantity > 0.0),
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (symbol) REFERENCES assets(symbol) ON DELETE CASCADE,
    FOREIGN KEY (buy_order_id) REFERENCES orders(id) ON DELETE SET NULL,
    FOREIGN KEY (sell_order_id) REFERENCES orders(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    quantity REAL NOT NULL DEFAULT 0.0 CHECK (quantity >= 0.0),
    reserved_quantity REAL NOT NULL DEFAULT 0.0 CHECK (reserved_quantity >= 0.0),
    avg_cost REAL NOT NULL DEFAULT 0.0 CHECK (avg_cost >= 0.0),
    realized_pnl REAL NOT NULL DEFAULT 0.0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, symbol),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (symbol) REFERENCES assets(symbol) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS candles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL CHECK (timeframe IN ('1m', '5m', '15m', '1h', '1d')),
    bucket_ts INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume INTEGER NOT NULL DEFAULT 0,
    UNIQUE (symbol, timeframe, bucket_ts),
    FOREIGN KEY (symbol) REFERENCES assets(symbol) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS watchlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, symbol),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (symbol) REFERENCES assets(symbol) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_orders_symbol_status ON orders(symbol, status);
CREATE INDEX IF NOT EXISTS idx_orders_user_status ON orders(user_id, status);
CREATE INDEX IF NOT EXISTS idx_trades_symbol_time ON trades(symbol, executed_at DESC);
CREATE INDEX IF NOT EXISTS idx_candles_lookup
    ON candles(symbol, timeframe, bucket_ts DESC);
CREATE INDEX IF NOT EXISTS idx_positions_user ON positions(user_id);
"""


def init_db(
    db_path: Union[str, Path, None] = None,
    seed_defaults: bool = False,
) -> None:
    """Create schema tables/indexes and optionally populate seed data."""
    with closing(get_db_connection(db_path)) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.commit()

        if seed_defaults:
            from app.db.seed import seed_database

            seed_database(conn)
