from __future__ import annotations

import sqlite3
from pathlib import Path

from src.config import PROJECT_ROOT, get_env_str
from src.storage.migrations import initialize_schema


def default_database_path() -> Path:
    configured = get_env_str("API_DATABASE_PATH", "data/app/app.sqlite")
    path = Path(configured)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def connect(database_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(database_path) if database_path is not None else default_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(database_path: Path | str | None = None) -> None:
    with connect(database_path) as connection:
        initialize_schema(connection)


def healthcheck(database_path: Path | str | None = None) -> bool:
    try:
        with connect(database_path) as connection:
            initialize_schema(connection)
            row = connection.execute("SELECT 1 AS ok").fetchone()
    except sqlite3.Error:
        return False
    return bool(row and row["ok"] == 1)
