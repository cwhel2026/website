from datetime import UTC, datetime, timedelta
from app.services.ai.customer_actions import sales_priority


def test_priority():
    now = datetime.now(UTC)
    assert sales_priority(now - timedelta(hours=1), "estimate_requested", now) == "overdue"
    assert sales_priority(None, "ready_to_book", now) == "booking_interest"
    assert sales_priority(now + timedelta(days=1), "callback_requested", now) == "callback"
    assert sales_priority(None, "estimate_requested", now) == "standard"
