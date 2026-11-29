"""Demo seed dates: counted in court days, so no demo hearing lands on a weekend."""

from datetime import date

import pytest

from lawtion.db.seed import court_day

SUNDAY = date(2026, 11, 29)
MONDAY = date(2026, 11, 30)
FRIDAY = date(2026, 12, 4)


@pytest.mark.parametrize(
    ("today", "days", "want"),
    [
        (MONDAY, 0, MONDAY),  # court sits: today
        (MONDAY, 1, date(2026, 12, 1)),
        (SUNDAY, 0, MONDAY),  # court is out: the first hearing is Monday
        (SUNDAY, 1, date(2026, 12, 1)),
        (FRIDAY, 1, date(2026, 12, 7)),  # Friday + 1 court day is Monday
        (MONDAY, 4, FRIDAY),
        (SUNDAY, -21, date(2026, 11, 6)),  # 8 Nov is a Sunday: back to Friday 6 Nov
        (MONDAY, -21, date(2026, 11, 9)),
    ],
)
def test_court_day(today: date, days: int, want: date) -> None:
    assert court_day(today, days) == want


def test_demo_dates_never_fall_on_a_weekend() -> None:
    for offset in range(14):
        today = date.fromordinal(MONDAY.toordinal() + offset)
        for days in (-28, -21, -14, 0, 1, 2, 3, 4):
            assert court_day(today, days).weekday() < 5
