"""Funnel evidence must never imply unique visitors or verified bookings."""
from app.services.quote_funnel_evidence import make_funnel_row
import pytest


def test_funnel_row_represents_calculations_not_people():
    row = make_funnel_row("PR1", "tarmac-driveway-restoration", 25, 5)
    assert row["matured_calculations"] == 25
    assert row["linked_submissions"] == 5
    assert row["calculation_link_percent"] == 20.0
    assert not row["small_sample"]


def test_empty_or_inconsistent_evidence_has_no_implied_rate():
    assert make_funnel_row("PR1", "block-paving-cleaning-sealing", 0, 0)["calculation_link_percent"] is None
    inconsistent = make_funnel_row("PR1", "tarmac", 2, 3)
    assert inconsistent["calculation_link_percent"] is None
    assert inconsistent["data_quality_warning"] is True
    assert make_funnel_row(None, None, 2, 1)["small_sample"] is True


@pytest.mark.asyncio
async def test_invalid_cohort_window_rejected_before_accessing_database():
    from app.services.quote_funnel_evidence import quotation_funnel_evidence
    with pytest.raises(ValueError):
        await quotation_funnel_evidence(None, days=45)
