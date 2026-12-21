"""Health check route for PulseFlow SaaS."""

from contextlib import closing
from typing import Tuple

from flask import Blueprint, Response, current_app, jsonify

from app.config.settings import Config
from app.db.connection import get_db_connection

health_bp = Blueprint("health", __name__)


@health_bp.route("/api/health", methods=["GET"])
def health_check() -> Tuple[Response, int]:
    """Verify application and SQLite WAL database connectivity."""
    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM plans").fetchone()
            plan_count = int(row["cnt"]) if row else 0
    except Exception as exc:
        return (
            jsonify(
                {
                    "status": "error",
                    "app": Config.APP_NAME,
                    "message": str(exc),
                }
            ),
            500,
        )

    return (
        jsonify(
            {
                "status": "ok",
                "app": Config.APP_NAME,
                "version": Config.APP_VERSION,
                "plans_seeded": plan_count,
            }
        ),
        200,
    )
