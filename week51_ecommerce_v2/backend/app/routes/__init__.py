"""Route blueprints package for PulseCart v2."""

from app.routes.admin_routes import admin_bp
from app.routes.auth_routes import auth_bp
from app.routes.cart_routes import cart_bp
from app.routes.catalog_routes import catalog_bp
from app.routes.health import health_bp
from app.routes.order_routes import order_bp
from app.routes.static_routes import static_bp

__all__ = [
    "admin_bp",
    "auth_bp",
    "cart_bp",
    "catalog_bp",
    "health_bp",
    "order_bp",
    "static_bp",
]
