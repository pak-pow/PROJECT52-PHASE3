"""Flask application factory for PulseTrade."""

from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask, Response

from app.config.settings import Config
from app.db.schema import init_db
from app.routes import (
    auth_bp,
    health_bp,
    market_bp,
    order_bp,
    portfolio_bp,
    static_bp,
    watchlist_bp,
)
from app.ws.stream_gateway import StreamGateway


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    """Create and configure the PulseTrade Flask application."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = Config.SECRET_KEY
    app.config["DB_PATH"] = Config.DB_PATH
    app.config["FRONTEND_DIR"] = Config.FRONTEND_DIR
    app.config["DEFAULT_PAGE_SIZE"] = Config.DEFAULT_PAGE_SIZE
    app.config["MAX_PAGE_SIZE"] = Config.MAX_PAGE_SIZE

    if test_config:
        app.config.update(test_config)

    db_path = app.config.get("DB_PATH", Config.DB_PATH)
    if str(db_path) != ":memory:" and not Path(db_path).exists():
        init_db(db_path=db_path, seed_defaults=True)

    app.register_blueprint(health_bp)
    app.register_blueprint(static_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(market_bp)
    app.register_blueprint(order_bp)
    app.register_blueprint(portfolio_bp)
    app.register_blueprint(watchlist_bp)
    StreamGateway.init_app(app)

    @app.after_request
    def apply_security_headers(response: Response) -> Response:
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = (
            "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        )
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type, Authorization, X-Request-ID"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        return response

    return app
