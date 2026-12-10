from datetime import date

import pytest

from progress_monitor.periods import Period, check_date_in_period


@pytest.mark.parametrize(
    "label,start,end",
    [
        ("Oktober 2026", date(2026, 9, 26), date(2026, 10, 25)),
        ("November 2026", date(2026, 10, 26), date(2026, 11, 25)),
        ("Desember 2026", date(2026, 11, 26), date(2026, 12, 25)),
        ("Januari 2027", date(2026, 12, 26), date(2027, 1, 25)),
    ],
)
def test_period_bounds(label, start, end):
    p = Period.parse_label(label)
    assert (p.start_date, p.end_date, p.label) == (start, end, label)


@pytest.mark.parametrize(
    "d,expected",
    [
        (date(2026, 12, 25), Period(2026, 12)),
        (date(2026, 12, 26), Period(2027, 1)),
        (date(2027, 1, 25), Period(2027, 1)),
        (date(2027, 1, 26), Period(2027, 2)),
        (date(2026, 9, 26), Period(2026, 10)),
    ],
)
def test_for_date(d, expected):
    assert Period.for_date(d) == expected


def test_next_previous_cross_year():
    assert Period(2026, 12).next() == Period(2027, 1)
    assert Period(2027, 1).previous() == Period(2026, 12)


def test_parse_sheet_name():
    assert Period.parse_label("Prog Januari 2027") == Period(2027, 1)


def test_out_of_period_warning_names_correct_period():
    msg = check_date_in_period(date(2026, 12, 26), Period(2026, 12))
    assert msg is not None and "Januari 2027" in msg
    assert check_date_in_period(date(2026, 12, 25), Period(2026, 12)) is None
