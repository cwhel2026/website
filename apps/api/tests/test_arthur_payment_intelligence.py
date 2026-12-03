from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.services.finance.payment_intelligence import assess_payment, reference_matches


def invoice(number):
    return SimpleNamespace(
        id=number, invoice_number=number, job_id="job-" + number,
        issue_date=date(2026, 1, 1), total_inc_vat_gbp=Decimal("800"),
        amount_paid_gbp=Decimal("0"),
    )


def transaction(description):
    return SimpleNamespace(
        amount_gbp=Decimal("800"), description=description,
        is_duplicate=False, is_reconciled=False, matched_invoice_id=None,
        transacted_at=date(2026, 2, 1),
    )


def test_equal_amounts_are_not_confirmed():
    result = assess_payment(transaction("customer transfer"), [invoice("SC-001"), invoice("SC-002")])
    assert result["status"] == "review_required"
    assert result["candidate_count"] == 2


def test_reference_suggests_job():
    result = assess_payment(transaction("Payment SC-002"), [invoice("SC-001"), invoice("SC-002")])
    assert result["status"] == "reference_candidate"
    assert result["candidates"][0]["job_id"] == "job-SC-002"


def test_reference_boundary():
    assert not reference_matches("SC-0012", "SC-001")


def test_existing_match_excluded():
    txn = transaction("SC-001")
    txn.matched_invoice_id = "existing"
    assert assess_payment(txn, [invoice("SC-001")])["status"] == "already_recorded"
