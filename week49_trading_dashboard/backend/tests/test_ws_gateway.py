"""Unit tests for Socket.IO StreamGateway subscriptions and broadcasts."""

from pathlib import Path

import pytest

from app.services.market_simulator import MarketSimulator
from app.ws.stream_gateway import StreamGateway, socketio


def test_build_room_name_validation() -> None:
    """Verify canonical room naming and invalid channel rejection."""
    assert StreamGateway.build_room_name("ticker", "aapl") == "ticker:AAPL"
    assert StreamGateway.build_room_name("orderbook", "nvda") == "orderbook:NVDA"
    assert StreamGateway.build_room_name("portfolio", "42") == "portfolio:42"

    with pytest.raises(ValueError):
        StreamGateway.build_room_name("unknown", "AAPL")
    with pytest.raises(ValueError):
        StreamGateway.build_room_name("ticker", "")


def test_socketio_subscribe_unsubscribe_and_broadcast(app, db_path: Path) -> None:
    """Verify Socket.IO client subscription, error handling, and ticker emits."""
    ws_client = socketio.test_client(app)
    assert ws_client.is_connected()

    received = ws_client.get_received()
    assert any(pkt["name"] == "connected" for pkt in received)

    # Subscribe to AAPL ticker
    ws_client.emit("subscribe", {"channel": "ticker", "symbol": "AAPL"})
    sub_pkts = ws_client.get_received()
    assert any(
        pkt["name"] == "subscribed" and pkt["args"][0]["room"] == "ticker:AAPL"
        for pkt in sub_pkts
    )

    # Invalid subscribe emits error
    ws_client.emit("subscribe", {"channel": "invalid", "symbol": "AAPL"})
    err_pkts = ws_client.get_received()
    assert any(pkt["name"] == "error" for pkt in err_pkts)

    # Broadcast market tick and verify AAPL subscriber receives ticker_update
    ticks = StreamGateway.broadcast_market_tick(
        db_path=db_path,
        simulator=MarketSimulator(seed=10),
        timestamp=1700000500,
    )
    assert len(ticks) == 8
    tick_pkts = ws_client.get_received()
    assert any(
        pkt["name"] == "ticker_update" and pkt["args"][0]["symbol"] == "AAPL"
        for pkt in tick_pkts
    )

    # Unsubscribe
    ws_client.emit("unsubscribe", {"channel": "ticker", "symbol": "AAPL"})
    unsub_pkts = ws_client.get_received()
    assert any(
        pkt["name"] == "unsubscribed" and pkt["args"][0]["room"] == "ticker:AAPL"
        for pkt in unsub_pkts
    )
    ws_client.disconnect()
