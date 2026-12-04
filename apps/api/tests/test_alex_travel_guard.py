from datetime import UTC, datetime, timedelta
from app.services.scheduling_engine import travel_guard_window


def test_travel_guard_protects_both_sides():
    start = datetime(2026, 12, 7, 10, tzinfo=UTC)
    end = start + timedelta(hours=2)
    assert travel_guard_window(start, end, 35) == (start - timedelta(minutes=35), end + timedelta(minutes=35))


def test_negative_travel_does_not_shrink_window():
    start = datetime(2026, 12, 7, 10, tzinfo=UTC)
    end = start + timedelta(hours=2)
    assert travel_guard_window(start, end, -5) == (start, end)
