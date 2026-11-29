
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from api.core.config import DB_PATH


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Open a connection; commit on success, roll back on error, always close.

    sqlite3's own context manager only commits, it never closes the connection.
    """
    db_path = Path(DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        str(db_path),
        timeout=10,
    )
    connection.row_factory = sqlite3.Row

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db() -> None:
    """Create the devices table and insert the default device if needed."""
    with get_db() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                room TEXT NOT NULL,
                online INTEGER NOT NULL DEFAULT 0,
                state TEXT NOT NULL DEFAULT 'unknown'
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                kind TEXT NOT NULL,
                level TEXT NOT NULL,
                device_id TEXT,
                message TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS automations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                device_id TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                params TEXT NOT NULL DEFAULT '{}',
                last_run TEXT
            )
            """
        )

        # One row per EMPTY -> OCCUPIED change of a presence sensor; the
        # routine learner reads these.
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS presence_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                room TEXT NOT NULL,
                device_id TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS presence_log_ts ON presence_log (ts)"
        )

        count = connection.execute(
            "SELECT COUNT(*) FROM devices"
        ).fetchone()[0]

        if count == 0:
            connection.execute(
                """
                INSERT INTO devices (
                    id, name, type, room, online, state
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "living-room-light",
                    "Salon Lambası",
                    "light",
                    "living-room",
                    0,
                    "unknown",
                ),
            )


def load_devices() -> dict:
    """Load all saved devices into a dictionary keyed by device ID."""
    devices = {}

    with get_db() as connection:
        rows = connection.execute(
            """
            SELECT id, name, type, room, online, state
            FROM devices
            ORDER BY room, name
            """
        ).fetchall()

    for row in rows:
        device = dict(row)
        device["online"] = bool(device["online"])
        devices[device["id"]] = device

    return devices


def save_device(device: dict) -> None:
    """Insert a device or update its existing database record."""
    with get_db() as connection:
        connection.execute(
            """
            INSERT INTO devices (
                id, name, type, room, online, state
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                type = excluded.type,
                room = excluded.room,
                online = excluded.online,
                state = excluded.state
            """,
            (
                device["id"],
                device["name"],
                device["type"],
                device["room"],
                int(bool(device["online"])),
                str(device["state"]),
            ),
        )


def delete_device(device_id: str) -> bool:
    """Delete a device and return whether a record was removed."""
    with get_db() as connection:
        cursor = connection.execute(
            "DELETE FROM devices WHERE id = ?",
            (device_id,),
        )
        return cursor.rowcount > 0


# ---------------------------------------------------------------- events

EVENT_RETENTION = 1000


def insert_event(event: dict) -> dict:
    """Store an event and keep only the newest EVENT_RETENTION rows."""
    with get_db() as connection:
        cursor = connection.execute(
            """
            INSERT INTO events (ts, kind, level, device_id, message)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                event["ts"],
                event["kind"],
                event["level"],
                event.get("device_id"),
                event["message"],
            ),
        )
        event_id = cursor.lastrowid
        connection.execute(
            "DELETE FROM events WHERE id <= ?",
            (event_id - EVENT_RETENTION,),
        )

    return {**event, "id": event_id}


def list_events(limit: int = 50) -> list[dict]:
    with get_db() as connection:
        rows = connection.execute(
            """
            SELECT id, ts, kind, level, device_id, message
            FROM events ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]


# ---------------------------------------------------------------- automations

def _automation_from_row(row: sqlite3.Row) -> dict:
    automation = dict(row)
    automation["enabled"] = bool(automation["enabled"])
    automation["params"] = json.loads(automation["params"] or "{}")
    return automation


def list_automations() -> list[dict]:
    with get_db() as connection:
        rows = connection.execute(
            """
            SELECT id, kind, device_id, enabled, params, last_run
            FROM automations ORDER BY id
            """
        ).fetchall()

    return [_automation_from_row(row) for row in rows]


def insert_automation(kind: str, device_id: str, params: dict) -> dict:
    with get_db() as connection:
        cursor = connection.execute(
            """
            INSERT INTO automations (kind, device_id, enabled, params)
            VALUES (?, ?, 1, ?)
            """,
            (kind, device_id, json.dumps(params, ensure_ascii=False)),
        )
        row = connection.execute(
            """
            SELECT id, kind, device_id, enabled, params, last_run
            FROM automations WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()

    return _automation_from_row(row)


def update_automation(automation_id: int, **fields) -> dict | None:
    allowed = {"enabled", "last_run"}
    updates = {key: value for key, value in fields.items() if key in allowed}

    with get_db() as connection:
        if updates:
            assignments = ", ".join(f"{key} = ?" for key in updates)
            values = [
                int(value) if key == "enabled" else value
                for key, value in updates.items()
            ]
            connection.execute(
                f"UPDATE automations SET {assignments} WHERE id = ?",
                (*values, automation_id),
            )

        row = connection.execute(
            """
            SELECT id, kind, device_id, enabled, params, last_run
            FROM automations WHERE id = ?
            """,
            (automation_id,),
        ).fetchone()

    return _automation_from_row(row) if row else None


def delete_automation(automation_id: int) -> bool:
    with get_db() as connection:
        cursor = connection.execute(
            "DELETE FROM automations WHERE id = ?",
            (automation_id,),
        )
        return cursor.rowcount > 0


# ---------------------------------------------------------------- presence log

PRESENCE_RETENTION_DAYS = 60


def insert_presence_entry(ts: str, room: str, device_id: str) -> None:
    """Store a room entry (ts: UTC ISO 8601) and drop rows older than the retention."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=PRESENCE_RETENTION_DAYS)).isoformat(timespec="seconds")
    with get_db() as connection:
        connection.execute(
            "INSERT INTO presence_log (ts, room, device_id) VALUES (?, ?, ?)",
            (ts, room, device_id),
        )
        connection.execute("DELETE FROM presence_log WHERE ts < ?", (cutoff,))


def list_presence_entries(since: str) -> list[dict]:
    """Room entries at or after `since` (UTC ISO 8601), oldest first."""
    with get_db() as connection:
        rows = connection.execute(
            "SELECT ts, room, device_id FROM presence_log WHERE ts >= ? ORDER BY ts",
            (since,),
        ).fetchall()
    return [dict(row) for row in rows]
