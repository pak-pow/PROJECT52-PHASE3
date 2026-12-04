"""Integration tests for PulseTrade REST API Gateway routes."""

from typing import Dict


def _auth_header(token: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client, identifier: str, password: str) -> str:
    res = client.post(
        "/api/auth/login",
        json={"username": identifier, "password": password},
    )
    assert res.status_code == 200
    return res.get_json()["data"]["token"]


def test_auth_register_login_and_me(client) -> None:
    """Verify registration, duplicate rejection, login, and JWT /me guard."""
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "quant_trader",
            "email": "quant@pulsetrade.io",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    token = reg.get_json()["data"]["token"]
    assert reg.get_json()["data"]["user"]["cash_balance"] == 100000.0

    # Duplicate username -> 409
    dup = client.post(
        "/api/auth/register",
        json={
            "username": "quant_trader",
            "email": "other@pulsetrade.io",
            "password": "StrongPassword123!",
        },
    )
    assert dup.status_code == 409

    # /me with valid token -> 200
    me = client.get("/api/auth/me", headers=_auth_header(token))
    assert me.status_code == 200
    assert me.get_json()["data"]["user"]["username"] == "quant_trader"

    # /me without token or tampered token -> 401
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.get("/api/auth/me", headers=_auth_header(token + "x")).status_code == 401
    )

    # Bad login -> 401
    bad = client.post(
        "/api/auth/login",
        json={"username": "quant_trader", "password": "WrongPassword"},
    )
    assert bad.status_code == 401


def test_market_endpoints_candles_indicators_and_tick(client) -> None:
    """Verify market assets, candles, indicators, orderbook, trades, and tick."""
    assets_res = client.get("/api/market/assets")
    assert assets_res.status_code == 200
    assert len(assets_res.get_json()["data"]["assets"]) == 8

    candles_res = client.get("/api/market/assets/AAPL/candles?timeframe=1m&limit=60")
    assert candles_res.status_code == 200
    assert len(candles_res.get_json()["data"]["candles"]) == 60

    ind_res = client.get("/api/market/assets/AAPL/indicators?timeframe=1m&limit=120")
    assert ind_res.status_code == 200
    indicators = ind_res.get_json()["data"]["indicators"]
    assert indicators["sma_20"][-1] is not None
    assert indicators["rsi_14"][-1] is not None

    ob_res = client.get("/api/market/assets/AAPL/orderbook?levels=5")
    assert ob_res.status_code == 200
    assert ob_res.get_json()["data"]["orderbook"]["symbol"] == "AAPL"

    trades_res = client.get("/api/market/assets/AAPL/trades?limit=20")
    assert trades_res.status_code == 200

    tick_res = client.post("/api/market/tick")
    assert tick_res.status_code == 200
    assert len(tick_res.get_json()["data"]["ticks"]) == 8

    # Invalid symbol / timeframe -> 404 / 400
    assert client.get("/api/market/assets/NOPE/candles").status_code == 404
    assert (
        client.get("/api/market/assets/AAPL/candles?timeframe=99m").status_code == 400
    )


def test_order_execution_cancellation_and_portfolio(client) -> None:
    """Verify authenticated order placement, cancellation, and portfolio API."""
    assert client.post("/api/orders", json={}).status_code == 401

    trader_token = _login(client, "trader", "TraderPassword123!")
    admin_token = _login(client, "admin", "AdminPassword123!")

    # Place MARKET BUY 5 NVDA
    buy_res = client.post(
        "/api/orders",
        headers=_auth_header(trader_token),
        json={"symbol": "NVDA", "side": "BUY", "order_type": "MARKET", "quantity": 5},
    )
    assert buy_res.status_code == 201
    assert buy_res.get_json()["data"]["order"]["status"] == "filled"

    # Place open LIMIT BUY MSFT
    lim_res = client.post(
        "/api/orders",
        headers=_auth_header(trader_token),
        json={
            "symbol": "MSFT",
            "side": "BUY",
            "order_type": "LIMIT",
            "quantity": 2,
            "limit_price": 350.0,
        },
    )
    assert lim_res.status_code == 201
    lim_id = lim_res.get_json()["data"]["order"]["id"]

    # Another user cannot cancel trader's order -> 403
    assert (
        client.delete(
            f"/api/orders/{lim_id}", headers=_auth_header(admin_token)
        ).status_code
        == 403
    )

    # Owner cancels -> 200
    cancel_res = client.delete(
        f"/api/orders/{lim_id}", headers=_auth_header(trader_token)
    )
    assert cancel_res.status_code == 200
    assert cancel_res.get_json()["data"]["order"]["status"] == "canceled"

    # List orders & portfolio endpoints
    orders_res = client.get("/api/orders", headers=_auth_header(trader_token))
    assert orders_res.status_code == 200
    assert len(orders_res.get_json()["data"]["orders"]) >= 2

    summary_res = client.get(
        "/api/portfolio/summary", headers=_auth_header(trader_token)
    )
    assert summary_res.status_code == 200
    portfolio = summary_res.get_json()["data"]["portfolio"]
    assert portfolio["reserved_cash"] == 0.0
    assert len(portfolio["positions"]) == 1

    pos_res = client.get("/api/portfolio/positions", headers=_auth_header(trader_token))
    assert pos_res.status_code == 200
    assert len(pos_res.get_json()["data"]["positions"]) == 1

    tr_res = client.get("/api/portfolio/trades", headers=_auth_header(trader_token))
    assert tr_res.status_code == 200
    assert len(tr_res.get_json()["data"]["trades"]) >= 1


def test_watchlist_crud_endpoints(client) -> None:
    """Verify GET, POST, and DELETE /api/watchlist endpoints."""
    token = _login(client, "trader", "TraderPassword123!")

    wl_get = client.get("/api/watchlist", headers=_auth_header(token))
    assert wl_get.status_code == 200
    assert len(wl_get.get_json()["data"]["watchlist"]) == 4

    wl_add = client.post(
        "/api/watchlist",
        headers=_auth_header(token),
        json={"symbol": "AMD"},
    )
    assert wl_add.status_code == 201
    assert any(
        item["symbol"] == "AMD" for item in wl_add.get_json()["data"]["watchlist"]
    )

    wl_del = client.delete("/api/watchlist/AMD", headers=_auth_header(token))
    assert wl_del.status_code == 200
    assert not any(
        item["symbol"] == "AMD" for item in wl_del.get_json()["data"]["watchlist"]
    )

    assert (
        client.delete("/api/watchlist/AMD", headers=_auth_header(token)).status_code
        == 404
    )
