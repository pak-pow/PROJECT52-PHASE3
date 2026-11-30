"""User Data Access Object for PulseTrade."""

import hashlib
import hmac
import secrets
import sqlite3
from typing import Any, Dict, Optional


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with random salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt, expected = parts
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()
    return hmac.compare_digest(digest, expected)


class UserDAO:
    """Persistence operations for trading accounts and cash balances."""

    @staticmethod
    def create(
        conn: sqlite3.Connection,
        username: str,
        email: str,
        password: str,
        role: str = "trader",
        cash_balance: float = 100000.0,
    ) -> Dict[str, Any]:
        """Insert a new user account and return the public record."""
        pw_hash = hash_password(password)
        cursor = conn.execute(
            """
            INSERT INTO users (username, email, password_hash, role, cash_balance)
            VALUES (?, ?, ?, ?, ?)
            """,
            (username.strip(), email.strip().lower(), pw_hash, role, cash_balance),
        )
        conn.commit()
        user = UserDAO.get_by_id(conn, cursor.lastrowid)
        if not user:
            raise RuntimeError("Failed to retrieve newly created user.")
        return user

    @staticmethod
    def get_by_id(conn: sqlite3.Connection, user_id: int) -> Optional[Dict[str, Any]]:
        """Fetch a user by ID without exposing password_hash."""
        row = conn.execute(
            """
            SELECT id, username, email, role, cash_balance, reserved_cash, created_at
            FROM users WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_username(
        conn: sqlite3.Connection, username: str, include_hash: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Fetch a user by username."""
        cols = (
            "id, username, email, password_hash, role, cash_balance, "
            "reserved_cash, created_at"
            if include_hash
            else "id, username, email, role, cash_balance, reserved_cash, created_at"
        )
        row = conn.execute(
            f"SELECT {cols} FROM users WHERE username = ?",  # nosec B608
            (username.strip(),),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_email(
        conn: sqlite3.Connection, email: str, include_hash: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Fetch a user by normalized lowercase email."""
        cols = (
            "id, username, email, password_hash, role, cash_balance, "
            "reserved_cash, created_at"
            if include_hash
            else "id, username, email, role, cash_balance, reserved_cash, created_at"
        )
        row = conn.execute(
            f"SELECT {cols} FROM users WHERE LOWER(email) = LOWER(?)",  # nosec B608
            (email.strip(),),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def update_balances(
        conn: sqlite3.Connection,
        user_id: int,
        cash_balance: float,
        reserved_cash: float,
    ) -> Optional[Dict[str, Any]]:
        """Update cash_balance and reserved_cash for a user."""
        conn.execute(
            """
            UPDATE users
            SET cash_balance = ?, reserved_cash = ?
            WHERE id = ?
            """,
            (round(cash_balance, 4), round(reserved_cash, 4), user_id),
        )
        conn.commit()
        return UserDAO.get_by_id(conn, user_id)
