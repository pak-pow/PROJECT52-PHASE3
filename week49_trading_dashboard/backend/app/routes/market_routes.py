"""Market data, OHLCV candles, indicators, and L2 orderbook REST endpoints."""

from contextlib import closing

from flask import Blueprint, Response, current_app, jsonify, request

from app.db.connection import get_db_connection
from app.models import AssetDAO, CandleDAO, TradeDAO
from app.services.indicator_engine import IndicatorEngine
from app.services.market_simulator import TIMEFRAME_SECONDS
from app.services.order_book import OrderBook
from app.ws.stream_gateway import StreamGateway

market_bp = Blueprint("market", __name__, url_prefix="/api/market")


@market_bp.route("/assets", methods=["GET"])
def list_assets() -> tuple[Response, int]:
    """List all tradable equities with current quotes."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        assets = AssetDAO.list_all(conn)
    return jsonify({"status": "success", "data": {"assets": assets}}), 200


@market_bp.route("/assets/<symbol>/candles", methods=["GET"])
def get_candles(symbol: str) -> tuple[Response, int]:
    """Return OHLCV candles for a symbol and timeframe."""
    timeframe = request.args.get("timeframe", "1m")
    if timeframe not in TIMEFRAME_SECONDS:
        return (
            jsonify({"status": "error", "message": "Invalid timeframe."}),
            400,
        )
    try:
        limit = min(500, max(1, int(request.args.get("limit", 120))))
    except ValueError:
        limit = 120

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        asset = AssetDAO.get_by_symbol(conn, symbol)
        if not asset:
            return jsonify({"status": "error", "message": "Asset not found."}), 404
        candles = CandleDAO.list_candles(
            conn, asset["symbol"], timeframe=timeframe, limit=limit
        )

    return (
        jsonify(
            {
                "status": "success",
                "data": {
                    "symbol": asset["symbol"],
                    "timeframe": timeframe,
                    "candles": candles,
                },
            }
        ),
        200,
    )


@market_bp.route("/assets/<symbol>/indicators", methods=["GET"])
def get_indicators(symbol: str) -> tuple[Response, int]:
    """Compute technical indicators over a symbol's OHLCV candles."""
    timeframe = request.args.get("timeframe", "1m")
    if timeframe not in TIMEFRAME_SECONDS:
        return (
            jsonify({"status": "error", "message": "Invalid timeframe."}),
            400,
        )
    try:
        limit = min(500, max(1, int(request.args.get("limit", 120))))
    except ValueError:
        limit = 120

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        asset = AssetDAO.get_by_symbol(conn, symbol)
        if not asset:
            return jsonify({"status": "error", "message": "Asset not found."}), 404
        candles = CandleDAO.list_candles(
            conn, asset["symbol"], timeframe=timeframe, limit=limit
        )

    indicators = IndicatorEngine.compute_all(candles)
    return (
        jsonify(
            {
                "status": "success",
                "data": {
                    "symbol": asset["symbol"],
                    "timeframe": timeframe,
                    "indicators": indicators,
                },
            }
        ),
        200,
    )


@market_bp.route("/assets/<symbol>/orderbook", methods=["GET"])
def get_orderbook(symbol: str) -> tuple[Response, int]:
    """Return L2 orderbook depth snapshot for a symbol."""
    try:
        levels = min(50, max(1, int(request.args.get("levels", 10))))
    except ValueError:
        levels = 10

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        asset = AssetDAO.get_by_symbol(conn, symbol)
        if not asset:
            return jsonify({"status": "error", "message": "Asset not found."}), 404
        snapshot = OrderBook.build_from_db(conn, asset["symbol"]).get_l2_snapshot(
            levels=levels
        )

    return jsonify({"status": "success", "data": {"orderbook": snapshot}}), 200


@market_bp.route("/assets/<symbol>/trades", methods=["GET"])
def get_recent_trades(symbol: str) -> tuple[Response, int]:
    """Return recent executed trade prints for a symbol."""
    try:
        limit = min(200, max(1, int(request.args.get("limit", 50))))
    except ValueError:
        limit = 50

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        asset = AssetDAO.get_by_symbol(conn, symbol)
        if not asset:
            return jsonify({"status": "error", "message": "Asset not found."}), 404
        trades = TradeDAO.list_for_symbol(conn, asset["symbol"], limit=limit)

    return (
        jsonify(
            {
                "status": "success",
                "data": {"symbol": asset["symbol"], "trades": trades},
            }
        ),
        200,
    )


@market_bp.route("/tick", methods=["POST"])
def step_market_tick() -> tuple[Response, int]:
    """Advance all equities by one simulated tick and broadcast over Socket.IO."""
    ticks = StreamGateway.broadcast_market_tick(current_app.config["DB_PATH"])
    return jsonify({"status": "success", "data": {"ticks": ticks}}), 200
