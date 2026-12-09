"""
Database layer for TravelBrain.

Provides SQLite persistence for user accounts, saved trips, and shareable links.
Works out of the box with zero external dependencies, with schema migrations.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_DB_PATH = DATA_DIR / "travelbrain.db"


def _hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    """PBKDF2 HMAC SHA-256 cryptographic password hashing."""
    if not salt:
        salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return key.hex(), salt


def _verify_password(password: str, password_hash: str, salt: str) -> bool:
    computed_hash, _ = _hash_password(password, salt)
    return secrets.compare_digest(computed_hash, password_hash)


def get_connection(db_path: Optional[Path | str] = None) -> sqlite3.Connection:
    path = db_path if db_path is not None else DEFAULT_DB_PATH
    if isinstance(path, str) and path.startswith("file:"):
        conn = sqlite3.connect(path, uri=True)
    elif isinstance(path, (str, Path)) and str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path))
    else:
        conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Optional[Path | str] = None) -> None:
    """Initialize database tables."""
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    name TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trips (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    duration_days INTEGER NOT NULL,
                    state_json TEXT NOT NULL,
                    is_shared INTEGER NOT NULL DEFAULT 0,
                    share_token TEXT UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_trips_user ON trips(user_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_trips_share ON trips(share_token)")

            # Schema evolution: add profile columns if not present
            user_cols = [c["name"] for c in conn.execute("PRAGMA table_info(users)").fetchall()]
            if "role" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'")
            if "home_city" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN home_city TEXT DEFAULT 'Delhi'")
            if "currency" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN currency TEXT DEFAULT 'INR'")
            if "travel_pace" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN travel_pace TEXT DEFAULT 'balanced'")
    finally:
        conn.close()


class Database:
    def __init__(self, db_path: Optional[Path | str] = None):
        self._keepalive_conn: Optional[sqlite3.Connection] = None
        if db_path == ":memory:":
            self._mem_id = uuid.uuid4().hex
            self.db_path = f"file:mem_{self._mem_id}?mode=memory&cache=shared"
            self._keepalive_conn = sqlite3.connect(self.db_path, uri=True)
        else:
            self.db_path = db_path
        init_db(self.db_path)

    def close(self) -> None:
        if self._keepalive_conn is not None:
            self._keepalive_conn.close()
            self._keepalive_conn = None

    def _conn(self) -> sqlite3.Connection:
        return get_connection(self.db_path)

    # ---- Users ----

    def create_user(self, email: str, password: str, name: str) -> dict[str, Any]:
        email_clean = email.strip().lower()
        if not email_clean or "@" not in email_clean:
            raise ValueError("Invalid email address.")
        if len(password) < 6:
            raise ValueError("Password must be at least 6 characters.")

        password_hash, salt = _hash_password(password)
        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()

        conn = self._conn()
        try:
            with conn:
                conn.execute(
                    "INSERT INTO users (id, email, password_hash, salt, name, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (user_id, email_clean, password_hash, salt, name.strip(), now),
                )
            return {"id": user_id, "email": email_clean, "name": name.strip(), "created_at": now}
        except sqlite3.IntegrityError:
            raise ValueError(f"User with email '{email_clean}' already exists.")
        finally:
            conn.close()

    def authenticate_user(self, email: str, password: str) -> Optional[dict[str, Any]]:
        email_clean = email.strip().lower()
        conn = self._conn()
        try:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email_clean,)).fetchone()
            if not row:
                return None
            if _verify_password(password, row["password_hash"], row["salt"]):
                return {
                    "id": row["id"],
                    "email": row["email"],
                    "name": row["name"],
                    "role": row["role"] if "role" in row.keys() else "user",
                    "home_city": row["home_city"] if "home_city" in row.keys() else "Delhi",
                    "currency": row["currency"] if "currency" in row.keys() else "INR",
                    "travel_pace": row["travel_pace"] if "travel_pace" in row.keys() else "balanced",
                    "created_at": row["created_at"],
                }
            return None
        finally:
            conn.close()

    def get_user_by_id(self, user_id: str) -> Optional[dict[str, Any]]:
        conn = self._conn()
        try:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return None
            return {
                "id": row["id"],
                "email": row["email"],
                "name": row["name"],
                "role": row["role"] if "role" in row.keys() else "user",
                "home_city": row["home_city"] if "home_city" in row.keys() else "Delhi",
                "currency": row["currency"] if "currency" in row.keys() else "INR",
                "travel_pace": row["travel_pace"] if "travel_pace" in row.keys() else "balanced",
                "created_at": row["created_at"],
            }
        finally:
            conn.close()

    def update_user_profile(
        self,
        user_id: str,
        name: Optional[str] = None,
        home_city: Optional[str] = None,
        currency: Optional[str] = None,
        travel_pace: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        conn = self._conn()
        try:
            with conn:
                updates = []
                params = []
                if name:
                    updates.append("name = ?")
                    params.append(name.strip())
                if home_city:
                    updates.append("home_city = ?")
                    params.append(home_city.strip())
                if currency:
                    updates.append("currency = ?")
                    params.append(currency.strip().upper())
                if travel_pace:
                    updates.append("travel_pace = ?")
                    params.append(travel_pace.strip().lower())
                if updates:
                    params.append(user_id)
                    conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)
            return self.get_user_by_id(user_id)
        finally:
            conn.close()

    def list_all_users(self) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            rows = conn.execute(
                """
                SELECT u.id, u.email, u.name, u.role, u.home_city, u.currency, u.travel_pace, u.created_at,
                       COUNT(t.id) as trips_count
                FROM users u
                LEFT JOIN trips t ON u.id = t.user_id
                GROUP BY u.id
                ORDER BY u.created_at DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def list_all_trips(self) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            rows = conn.execute(
                """
                SELECT t.id, t.user_id, t.title, t.destination, t.duration_days, t.is_shared,
                       t.share_token, t.created_at, t.updated_at, u.name as user_name, u.email as user_email
                FROM trips t
                LEFT JOIN users u ON t.user_id = u.id
                ORDER BY t.created_at DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def set_user_role(self, user_id: str, role: str) -> bool:
        conn = self._conn()
        try:
            with conn:
                cursor = conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
                return cursor.rowcount > 0
        finally:
            conn.close()

    def get_admin_stats(self) -> dict[str, Any]:
        conn = self._conn()
        try:
            users_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            trips_count = conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
            shared_count = conn.execute("SELECT COUNT(*) FROM trips WHERE is_shared = 1").fetchone()[0]
            return {
                "total_users": users_count,
                "total_trips": trips_count,
                "total_shared_trips": shared_count,
            }
        finally:
            conn.close()

    # ---- Trips ----

    def save_trip(
        self,
        user_id: str,
        title: str,
        destination: str,
        duration_days: int,
        state_dict: dict[str, Any],
        trip_id: Optional[str] = None,
    ) -> dict[str, Any]:
        tid = trip_id or f"trip_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        state_str = json.dumps(state_dict, default=str)

        conn = self._conn()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT INTO trips (id, user_id, title, destination, duration_days, state_json, is_shared, share_token, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 0, NULL, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        destination = excluded.destination,
                        duration_days = excluded.duration_days,
                        state_json = excluded.state_json,
                        updated_at = excluded.updated_at
                    """,
                    (tid, user_id, title, destination, duration_days, state_str, now, now),
                )
            return {
                "id": tid,
                "user_id": user_id,
                "title": title,
                "destination": destination,
                "duration_days": duration_days,
                "created_at": now,
                "updated_at": now,
            }
        finally:
            conn.close()

    def list_user_trips(self, user_id: str) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            rows = conn.execute(
                """
                SELECT id, title, destination, duration_days, is_shared, share_token, created_at, updated_at
                FROM trips
                WHERE user_id = ?
                ORDER BY updated_at DESC
                """,
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_trip(self, trip_id: str, user_id: Optional[str] = None) -> Optional[dict[str, Any]]:
        conn = self._conn()
        try:
            if user_id:
                row = conn.execute("SELECT * FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id)).fetchone()
            else:
                row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
            if not row:
                return None
            res = dict(row)
            res["state"] = json.loads(res["state_json"])
            del res["state_json"]
            return res
        finally:
            conn.close()

    def delete_trip(self, trip_id: str, user_id: str) -> bool:
        conn = self._conn()
        try:
            with conn:
                cursor = conn.execute("DELETE FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id))
                return cursor.rowcount > 0
        finally:
            conn.close()

    def create_share_token(self, trip_id: str, user_id: str) -> Optional[str]:
        token = secrets.token_urlsafe(16)
        conn = self._conn()
        try:
            with conn:
                cursor = conn.execute(
                    "UPDATE trips SET is_shared = 1, share_token = ? WHERE id = ? AND user_id = ?",
                    (token, trip_id, user_id),
                )
                if cursor.rowcount > 0:
                    return token
                return None
        finally:
            conn.close()

    def get_shared_trip(self, share_token: str) -> Optional[dict[str, Any]]:
        conn = self._conn()
        try:
            row = conn.execute("SELECT * FROM trips WHERE share_token = ? AND is_shared = 1", (share_token,)).fetchone()
            if not row:
                return None
            res = dict(row)
            res["state"] = json.loads(res["state_json"])
            del res["state_json"]
            return res
        finally:
            conn.close()
