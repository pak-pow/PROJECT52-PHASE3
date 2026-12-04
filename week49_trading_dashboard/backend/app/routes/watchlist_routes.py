"""Watchlist management REST endpoints for PulseTrade."""

from contextlib import closing

from flask import Blueprint, Response, current_app, g, jsonify, request

from app.db.connection import get_db_connection
from app.models import AssetDAO, WatchlistDAO
from app.services.auth_service import require_auth

watchlist_bp = Blueprint("watchlist", __name__, url_prefix="/api/watchlist")


@watchlist_bp.route("", methods=["GET"])
@require_auth()
def get_watchlist() -> tuple[Response, int]:
    """Return authenticated trader's watchlisted assets."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        items = WatchlistDAO.list_for_user(conn, int(g.current_user["id"]))
    return jsonify({"status": "success", "data": {"watchlist": items}}), 200


@watchlist_bp.route("", methods=["POST"])
@require_auth()
def add_to_watchlist() -> tuple[Response, int]:
    """Add an equity symbol to the trader's watchlist."""
    payload = request.get_json(silent=True) or {}
    symbol = str(payload.get("symbol") or "").strip().upper()
    if not symbol:
        return (
            jsonify({"status": "error", "message": "Symbol is required."}),
            400,
        )

    user_id = int(g.current_user["id"])
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        asset = AssetDAO.get_by_symbol(conn, symbol)
        if not asset:
            return jsonify({"status": "error", "message": "Asset not found."}), 404
        WatchlistDAO.add(conn, user_id, asset["symbol"])
        items = WatchlistDAO.list_for_user(conn, user_id)

    return jsonify({"status": "success", "data": {"watchlist": items}}), 201


@watchlist_bp.route("/<symbol>", methods=["DELETE"])
@require_auth()
def remove_from_watchlist(symbol: str) -> tuple[Response, int]:
    """Remove an equity symbol from the trader's watchlist."""
    user_id = int(g.current_user["id"])
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        removed = WatchlistDAO.remove(conn, user_id, symbol)
        if not removed:
            return (
                jsonify({"status": "error", "message": "Symbol not in watchlist."}),
                404,
            )
        items = WatchlistDAO.list_for_user(conn, user_id)

    return jsonify({"status": "success", "data": {"watchlist": items}}), 200
