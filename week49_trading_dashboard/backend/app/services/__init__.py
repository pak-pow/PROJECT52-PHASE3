"""Domain services package for PulseTrade."""

from app.services.auth_service import AuthService, require_auth
from app.services.indicator_engine import IndicatorEngine
from app.services.market_simulator import MarketSimulator
from app.services.matching_engine import MatchingEngine
from app.services.order_book import OrderBook
from app.services.portfolio_service import PortfolioService

__all__ = [
    "AuthService",
    "IndicatorEngine",
    "MarketSimulator",
    "MatchingEngine",
    "OrderBook",
    "PortfolioService",
    "require_auth",
]
