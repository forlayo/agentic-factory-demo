# Spec 001 — Room usage report

| | |
| --- | --- |
| Status | Approved |
| Owner | Product (human) |
| Holdout scenarios | 6, kept outside this repository |

## Why

Facilities managers export meeting sessions from their rooms as CSV. Today they paste the
export into a spreadsheet to find out which rooms are really used and when the peak is.
We want one command that answers both questions.

## User story

As a facilities manager, I run one command on a sessions export and get a short report: how
many sessions there were, how many hours each room was in use, and the busiest hour of the day.

## Scope

In scope: one CSV file in, the report on stdout, clear errors.
Out of scope: time zones (all times are local and naive), several files at once, charts,
special handling for sessions that cross midnight.

## Input

CSV, UTF-8, with a header row. Required columns: `room`, `start`, `end`. Any other column is
ignored. `start` and `end` are ISO 8601 local date-times, for example `2026-11-02T09:30`.

## Command

```
python -m meetstats report <path-to-csv>
```

## Acceptance criteria

- **AC-1 — Valid rows.** A row is a session when `room` is not empty after trimming spaces,
  `start` and `end` are valid ISO 8601 date-times, and `end` is after `start`.
  Room names are trimmed.
- **AC-2 — Invalid rows are skipped, not fatal.** Every row that is not a session is skipped
  and counted. Skipping rows never stops the report.
- **AC-3 — Session count.** The second line is `Sessions: <sessions> (skipped: <skipped rows>)`.
- **AC-4 — Hours per room.** After the line `Hours per room:` comes one line per room,
  `  <room>: <hours>` (two leading spaces), where hours is the sum of that room's session
  durations, in hours, with exactly two decimals. Rooms are ordered by hours, highest first;
  rooms with the same hours are ordered by name, A to Z. With no sessions, the only line is
  `  (none)`.
- **AC-5 — Busiest hour.** The last line is `Busiest hour: HH:00 (<n> sessions)`, where HH
  is the hour of the day (00–23) in which the most sessions **start**. Use `session` (singular)
  when n is 1. Ties go to the earliest hour. With no sessions the line is `Busiest hour: n/a`.
- **AC-6 — Errors.** Errors go to stderr and exit with code 2, without a traceback:
  - file does not exist: `error: file not found: <path exactly as given>`
  - required column missing: `error: missing column(s): <names>`, names comma-separated in
    the order room, start, end
  - wrong arguments: a usage line.
- **AC-7 — Exit code.** Exit code 0 whenever the report is printed, even if every row was
  skipped.

## Example

Input:

```
room,start,end,organizer
Boardroom,2026-11-02T09:00,2026-11-02T10:30,ana
Huddle 2,2026-11-02T09:15,2026-11-02T09:45,luis
Boardroom,2026-11-02T11:00,2026-11-02T12:00,ana
Huddle 2,2026-11-02T10:00,not-a-date,eva
```

Output (stdout, exactly):

```
Room usage report
Sessions: 3 (skipped: 1)
Hours per room:
  Boardroom: 2.50
  Huddle 2: 0.50
Busiest hour: 09:00 (2 sessions)
```

## Non-functional

Python 3.10+, standard library only. Library modules are pure; only the command-line entry
point does I/O.

## Left to the plan

Module layout, function names and internal data structures.
