from decimal import Decimal
from app.services.ai.performance_evidence import cohort_metrics


def test_empty_cohort_has_no_conversion_rate():
    assert cohort_metrics(0, 0, None, None, 0)["acceptance_percent"] is None


def test_small_sample_and_estimated_contribution():
    row = cohort_metrics(10, 2, Decimal("1000"), Decimal("300"), 1)
    assert row["acceptance_percent"] == 20
    assert row["small_sample"]
    assert row["estimated_contribution_gbp"] == "300"
    assert not cohort_metrics(20, 5, 1000, 300, 0)["small_sample"]
