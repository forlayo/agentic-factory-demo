from datetime import datetime, timedelta

from meetstats.peak import busiest_hour
from meetstats.sessions import Session


def starting_at(hhmm):
    start = datetime.fromisoformat(f"2026-11-02T{hhmm}")
    return Session("Lab", start, start + timedelta(minutes=30))


def test_returns_none_without_sessions():
    # ACT
    result = busiest_hour([])
    # ASSERT
    assert result is None


def test_returns_the_hour_in_which_most_sessions_start():
    # ARRANGE
    sessions = [starting_at("09:10"), starting_at("09:50"), starting_at("14:00")]
    # ACT
    result = busiest_hour(sessions)
    # ASSERT
    assert result == (9, 2)


def test_counts_by_start_hour_not_by_overlap():
    # ARRANGE
    long_meeting = Session("Lab", datetime(2026, 11, 2, 8, 0), datetime(2026, 11, 2, 12, 0))
    sessions = [long_meeting, starting_at("10:00"), starting_at("10:30")]
    # ACT
    result = busiest_hour(sessions)
    # ASSERT
    assert result == (10, 2)


def test_ties_go_to_the_earliest_hour():
    # ARRANGE
    sessions = [starting_at("16:00"), starting_at("08:00")]
    # ACT
    result = busiest_hour(sessions)
    # ASSERT
    assert result == (8, 1)
