"""SQLite persistence for briefings and project continuity.

Deliberately raw sqlite3 rather than an ORM: the schema is small and stable,
and this keeps the dependency footprint (and startup time) low for a service
that mostly just needs "remember what I told you yesterday."

Two things are persisted:
  * briefings — one full Briefing per day, so /briefing/today can be served
    from cache instead of re-running the agent on every request.
  * project_carry_over — the "continue X tomorrow" items the agent produces,
    so the *next* morning's prompt can say "yesterday you were partway
    through X" instead of starting from a blank slate.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date as Date
from pathlib import Path

from daybreak.agent.schemas import Briefing, ProjectCarryOver
from daybreak.config import get_settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS briefings (
    date TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS project_carry_over (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_date TEXT NOT NULL,
    project_name TEXT NOT NULL,
    next_step TEXT NOT NULL,
    due_context TEXT,
    resolved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


@contextmanager
def _connect():
    settings = get_settings()
    db_path: Path = settings.db_file
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(_SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


class BriefingStore:
    def save(self, briefing: Briefing) -> None:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO briefings (date, payload) VALUES (?, ?) "
                "ON CONFLICT(date) DO UPDATE SET payload = excluded.payload",
                (briefing.date.isoformat(), briefing.model_dump_json()),
            )

    def get(self, for_date: Date) -> Briefing | None:
        with _connect() as conn:
            row = conn.execute(
                "SELECT payload FROM briefings WHERE date = ?", (for_date.isoformat(),)
            ).fetchone()
        return Briefing.model_validate_json(row["payload"]) if row else None


class ProjectCarryOverStore:
    def save_all(self, source_date: Date, items: list[ProjectCarryOver]) -> None:
        if not items:
            return
        with _connect() as conn:
            conn.executemany(
                "INSERT INTO project_carry_over (source_date, project_name, next_step, due_context) "
                "VALUES (?, ?, ?, ?)",
                [
                    (source_date.isoformat(), item.project_name, item.next_step, item.due_context)
                    for item in items
                ],
            )

    def get_open(self, limit: int = 10) -> list[ProjectCarryOver]:
        """Most recent unresolved carry-over items, one per project (latest wins)."""
        with _connect() as conn:
            rows = conn.execute(
                "SELECT project_name, next_step, due_context FROM project_carry_over "
                "WHERE resolved = 0 ORDER BY created_at DESC"
            ).fetchall()
        seen: dict[str, ProjectCarryOver] = {}
        for row in rows:
            if row["project_name"] not in seen:
                seen[row["project_name"]] = ProjectCarryOver(
                    project_name=row["project_name"],
                    next_step=row["next_step"],
                    due_context=row["due_context"],
                )
            if len(seen) >= limit:
                break
        return list(seen.values())

    def resolve_all(self) -> None:
        """Mark all open carry-over items resolved (called once the new day's items are saved)."""
        with _connect() as conn:
            conn.execute("UPDATE project_carry_over SET resolved = 1 WHERE resolved = 0")
