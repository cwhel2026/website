from datetime import date

import pytest

from app.services.compliance.engine import add_months


@pytest.mark.parametrize(
    ("start", "months", "expected"),
    [
        (date(2026, 11, 30), 3, date(2027, 2, 28)),
        (date(2023, 11, 30), 3, date(2024, 2, 29)),
        (date(2026, 12, 31), 3, date(2027, 3, 31)),
        (date(2026, 1, 31), 9, date(2026, 10, 31)),
    ],
)
def test_calendar_month_arithmetic(start, months, expected):
    assert add_months(start, months) == expected
