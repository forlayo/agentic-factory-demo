from meetstats.__main__ import main


def test_prints_the_report_and_exits_zero(tmp_path, capsys):
    # ARRANGE
    path = tmp_path / "s.csv"
    path.write_text("room,start,end\nLab,2026-11-02T09:00,2026-11-02T10:00\n", encoding="utf-8")
    # ACT
    code = main(["report", str(path)])
    # ASSERT
    assert code == 0
    assert capsys.readouterr().out.startswith("Room usage report\nSessions: 1 (skipped: 0)\n")


def test_exits_zero_even_if_every_row_was_skipped(tmp_path, capsys):
    # ARRANGE
    path = tmp_path / "s.csv"
    path.write_text("room,start,end\n,bad,bad\n", encoding="utf-8")
    # ACT
    code = main(["report", str(path)])
    # ASSERT
    assert code == 0
    assert "Sessions: 0 (skipped: 1)" in capsys.readouterr().out


def test_reports_a_missing_file_with_the_path_as_given(capsys):
    # ACT
    code = main(["report", "nope.csv"])
    # ASSERT
    assert code == 2
    assert capsys.readouterr().err.strip() == "error: file not found: nope.csv"


def test_reports_missing_columns(tmp_path, capsys):
    # ARRANGE
    path = tmp_path / "s.csv"
    path.write_text("room,start\nLab,2026-11-02T09:00\n", encoding="utf-8")
    # ACT
    code = main(["report", str(path)])
    # ASSERT
    assert code == 2
    assert capsys.readouterr().err.strip() == "error: missing column(s): end"


def test_prints_usage_for_wrong_arguments(capsys):
    # ACT
    code = main(["summary"])
    # ASSERT
    assert code == 2
    assert capsys.readouterr().err.startswith("usage:")
