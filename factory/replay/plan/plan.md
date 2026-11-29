# Plan 001 — Room usage report

## Modules (src/meetstats/)

| Module | Public API | Covers |
| --- | --- | --- |
| `sessions.py` | `Session(room: str, start: datetime, end: datetime)` frozen dataclass with `.hours -> float`; `load_sessions(path) -> tuple[list[Session], int]` returns sessions and skipped-row count; raises `ValueError("missing column(s): ...")` | AC-1, AC-2, AC-6 (columns) |
| `usage.py` | `hours_per_room(sessions) -> list[tuple[str, float]]`, ordered by hours desc, then name | AC-4 |
| `peak.py` | `busiest_hour(sessions) -> tuple[int, int] \| None` as (hour, count), earliest hour on ties | AC-5 |
| `report.py` | `render_report(sessions, skipped) -> str`, the exact text of the spec, ending in a newline | AC-3, AC-4, AC-5 |
| `__main__.py` | `main(argv: list[str] \| None = None) -> int`; the only module that does I/O | AC-6, AC-7 |

## Data flow

`__main__` → `load_sessions` → (`hours_per_room`, `busiest_hour`) → `render_report` → stdout

## Decisions

- Durations are computed from `datetime` differences; times are naive (spec: no time zones).
- `report.py` formats; it does not sort or count. Ordering belongs to `usage.py`, peak logic to `peak.py`.
- Errors are `ValueError` in the library and become `error: ...` + exit 2 in `__main__`.

## Parallelism

T1 first (everyone needs `Session`). T2 and T3 in parallel. T4 last.
