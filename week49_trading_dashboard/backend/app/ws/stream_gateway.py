"""Socket.IO WebSocket streaming gateway for real-time market and portfolio feeds."""

from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from flask import Flask
from flask_socketio import SocketIO, emit, join_room, leave_room

from app.db.connection import get_db_connection
from app.services.market_simulator import MarketSimulator
from app.services.matching_engine import MatchingEngine
from app.services.portfolio_service import PortfolioService

socketio = SocketIO(cors_allowed_origins="*", async_mode="threading")


class StreamGateway:
    """Manages Socket.IO room subscriptions and real-time market broadcasts."""

    VALID_CHANNELS = {"ticker", "orderbook", "trades", "portfolio"}

    @staticmethod
    def build_room_name(channel: str, target: str) -> str:
        """Construct canonical Socket.IO room identifier."""
        norm_channel = channel.strip().lower()
        if norm_channel not in StreamGateway.VALID_CHANNELS:
            raise ValueError(f"Invalid stream channel: {channel}")
        norm_target = (
            str(target).strip().upper()
            if norm_channel != "portfolio"
            else str(target).strip()
        )
        if not norm_target:
            raise ValueError("Subscription target cannot be empty.")
        return f"{norm_channel}:{norm_target}"

    @staticmethod
    def register_handlers(sio: SocketIO = socketio) -> None:
        """Attach connect, disconnect, subscribe, and unsubscribe handlers."""

        @sio.on("connect")
        def handle_connect():
            emit("connected", {"status": "ok", "service": "PulseTrade Stream"})

        @sio.on("subscribe")
        def handle_subscribe(data: Optional[Dict[str, Any]]):
            payload = data or {}
            channel = str(payload.get("channel") or "")
            target = str(payload.get("symbol") or payload.get("user_id") or "")
            try:
                room = StreamGateway.build_room_name(channel, target)
            except ValueError as exc:
                emit("error", {"status": "error", "message": str(exc)})
                return

            join_room(room)
            emit("subscribed", {"status": "ok", "room": room})

        @sio.on("unsubscribe")
        def handle_unsubscribe(data: Optional[Dict[str, Any]]):
            payload = data or {}
            channel = str(payload.get("channel") or "")
            target = str(payload.get("symbol") or payload.get("user_id") or "")
            try:
                room = StreamGateway.build_room_name(channel, target)
            except ValueError as exc:
                emit("error", {"status": "error", "message": str(exc)})
                return

            leave_room(room)
            emit("unsubscribed", {"status": "ok", "room": room})

    @staticmethod
    def init_app(app: Flask, sio: SocketIO = socketio) -> SocketIO:
        """Initialize SocketIO with the Flask app and register event handlers."""
        sio.init_app(app, cors_allowed_origins="*", async_mode="threading")
        StreamGateway.register_handlers(sio)
        return sio

    @staticmethod
    def _json_safe(value: Any) -> Any:
        """Recursively convert datetime values to ISO strings for Socket.IO JSON."""
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, dict):
            return {k: StreamGateway._json_safe(v) for k, v in value.items()}
        if isinstance(value, list):
            return [StreamGateway._json_safe(v) for v in value]
        return value

    @staticmethod
    def emit_ticker(tick: Dict[str, Any], sio: SocketIO = socketio) -> None:
        """Broadcast a ticker update to subscribers of ticker:<symbol>."""
        room = f"ticker:{tick['symbol'].upper()}"
        sio.emit("ticker_update", StreamGateway._json_safe(tick), to=room)

    @staticmethod
    def emit_orderbook(
        symbol: str, snapshot: Dict[str, Any], sio: SocketIO = socketio
    ) -> None:
        """Broadcast an L2 orderbook snapshot to orderbook:<symbol>."""
        room = f"orderbook:{symbol.strip().upper()}"
        sio.emit("orderbook_update", StreamGateway._json_safe(snapshot), to=room)

    @staticmethod
    def emit_trade(trade: Dict[str, Any], sio: SocketIO = socketio) -> None:
        """Broadcast an executed trade print to trades:<symbol>."""
        room = f"trades:{trade['symbol'].upper()}"
        sio.emit("trade_executed", StreamGateway._json_safe(trade), to=room)

    @staticmethod
    def emit_portfolio_update(
        user_id: int, summary: Dict[str, Any], sio: SocketIO = socketio
    ) -> None:
        """Broadcast portfolio valuation update to portfolio:<user_id>."""
        room = f"portfolio:{user_id}"
        sio.emit("portfolio_update", StreamGateway._json_safe(summary), to=room)

    @staticmethod
    def broadcast_market_tick(
        db_path: Union[str, Path],
        simulator: Optional[MarketSimulator] = None,
        sio: SocketIO = socketio,
        timestamp: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Step market prices, evaluate stop orders, and emit Socket.IO updates."""
        sim = simulator or MarketSimulator()
        with closing(get_db_connection(db_path)) as conn:
            ticks = sim.step_market(conn, timestamp=timestamp)
            for tick in ticks:
                StreamGateway.emit_ticker(tick, sio=sio)
                triggered = MatchingEngine.evaluate_stop_orders(
                    conn, tick["symbol"], tick["last_price"]
                )
                for trade in triggered:
                    PortfolioService.settle_trade(conn, trade)
                    StreamGateway.emit_trade(trade, sio=sio)
        return ticks
