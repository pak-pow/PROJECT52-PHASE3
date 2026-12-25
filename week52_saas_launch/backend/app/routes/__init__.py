"""Route blueprints package for PulseFlow SaaS."""

from app.routes.admin_routes import admin_bp
from app.routes.auth_routes import auth_bp
from app.routes.billing_routes import billing_bp
from app.routes.health import health_bp
from app.routes.saas_routes import saas_bp
from app.routes.static_routes import static_bp

__all__ = [
    "admin_bp",
    "auth_bp",
    "billing_bp",
    "health_bp",
    "saas_bp",
    "static_bp",
]
