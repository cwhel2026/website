"""Two-stage wash-to-coating deadlines never imply confirmed booking or live weather."""
from datetime import date, timedelta
from app.services.operations.coating_risk import risk_state


def test_missing_target_is_urgent_data_gap():
    assert risk_state(None, date(2026, 12, 2)) == "missing_target"


def test_seven_day_target_overdue_even_if_appointment_booked():
    now = date(2026, 12, 2)
    assert risk_state(now - timedelta(days=1), now, booked=True) == "overdue"


def test_weather_flag_changes_label_but_not_appointment():
    now = date(2026, 12, 2)
    assert risk_state(now + timedelta(days=2), now, weather_suitable=False) == "due_soon_weather_flagged"
    assert risk_state(now + timedelta(days=2), now, weather_suitable=None) == "due_soon"


def test_future_confirmed_visit_is_distinct_from_unconfirmed():
    now = date(2026, 12, 2)
    target = now + timedelta(days=5)
    assert risk_state(target, now, booked=True) == "scheduled"
    assert risk_state(target, now, booked=False) == "within_window"
