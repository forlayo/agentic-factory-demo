"""Hours of use per room (spec 001, AC-4)."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from meetstats.sessions import Session


def hours_per_room(sessions: Iterable[Session]) -> list[tuple[str, float]]:
    """Total hours per room, most-used room first; equal totals ordered by name A to Z."""
    totals: dict[str, float] = defaultdict(float)
    for session in sessions:
        totals[session.room] += session.hours
    return sorted(totals.items(), key=lambda item: (-item[1], item[0]))
