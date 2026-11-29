from datetime import datetime

import pytest

from meetstats.sessions import Session, load_sessions

HEADER = "room,start,end\n"


def write(tmp_path, text):
    path = tmp_path / "sessions.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_loads_a_valid_row_as_a_session(tmp_path):
    # ARRANGE
    path = write(tmp_path, HEADER + "Boardroom,2026-11-02T09:00,2026-11-02T10:30\n")
    # ACT
    sessions, skipped = load_sessions(path)
    # ASSERT
    assert sessions == [Session("Boardroom", datetime(2026, 11, 2, 9, 0), datetime(2026, 11, 2, 10, 30))]
    assert skipped == 0


def test_session_hours_is_the_duration_in_hours():
    # ARRANGE
    session = Session("Lab", datetime(2026, 11, 2, 9, 0), datetime(2026, 11, 2, 10, 30))
    # ACT
    hours = session.hours
    # ASSERT
    assert hours == 1.5


def test_trims_spaces_around_room_names(tmp_path):
    # ARRANGE
    path = write(tmp_path, HEADER + "  Lab  ,2026-11-02T09:00,2026-11-02T10:00\n")
    # ACT
    sessions, _ = load_sessions(path)
    # ASSERT
    assert sessions[0].room == "Lab"


def test_ignores_extra_columns(tmp_path):
    # ARRANGE
    path = write(tmp_path, "organizer,room,start,end\nana,Lab,2026-11-02T09:00,2026-11-02T10:00\n")
    # ACT
    sessions, skipped = load_sessions(path)
    # ASSERT
    assert [s.room for s in sessions] == ["Lab"]
    assert skipped == 0


@pytest.mark.parametrize("row", [
    ",2026-11-02T09:00,2026-11-02T10:00",        # empty room
    "   ,2026-11-02T09:00,2026-11-02T10:00",     # room is only spaces
    "Lab,not-a-date,2026-11-02T10:00",           # bad start
    "Lab,2026-11-02T09:00,",                     # missing end value
    "Lab,2026-11-02T10:00,2026-11-02T09:00",     # end before start
    "Lab,2026-11-02T09:00,2026-11-02T09:00",     # zero length
])
def test_skips_and_counts_invalid_rows(tmp_path, row):
    # ARRANGE
    path = write(tmp_path, HEADER + row + "\n")
    # ACT
    sessions, skipped = load_sessions(path)
    # ASSERT
    assert sessions == []
    assert skipped == 1


def test_returns_nothing_for_a_header_only_file(tmp_path):
    # ARRANGE
    path = write(tmp_path, HEADER)
    # ACT
    sessions, skipped = load_sessions(path)
    # ASSERT
    assert (sessions, skipped) == ([], 0)


def test_names_every_missing_column_in_spec_order(tmp_path):
    # ARRANGE
    path = write(tmp_path, "start,duration\n2026-11-02T09:00,60\n")
    # ACT / ASSERT
    with pytest.raises(ValueError, match=r"^missing column\(s\): room, end$"):
        load_sessions(path)
