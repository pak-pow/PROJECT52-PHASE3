"""Shared pytest fixtures for PulseTrade backend tests."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Generator

import pytest

from app import create_app
from app.db.connection import get_db_connection
from app.db.schema import init_db


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    """Provide an isolated temporary SQLite WAL database initialized with seed data."""
    target = tmp_path / "test_pulsetrade.db"
    init_db(db_path=target, seed_defaults=True)
    return target


@pytest.fixture()
def db_conn(db_path: Path) -> Generator[sqlite3.Connection, None, None]:
    """Provide an open SQLite connection with guaranteed teardown."""
    with closing(get_db_connection(db_path)) as conn:
        yield conn


@pytest.fixture()
def app(db_path: Path):
    """Provide a Flask test app bound to the isolated database."""
    application = create_app(
        {
            "TESTING": True,
            "DB_PATH": db_path,
        }
    )
    return application


@pytest.fixture()
def client(app):
    """Provide a Flask test client."""
    return app.test_client()
