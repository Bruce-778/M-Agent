from __future__ import annotations

import hashlib
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from storage import DB_PATH


@dataclass
class User:
    username: str
    display_name: str
    created_at: str


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_users_table() -> None:
    conn = _conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                username     TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                salt         TEXT NOT NULL,
                created_at   TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), 200_000
    ).hex()


def register(username: str, display_name: str, password: str) -> tuple[bool, str]:
    if not username or not password:
        return False, "用户名和密码不能为空"
    if len(password) < 4:
        return False, "密码长度至少 4 位"

    conn = _conn()
    try:
        exists = conn.execute(
            "SELECT 1 FROM users WHERE username = ?", (username,)
        ).fetchone()
        if exists:
            return False, "用户名已存在"

        salt = os.urandom(16).hex()
        pw_hash = _hash_password(password, salt)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "INSERT INTO users (username, display_name, password_hash, salt, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (username, display_name or username, pw_hash, salt, now),
        )
        conn.commit()
        return True, ""
    finally:
        conn.close()


def login(username: str, password: str) -> tuple[bool, Optional[User]]:
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT username, display_name, password_hash, salt, created_at "
            "FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not row:
            return False, None
        if _hash_password(password, row["salt"]) != row["password_hash"]:
            return False, None
        return True, User(
            username=row["username"],
            display_name=row["display_name"],
            created_at=row["created_at"],
        )
    finally:
        conn.close()


def get_user(username: str) -> Optional[User]:
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT username, display_name, created_at FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        return User(**dict(row)) if row else None
    finally:
        conn.close()
