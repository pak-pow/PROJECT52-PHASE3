"""Flask application factory for PulseFlow SaaS."""

from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask, Response

from app.config.settings import Config
from app.db.schema import init_db
from app.routes import (
    admin_bp,
    auth_bp,
    billing_bp,
    health_bp,
    saas_bp,
    static_bp,
)
from app.services.monitoring import register_monitoring


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    """Create and configure the PulseFlow SaaS Flask application."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = Config.SECRET_KEY
    app.config["WEBHOOK_SECRET"] = Config.WEBHOOK_SECRET
    app.config["DB_PATH"] = Config.DB_PATH
    app.config["FRONTEND_DIR"] = Config.FRONTEND_DIR

    if test_config:
        app.config.update(test_config)

    db_path = app.config.get("DB_PATH", Config.DB_PATH)
    if str(db_path) != ":memory:" and not Path(db_path).exists():
        init_db(db_path=db_path, seed_defaults=True)

    register_monitoring(app)

    app.register_blueprint(health_bp)
    app.register_blueprint(static_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(saas_bp)
    app.register_blueprint(admin_bp)

    @app.after_request
    def apply_security_headers(response: Response) -> Response:
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = (
            "GET, POST, PUT, DELETE, OPTIONS"
        )
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type, Authorization, X-Webhook-Signature, X-Request-Id"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        return response

    return app
