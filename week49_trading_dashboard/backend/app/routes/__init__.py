"""Route blueprints package for PulseTrade."""

from app.routes.auth_routes import auth_bp
from app.routes.health import health_bp
from app.routes.market_routes import market_bp
from app.routes.order_routes import order_bp
from app.routes.portfolio_routes import portfolio_bp
from app.routes.static_routes import static_bp
from app.routes.watchlist_routes import watchlist_bp

__all__ = [
    "auth_bp",
    "health_bp",
    "market_bp",
    "order_bp",
    "portfolio_bp",
    "static_bp",
    "watchlist_bp",
]
