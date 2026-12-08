"""SQLite connection lifecycle helpers."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def open_connection(path: str | Path, /, **kwargs: object) -> Iterator[sqlite3.Connection]:
    """Commit or roll back like ``sqlite3.Connection`` and always close it."""
    connection = sqlite3.connect(path, **kwargs)
    try:
        with connection:
            yield connection
    finally:
        connection.close()
