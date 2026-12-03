from datetime import UTC, datetime, timedelta
from decimal import Decimal
from sqlalchemy.dialects import postgresql
from app.services.marketing.regional_outcomes import regional_query, outcome_row


def test_query_aggregates_before_joining():
    now = datetime.now(UTC)
    sql = str(regional_query(now - timedelta(days=30), now).compile(dialect=postgresql.dialect()))
    assert "regional_payments" in sql and "regional_outcomes" in sql
    assert "customers.is_test IS false" in sql
    assert "quotations.is_test IS false" in sql
    assert "enquiries.is_test IS false" in sql


def test_small_sample_and_payment_labels():
    row = outcome_row(("PR4", 5, 2, 4, 2, 1, Decimal("500.00")))
    assert row["acceptance_percent"] == 40
    assert row["small_sample"]
    assert row["recommendation"] == "exploratory_only"
    assert row["recorded_completed_job_payments_gbp"] == "500.00"
