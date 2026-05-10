from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional


DB_PATH = Path(__file__).parent / "collab.db"
LEGACY_TEXT_PATTERNS = (
    "%【离线演示模式】未检测到 OPENAI_API_KEY%",
    "%可设置环境变量后切换到真实多智能体推理%",
    "%【在线模型调用失败，已切换到安全兜底结果】%",
)


@dataclass
class Room:
    room_id: str
    title: str
    draft_text: str
    version: int
    last_editor: str
    updated_at: str


@dataclass
class RoomEvent:
    room_id: str
    actor: str
    event_type: str
    payload: str
    created_at: str


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = _conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rooms (
                room_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                draft_text TEXT NOT NULL DEFAULT '',
                version INTEGER NOT NULL DEFAULT 1,
                last_editor TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS room_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id TEXT NOT NULL,
                actor TEXT NOT NULL,
                event_type TEXT NOT NULL,
                payload TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                username      TEXT PRIMARY KEY,
                display_name  TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                salt          TEXT NOT NULL,
                created_at    TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def list_rooms(limit: int = 30) -> List[Room]:
    conn = _conn()
    try:
        rows = conn.execute(
            """
            SELECT room_id, title, draft_text, version, last_editor, updated_at
            FROM rooms
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [Room(**dict(row)) for row in rows]
    finally:
        conn.close()


def get_room(room_id: str) -> Optional[Room]:
    conn = _conn()
    try:
        row = conn.execute(
            """
            SELECT room_id, title, draft_text, version, last_editor, updated_at
            FROM rooms
            WHERE room_id = ?
            """,
            (room_id,),
        ).fetchone()
        return Room(**dict(row)) if row else None
    finally:
        conn.close()


def create_room(room_id: str, title: str, creator: str) -> Room:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _conn()
    try:
        conn.execute(
            """
            INSERT INTO rooms (room_id, title, draft_text, version, last_editor, updated_at)
            VALUES (?, ?, '', 1, ?, ?)
            """,
            (room_id, title, creator, now),
        )
        conn.execute(
            """
            INSERT INTO room_events (room_id, actor, event_type, payload, created_at)
            VALUES (?, ?, 'create_room', ?, ?)
            """,
            (room_id, creator, title, now),
        )
        conn.commit()
    finally:
        conn.close()
    room = get_room(room_id)
    if not room:
        raise RuntimeError("room create failed")
    return room


def save_room_draft(
    room_id: str,
    editor: str,
    draft_text: str,
    expected_version: int,
    event_type: str = "manual_edit",
) -> tuple[bool, Optional[Room]]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _conn()
    try:
        cur = conn.execute(
            """
            UPDATE rooms
            SET draft_text = ?, version = version + 1, last_editor = ?, updated_at = ?
            WHERE room_id = ? AND version = ?
            """,
            (draft_text, editor, now, room_id, expected_version),
        )
        success = cur.rowcount == 1
        if success:
            conn.execute(
                """
                INSERT INTO room_events (room_id, actor, event_type, payload, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (room_id, editor, event_type, f"len={len(draft_text)}", now),
            )
            conn.commit()
    finally:
        conn.close()

    return success, get_room(room_id)


def list_room_events(room_id: str, limit: int = 50) -> List[RoomEvent]:
    conn = _conn()
    try:
        rows = conn.execute(
            """
            SELECT room_id, actor, event_type, payload, created_at
            FROM room_events
            WHERE room_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (room_id, limit),
        ).fetchall()
        return [RoomEvent(**dict(row)) for row in rows]
    finally:
        conn.close()


def find_rooms_with_legacy_content(limit: Optional[int] = None) -> List[Room]:
    where = " OR ".join(["draft_text LIKE ?"] * len(LEGACY_TEXT_PATTERNS))
    sql = (
        "SELECT room_id, title, draft_text, version, last_editor, updated_at "
        f"FROM rooms WHERE {where} ORDER BY updated_at DESC"
    )
    params: list[object] = list(LEGACY_TEXT_PATTERNS)
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)

    conn = _conn()
    try:
        rows = conn.execute(sql, tuple(params)).fetchall()
        return [Room(**dict(row)) for row in rows]
    finally:
        conn.close()


def reset_room_state(room_id: str, actor: str, clear_events: bool = False) -> Optional[Room]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = _conn()
    try:
        cur = conn.execute(
            """
            UPDATE rooms
            SET draft_text = '', version = version + 1, last_editor = ?, updated_at = ?
            WHERE room_id = ?
            """,
            (actor, now, room_id),
        )
        if cur.rowcount != 1:
            return None

        if clear_events:
            conn.execute("DELETE FROM room_events WHERE room_id = ?", (room_id,))

        conn.execute(
            """
            INSERT INTO room_events (room_id, actor, event_type, payload, created_at)
            VALUES (?, ?, 'maintenance_reset', ?, ?)
            """,
            (room_id, actor, f"history_cleared={1 if clear_events else 0}", now),
        )
        conn.commit()
    finally:
        conn.close()

    return get_room(room_id)


def cleanup_legacy_rooms(actor: str, clear_events: bool = True) -> List[Room]:
    cleaned: List[Room] = []
    for room in find_rooms_with_legacy_content():
        latest = reset_room_state(room.room_id, actor=actor, clear_events=clear_events)
        if latest:
            cleaned.append(latest)
    return cleaned
