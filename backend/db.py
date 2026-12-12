"""The UnderCover database: SQLite, seeded from the files in data/."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent.parent / "data"

SCHEMA = """
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    status TEXT NOT NULL,
    body TEXT NOT NULL,
    decision TEXT,
    payment TEXT,
    sign_off TEXT,
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE steps (
    claim_id TEXT NOT NULL,
    at TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE TABLE runs (
    run_id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    cap INTEGER,
    todos TEXT NOT NULL DEFAULT '[]',
    summary TEXT,
    finished_at TEXT
);
CREATE TABLE records (
    kind TEXT NOT NULL,
    record_id TEXT NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (kind, record_id)
);
"""

RECORD_FILES = {
    "policy": ("policies.json", "policy_id"),
    "customer": ("customers.json", "customer_id"),
    "handler": ("handlers.json", "handler_id"),
}


def load(name: str) -> Any:
    """Read one JSON file from data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def db_path() -> Path:
    """Return the database path from UNDERCOVER_DB, or undercover.db."""
    return Path(os.getenv("UNDERCOVER_DB", "undercover.db"))


def reset() -> None:
    """Delete the database and seed a fresh one from data/."""
    path = db_path()
    path.unlink(missing_ok=True)
    connection = sqlite3.connect(path)
    with connection:
        connection.executescript(SCHEMA)
        for position, claim in enumerate(load("claims.json")):
            connection.execute(
                "INSERT INTO claims (claim_id, position, status, body) "
                "VALUES (?, ?, 'waiting', ?)",
                (claim["claim_id"], position, json.dumps(claim)),
            )
        for kind, (file_name, id_field) in RECORD_FILES.items():
            for record in load(file_name):
                connection.execute(
                    "INSERT INTO records VALUES (?, ?, ?)",
                    (kind, record[id_field], json.dumps(record)),
                )
    connection.close()


def ensure_seeded() -> None:
    """Seed the database if it doesn't exist yet."""
    if not db_path().exists():
        reset()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database, commit on success and close it afterwards."""
    connection = sqlite3.connect(db_path())
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def get_record(connection: sqlite3.Connection, kind: str, record_id: str) -> Any:
    """Return one policy, customer or handler, or None if there's no such record."""
    row = connection.execute(
        "SELECT body FROM records WHERE kind = ? AND record_id = ?", (kind, record_id)
    ).fetchone()
    return json.loads(row["body"]) if row else None


def now() -> str:
    """Return the current UTC time, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")
