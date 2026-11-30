"""Application settings for PulseTrade real-time trading platform."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent


class Config:
    """Central configuration class with environment overrides."""

    APP_NAME: str = "PulseTrade"
    APP_VERSION: str = "1.0.0"

    SECRET_KEY: str = os.environ.get(
        "PULSETRADE_SECRET_KEY", "pulsetrade-dev-secret-key-change-in-prod"
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_HOURS: int = int(os.environ.get("PULSETRADE_JWT_HOURS", "24"))

    DATA_DIR: Path = BASE_DIR / "data"
    DB_PATH: Path = Path(
        os.environ.get("PULSETRADE_DB_PATH", str(DATA_DIR / "pulsetrade.db"))
    )
    FRONTEND_DIR: Path = PROJECT_ROOT / "frontend"

    DEFAULT_CASH_BALANCE: float = float(
        os.environ.get("PULSETRADE_INITIAL_CASH", "100000.0")
    )
    TICK_INTERVAL_SECONDS: float = float(
        os.environ.get("PULSETRADE_TICK_INTERVAL", "1.0")
    )
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100
