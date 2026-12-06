"""Comprehensive end-to-end trading lifecycle, concurrency, and WS tests."""

from concurrent.futures import ThreadPoolExecutor

from app.ws.stream_gateway import socketio


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_full_trader_lifecycle_e2e(client) -> None:
    """Verify Register -> Watchlist -> Limit/Market -> Settle -> P&L -> Cancel."""
    # 1. Register two traders
    reg_a = client.post(
        "/api/auth/register",
        json={
            "username": "alice_quant",
            "email": "alice@pulsetrade.io",
            "password": "AlicePassword123!",
        },
    )
    assert reg_a.status_code == 201
    token_a = reg_a.get_json()["data"]["token"]
    assert reg_a.get_json()["data"]["user"]["cash_balance"] == 100000.0

    reg_b = client.post(
        "/api/auth/register",
        json={
            "username": "bob_maker",
            "email": "bob@pulsetrade.io",
            "password": "BobPassword123!",
        },
    )
    assert reg_b.status_code == 201
    token_b = reg_b.get_json()["data"]["token"]

    # 2. Watchlist management
    wl_res = client.post(
        "/api/watchlist",
        headers=_auth_header(token_a),
        json={"symbol": "NVDA"},
    )
    assert wl_res.status_code == 201
    assert any(
        item["symbol"] == "NVDA" for item in wl_res.get_json()["data"]["watchlist"]
    )

    # 3. Bob buys 10 NVDA via MARKET, then posts resting SELL LIMIT 5 NVDA @ 140
    bob_buy = client.post(
        "/api/orders",
        headers=_auth_header(token_b),
        json={
            "symbol": "NVDA",
            "side": "BUY",
            "order_type": "MARKET",
            "quantity": 10,
        },
    )
    assert bob_buy.status_code == 201
    assert bob_buy.get_json()["data"]["order"]["status"] == "filled"

    bob_ask = client.post(
        "/api/orders",
        headers=_auth_header(token_b),
        json={
            "symbol": "NVDA",
            "side": "SELL",
            "order_type": "LIMIT",
            "quantity": 5,
            "limit_price": 140.0,
        },
    )
    assert bob_ask.status_code == 201
    assert bob_ask.get_json()["data"]["order"]["status"] == "open"

    # 4. Alice places crossing BUY LIMIT 5 NVDA @ 142 -> fills at Bob's 140.0
    alice_buy = client.post(
        "/api/orders",
        headers=_auth_header(token_a),
        json={
            "symbol": "NVDA",
            "side": "BUY",
            "order_type": "LIMIT",
            "quantity": 5,
            "limit_price": 142.0,
        },
    )
    assert alice_buy.status_code == 201
    buy_data = alice_buy.get_json()["data"]
    assert buy_data["order"]["status"] == "filled"
    assert buy_data["trades"][0]["price"] == 140.0

    # 5. Alice places resting BUY LIMIT 2 AAPL @ 180, verifies reserved cash, cancels
    open_res = client.post(
        "/api/orders",
        headers=_auth_header(token_a),
        json={
            "symbol": "AAPL",
            "side": "BUY",
            "order_type": "LIMIT",
            "quantity": 2,
            "limit_price": 180.0,
        },
    )
    assert open_res.status_code == 201
    open_id = open_res.get_json()["data"]["order"]["id"]

    mid_summary = client.get(
        "/api/portfolio/summary", headers=_auth_header(token_a)
    ).get_json()["data"]["portfolio"]
    assert mid_summary["reserved_cash"] == 360.0

    cancel_res = client.delete(f"/api/orders/{open_id}", headers=_auth_header(token_a))
    assert cancel_res.status_code == 200

    final_summary = client.get(
        "/api/portfolio/summary", headers=_auth_header(token_a)
    ).get_json()["data"]["portfolio"]
    assert final_summary["reserved_cash"] == 0.0
    assert final_summary["cash_balance"] == 100000.0 - 700.0
    assert len(final_summary["positions"]) == 1
    assert final_summary["positions"][0]["symbol"] == "NVDA"


def test_concurrent_market_and_orderbook_queries_stress(app) -> None:
    """Execute 30 parallel market, candle, indicator, and orderbook queries."""
    endpoints = [
        "/api/market/assets",
        "/api/market/assets/AAPL/candles?timeframe=1m&limit=60",
        "/api/market/assets/NVDA/indicators?timeframe=1m&limit=100",
        "/api/market/assets/MSFT/orderbook?levels=10",
        "/api/market/assets/TSLA/trades?limit=20",
    ]

    def _hit(idx: int) -> tuple[int, str]:
        local_client = app.test_client()
        url = endpoints[idx % len(endpoints)]
        resp = local_client.get(url)
        return resp.status_code, resp.get_json()["status"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_hit, range(30)))

    assert len(results) == 30
    for code, status in results:
        assert code == 200
        assert status == "success"


def test_websocket_live_order_and_tick_broadcasts(app, client) -> None:
    """Verify Socket.IO subscribers receive orderbook, trade, and tick events."""
    ws_client = socketio.test_client(app)
    assert ws_client.is_connected()

    ws_client.emit("subscribe", {"channel": "orderbook", "symbol": "AAPL"})
    ws_client.emit("subscribe", {"channel": "trades", "symbol": "AAPL"})
    ws_client.emit("subscribe", {"channel": "ticker", "symbol": "AAPL"})
    ws_client.get_received()

    login_res = client.post(
        "/api/auth/login",
        json={"username": "trader", "password": "TraderPassword123!"},
    )
    token = login_res.get_json()["data"]["token"]

    ord_res = client.post(
        "/api/orders",
        headers=_auth_header(token),
        json={
            "symbol": "AAPL",
            "side": "BUY",
            "order_type": "MARKET",
            "quantity": 2,
        },
    )
    assert ord_res.status_code == 201

    events = ws_client.get_received()
    event_names = {pkt["name"] for pkt in events}
    assert "orderbook_update" in event_names
    assert "trade_executed" in event_names

    tick_res = client.post("/api/market/tick")
    assert tick_res.status_code == 200
    tick_events = ws_client.get_received()
    assert any(pkt["name"] == "ticker_update" for pkt in tick_events)
    ws_client.disconnect()
