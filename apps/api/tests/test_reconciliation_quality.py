"""Local payment metadata is not independently verified bank settlement."""
from decimal import Decimal
from types import SimpleNamespace
from app.models.finance import InvoiceStatus
from app.services.finance.reconciliation_quality import review_invoice_payment


def invoice(status=InvoiceStatus.PAID, total="100.00", paid="100.00"):
    return SimpleNamespace(status=status, total_inc_vat_gbp=Decimal(total),
                           amount_paid_gbp=Decimal(paid))


def test_invoice_paid_without_local_payment_event_requires_review():
    assert "reported_payment_without_local_event" in review_invoice_payment(invoice())


def test_equal_local_payment_events_are_not_bank_verification():
    assert review_invoice_payment(invoice(), Decimal("100.00"), 1) == []


def test_status_and_invoice_amount_disagree():
    warnings = review_invoice_payment(invoice(total="100", paid="60"))
    assert "paid_status_and_amount_disagree" in warnings
    assert "reported_payment_without_local_event" in warnings


def test_partial_payment_requires_consistent_amount_and_status():
    assert review_invoice_payment(invoice(InvoiceStatus.PART_PAID, "100", "50"),
                                  Decimal("50"), 1) == []
    assert "part_paid_status_and_amount_disagree" in review_invoice_payment(
        invoice(InvoiceStatus.PART_PAID, "100", "100"), Decimal("100"), 1)


def test_reconciled_ledger_mismatch_and_overpayment():
    warnings = review_invoice_payment(invoice(total="100", paid="120"), Decimal("80"), 1)
    assert "reported_overpayment" in warnings
    assert "local_payment_ledger_disagrees" in warnings
