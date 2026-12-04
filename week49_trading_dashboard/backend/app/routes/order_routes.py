"""Order entry, listing, and cancellation REST endpoints for PulseTrade."""

from contextlib import closing

from flask import Blueprint, Response, current_app, g, jsonify, request

from app.db.connection import get_db_connection
from app.models import OrderDAO
from app.services.auth_service import require_auth
from app.services.order_book import OrderBook
from app.services.portfolio_service import PortfolioService
from app.ws.stream_gateway import StreamGateway

order_bp = Blueprint("orders", __name__, url_prefix="/api/orders")


@order_bp.route("", methods=["GET"])
@require_auth()
def list_orders() -> tuple[Response, int]:
    """List orders belonging to the authenticated trader."""
    status = request.args.get("status")
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        orders = OrderDAO.list_for_user(conn, g.current_user["id"], status=status)
    return jsonify({"status": "success", "data": {"orders": orders}}), 200


@order_bp.route("", methods=["POST"])
@require_auth()
def place_order() -> tuple[Response, int]:
    """Place, match, and settle a trading order."""
    payload = request.get_json(silent=True) or {}
    symbol = str(payload.get("symbol") or "")
    side = str(payload.get("side") or "")
    order_type = str(payload.get("order_type") or "MARKET")
    raw_qty = payload.get("quantity")
    limit_price = payload.get("limit_price")
    stop_price = payload.get("stop_price")

    try:
        quantity = float(raw_qty)
    except (TypeError, ValueError):
        return (
            jsonify({"status": "error", "message": "Valid quantity is required."}),
            400,
        )

    user_id = int(g.current_user["id"])
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        try:
            result = PortfolioService.place_and_settle_order(
                conn=conn,
                user_id=user_id,
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                limit_price=float(limit_price) if limit_price is not None else None,
                stop_price=float(stop_price) if stop_price is not None else None,
            )
            summary = PortfolioService.get_portfolio_summary(conn, user_id)
        except ValueError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 400

    norm_symbol = result["order"]["symbol"]
    StreamGateway.emit_orderbook(norm_symbol, result["orderbook"])
    for trade in result["trades"]:
        StreamGateway.emit_trade(trade)
    StreamGateway.emit_portfolio_update(user_id, summary)

    return jsonify({"status": "success", "data": result}), 201


@order_bp.route("/<int:order_id>", methods=["DELETE"])
@require_auth()
def cancel_order(order_id: int) -> tuple[Response, int]:
    """Cancel an open order and release reserved funds or shares."""
    user_id = int(g.current_user["id"])
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        try:
            canceled = PortfolioService.cancel_and_release(
                conn, order_id=order_id, user_id=user_id
            )
            snapshot = OrderBook.build_from_db(
                conn, canceled["symbol"]
            ).get_l2_snapshot()
            summary = PortfolioService.get_portfolio_summary(conn, user_id)
        except PermissionError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 403
        except ValueError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 400

    StreamGateway.emit_orderbook(canceled["symbol"], snapshot)
    StreamGateway.emit_portfolio_update(user_id, summary)
    return (
        jsonify({"status": "success", "data": {"order": canceled}}),
        200,
    )
