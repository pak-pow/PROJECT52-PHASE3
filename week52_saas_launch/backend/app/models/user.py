"""User Data Access Object for PulseFlow SaaS."""

import hashlib
import hmac
import secrets
import sqlite3
from typing import Any, Dict, List, Optional


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256."""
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
    """Persistence operations for member and admin SaaS accounts."""

    @staticmethod
    def create(
        conn: sqlite3.Connection,
        username: str,
        email: str,
        password: str,
        role: str = "member",
    ) -> Dict[str, Any]:
        """Insert a new user account and return public fields."""
        pw_hash = hash_password(password)
        cursor = conn.execute(
            """
            INSERT INTO users (username, email, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            (username.strip(), email.strip().lower(), pw_hash, role),
        )
        conn.commit()
        user = UserDAO.get_by_id(conn, cursor.lastrowid)
        if not user:
            raise RuntimeError("Failed to retrieve created user.")
        return user

    @staticmethod
    def get_by_id(conn: sqlite3.Connection, user_id: int) -> Optional[Dict[str, Any]]:
        """Fetch public user fields by ID."""
        row = conn.execute(
            "SELECT id, username, email, role, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_username(
        conn: sqlite3.Connection, username: str, include_hash: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Fetch user by username."""
        if include_hash:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?", (username.strip(),)
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT id, username, email, role, created_at
                FROM users WHERE username = ?
                """,
                (username.strip(),),
            ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_email(
        conn: sqlite3.Connection, email: str, include_hash: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Fetch user by lowercase email."""
        if include_hash:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = LOWER(?)",
                (email.strip(),),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT id, username, email, role, created_at
                FROM users WHERE LOWER(email) = LOWER(?)
                """,
                (email.strip(),),
            ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_all(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        """List all registered users without password hashes."""
        rows = conn.execute(
            "SELECT id, username, email, role, created_at FROM users ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]
