"""Portfolio summary, positions, and trade history REST endpoints."""

from contextlib import closing

from flask import Blueprint, Response, current_app, g, jsonify

from app.db.connection import get_db_connection
from app.models import PositionDAO, TradeDAO
from app.services.auth_service import require_auth
from app.services.portfolio_service import PortfolioService

portfolio_bp = Blueprint("portfolio", __name__, url_prefix="/api/portfolio")


@portfolio_bp.route("/summary", methods=["GET"])
@require_auth()
def get_summary() -> tuple[Response, int]:
    """Return mark-to-market portfolio valuation and P&L breakdown."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        summary = PortfolioService.get_portfolio_summary(
            conn, int(g.current_user["id"])
        )
    return jsonify({"status": "success", "data": {"portfolio": summary}}), 200


@portfolio_bp.route("/positions", methods=["GET"])
@require_auth()
def get_positions() -> tuple[Response, int]:
    """List current open equity positions for the authenticated trader."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        positions = PositionDAO.list_for_user(conn, int(g.current_user["id"]))
    return jsonify({"status": "success", "data": {"positions": positions}}), 200


@portfolio_bp.route("/trades", methods=["GET"])
@require_auth()
def get_trades() -> tuple[Response, int]:
    """List executed trade history for the authenticated trader."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        trades = TradeDAO.list_for_user(conn, int(g.current_user["id"]))
    return jsonify({"status": "success", "data": {"trades": trades}}), 200
