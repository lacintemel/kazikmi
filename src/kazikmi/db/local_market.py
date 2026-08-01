"""Small durable market-activity fallback for a database-free local MVP."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from threading import RLock


@dataclass(frozen=True)
class LocalPopularity:
    """Aggregated privacy-light events from the local activity store."""

    event_count: int
    brand_counts: list[tuple[str, int]]
    model_counts: dict[str, list[tuple[str, int]]]


class LocalMarketActivityStore:
    """Persist catalog selections locally without storing search text or URLs."""

    def __init__(self, path: Path) -> None:
        self.path = path.resolve()
        self._lock = RLock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=3)
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def _initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS market_interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    visitor_id TEXT,
                    event_type TEXT NOT NULL,
                    brand TEXT NOT NULL,
                    model TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_local_market_created "
                "ON market_interactions(created_at)"
            )

    def record(
        self,
        *,
        visitor_id: str | None,
        event_type: str,
        brand: str,
        model: str | None,
    ) -> None:
        """Record one catalog-backed selection."""
        created_at = datetime.now(UTC).replace(microsecond=0).isoformat()
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO market_interactions
                    (visitor_id, event_type, brand, model, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (visitor_id, event_type, brand, model, created_at),
            )

    def popularity_since(self, since: datetime) -> LocalPopularity:
        """Aggregate counts newer than the supplied UTC boundary."""
        since_text = since.astimezone(UTC).replace(microsecond=0).isoformat()
        with self._lock, self._connect() as connection:
            event_count = int(
                connection.execute(
                    "SELECT COUNT(*) FROM market_interactions WHERE created_at >= ?",
                    (since_text,),
                ).fetchone()[0]
            )
            brand_rows = connection.execute(
                """
                SELECT brand, COUNT(*) AS n
                FROM market_interactions
                WHERE created_at >= ?
                GROUP BY brand
                ORDER BY n DESC, brand ASC
                """,
                (since_text,),
            ).fetchall()
            model_rows = connection.execute(
                """
                SELECT brand, model, COUNT(*) AS n
                FROM market_interactions
                WHERE created_at >= ? AND model IS NOT NULL
                GROUP BY brand, model
                ORDER BY n DESC, brand ASC, model ASC
                """,
                (since_text,),
            ).fetchall()

        model_counts: dict[str, list[tuple[str, int]]] = {}
        for brand, model, count in model_rows:
            model_counts.setdefault(str(brand), []).append((str(model), int(count)))
        return LocalPopularity(
            event_count=event_count,
            brand_counts=[(str(brand), int(count)) for brand, count in brand_rows],
            model_counts=model_counts,
        )


@lru_cache(maxsize=4)
def get_local_market_activity_store(path_text: str) -> LocalMarketActivityStore:
    """Reuse one locked store per configured path."""
    return LocalMarketActivityStore(Path(path_text))
