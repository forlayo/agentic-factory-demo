"""The room usage report text (spec 001, AC-3, AC-4, AC-5)."""
from __future__ import annotations

from collections.abc import Sequence

from meetstats.peak import busiest_hour
from meetstats.sessions import Session
from meetstats.usage import hours_per_room


def render_report(sessions: Sequence[Session], skipped: int) -> str:
    lines = [
        "Room usage report",
        f"Sessions: {len(sessions)} (skipped: {skipped})",
        "Hours per room:",
    ]
    # hours_per_room already applies the AC-4 ordering; the report must not re-sort it.
    lines += [f"  {room}: {hours:.2f}" for room, hours in hours_per_room(sessions)] or ["  (none)"]

    peak = busiest_hour(sessions)
    if peak is None:
        lines.append("Busiest hour: n/a")
    else:
        hour, count = peak
        noun = "session" if count == 1 else "sessions"
        lines.append(f"Busiest hour: {hour:02d}:00 ({count} {noun})")
    return "\n".join(lines) + "\n"
