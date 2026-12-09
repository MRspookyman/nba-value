from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path


class Store:
    """SQLite local: caché de respuestas de API e histórico de picks."""

    def __init__(self, path: Path):
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, fetched_at REAL NOT NULL, payload TEXT NOT NULL)"
        )

    def cache_get(self, key: str, max_age_s: float):
        row = self.db.execute("SELECT fetched_at, payload FROM cache WHERE key = ?", (key,)).fetchone()
        if row is None or time.time() - row[0] > max_age_s:
            return None
        return json.loads(row[1])

    def cache_put(self, key: str, obj) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO cache(key, fetched_at, payload) VALUES (?, ?, ?)",
            (key, time.time(), json.dumps(obj)),
        )
        self.db.commit()

    def close(self) -> None:
        self.db.close()
