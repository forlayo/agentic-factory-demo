"""Load meeting sessions from a CSV export (spec 001, AC-1, AC-2, AC-6)."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

REQUIRED_COLUMNS = ("room", "start", "end")


@dataclass(frozen=True)
class Session:
    room: str
    start: datetime
    end: datetime

    @property
    def hours(self) -> float:
        return (self.end - self.start).total_seconds() / 3600


def load_sessions(path: str | Path) -> tuple[list[Session], int]:
    """Return the valid sessions in the file and how many rows were skipped."""
    sessions: list[Session] = []
    skipped = 0
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        missing = [name for name in REQUIRED_COLUMNS if name not in columns]
        if missing:
            raise ValueError(f"missing column(s): {', '.join(missing)}")
        for row in reader:
            session = _parse_row(row)
            if session is None:
                skipped += 1
            else:
                sessions.append(session)
    return sessions, skipped


def _parse_row(row: dict[str, str | None]) -> Session | None:
    room = (row.get("room") or "").strip()
    try:
        start = datetime.fromisoformat((row.get("start") or "").strip())
        end = datetime.fromisoformat((row.get("end") or "").strip())
    except ValueError:
        return None
    if not room or end <= start:
        return None
    return Session(room, start, end)
