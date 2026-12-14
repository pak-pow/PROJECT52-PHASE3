"""Application settings for PulseCart v2 e-commerce platform."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent


class Config:
    """Central configuration with environment overrides."""

    APP_NAME: str = "PulseCart v2"
    APP_VERSION: str = "2.0.0"

    SECRET_KEY: str = os.environ.get(
        "PULSECART_SECRET_KEY", "pulsecart-v2-dev-secret-key"
    )
    DATA_DIR: Path = BASE_DIR / "data"
    DB_PATH: Path = Path(
        os.environ.get("PULSECART_DB_PATH", str(DATA_DIR / "pulsecart_v2.db"))
    )
    FRONTEND_DIR: Path = PROJECT_ROOT / "frontend"

    TAX_RATE: float = 0.08
    FREE_SHIPPING_THRESHOLD: float = 100.0
    FLAT_SHIPPING_FEE: float = 9.99
