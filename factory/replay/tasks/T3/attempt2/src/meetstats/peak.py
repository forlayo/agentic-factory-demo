"""Busiest hour of the day (spec 001, AC-5)."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from meetstats.sessions import Session


def busiest_hour(sessions: Iterable[Session]) -> tuple[int, int] | None:
    """(hour, count) for the hour of the day in which most sessions start, or None.

    Ties go to the earliest hour (AC-5).
    """
    counts = Counter(session.start.hour for session in sessions)
    if not counts:
        return None
    hour = min(counts, key=lambda h: (-counts[h], h))
    return hour, counts[hour]
