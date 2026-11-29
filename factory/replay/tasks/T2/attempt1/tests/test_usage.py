from datetime import datetime

from meetstats.sessions import Session
from meetstats.usage import hours_per_room


def s(room, start, end):
    return Session(room, datetime.fromisoformat(start), datetime.fromisoformat(end))


def test_returns_empty_list_without_sessions():
    # ACT
    result = hours_per_room([])
    # ASSERT
    assert result == []


def test_sums_the_hours_of_each_room():
    # ARRANGE
    sessions = [s("Lab", "2026-11-02T09:00", "2026-11-02T10:30"), s("Lab", "2026-11-02T11:00", "2026-11-02T11:30")]
    # ACT
    result = hours_per_room(sessions)
    # ASSERT
    assert result == [("Lab", 2.0)]


def test_orders_rooms_by_hours_highest_first_not_by_name():
    # ARRANGE
    sessions = [s("Atrium", "2026-11-02T09:00", "2026-11-02T10:00"), s("Zen", "2026-11-02T09:00", "2026-11-02T12:00")]
    # ACT
    result = hours_per_room(sessions)
    # ASSERT
    assert [room for room, _ in result] == ["Zen", "Atrium"]


def test_orders_rooms_with_equal_hours_by_name():
    # ARRANGE
    sessions = [s("Cedar", "2026-11-02T09:00", "2026-11-02T10:00"), s("Birch", "2026-11-02T11:00", "2026-11-02T12:00")]
    # ACT
    result = hours_per_room(sessions)
    # ASSERT
    assert [room for room, _ in result] == ["Birch", "Cedar"]
