from datetime import datetime

from meetstats.report import render_report
from meetstats.sessions import Session


def s(room, start, end):
    return Session(room, datetime.fromisoformat(start), datetime.fromisoformat(end))


def test_renders_the_spec_example_exactly():
    # ARRANGE
    sessions = [
        s("Boardroom", "2026-11-02T09:00", "2026-11-02T10:30"),
        s("Huddle 2", "2026-11-02T09:15", "2026-11-02T09:45"),
        s("Boardroom", "2026-11-02T11:00", "2026-11-02T12:00"),
    ]
    # ACT
    text = render_report(sessions, skipped=1)
    # ASSERT
    assert text == (
        "Room usage report\n"
        "Sessions: 3 (skipped: 1)\n"
        "Hours per room:\n"
        "  Boardroom: 2.50\n"
        "  Huddle 2: 0.50\n"
        "Busiest hour: 09:00 (2 sessions)\n"
    )


def test_renders_an_empty_report_without_sessions():
    # ACT
    text = render_report([], skipped=0)
    # ASSERT
    assert text.splitlines()[-2:] == ["  (none)", "Busiest hour: n/a"]


def test_uses_singular_session_when_the_peak_has_one():
    # ARRANGE
    sessions = [s("Lab", "2026-11-02T08:00", "2026-11-02T08:30")]
    # ACT
    text = render_report(sessions, skipped=0)
    # ASSERT
    assert text.splitlines()[-1] == "Busiest hour: 08:00 (1 session)"


def test_formats_hours_with_two_decimals():
    # ARRANGE
    sessions = [s("Lab", "2026-11-02T08:00", "2026-11-02T08:20")]
    # ACT
    text = render_report(sessions, skipped=0)
    # ASSERT
    assert "  Lab: 0.33\n" in text


def test_lists_the_most_used_room_first_even_when_its_name_sorts_last():
    # ARRANGE  (regression: FIX1, the report re-sorted rooms by name, breaking AC-4)
    sessions = [
        s("Atrium", "2026-11-02T09:00", "2026-11-02T10:00"),
        s("Zen", "2026-11-02T09:00", "2026-11-02T12:00"),
    ]
    # ACT
    text = render_report(sessions, skipped=0)
    # ASSERT
    assert text.splitlines()[3:5] == ["  Zen: 3.00", "  Atrium: 1.00"]
