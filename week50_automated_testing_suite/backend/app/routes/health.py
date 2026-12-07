"""Health check route for PulseTest."""

from contextlib import closing

from flask import Blueprint, Response, current_app, jsonify

from app.config.settings import Config
from app.db.connection import get_db_connection

health_bp = Blueprint("health", __name__)


@health_bp.route("/api/health", methods=["GET"])
def health_check() -> tuple[Response, int]:
    """Verify application and SQLite WAL telemetry database connectivity."""
    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM test_runs").fetchone()
            run_count = int(row["cnt"]) if row else 0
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
                "runs_recorded": run_count,
            }
        ),
        200,
    )
