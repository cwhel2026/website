"""Read-only payment recognition and reserve recommendations."""
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import select
from app.models.finance import BankTransaction, Invoice
from app.models.booking_payment import BookingDeposit
from app.services.analytics_service import issued_business_invoices

def marketing_reserve(amount, vat_charged):
    if vat_charged:
        return None  # VAT allocation requires verified payment breakdown.
    return str((Decimal(amount) * Decimal("0.05")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

async def payment_reserve_review(db):
    rows = (await db.execute(select(BankTransaction, Invoice, BookingDeposit)
        .join(Invoice, Invoice.id == BankTransaction.matched_invoice_id)
        .outerjoin(BookingDeposit, BookingDeposit.invoice_id == Invoice.id)
        .where(BankTransaction.amount_gbp > 0, BankTransaction.is_duplicate.is_(False),
            BankTransaction.is_reconciled.is_(True), BankTransaction.matched_expense_id.is_(None),
            Invoice.id.in_(issued_business_invoices()))
        .order_by(BankTransaction.transacted_at.desc(), BankTransaction.id).limit(100))).all()
    payments = []
    for txn, invoice, deposit in rows:
        payments.append({"transaction_id": str(txn.id), "invoice_number": invoice.invoice_number,
            "job_id": str(invoice.job_id) if invoice.job_id else None,
            "amount_gbp": str(txn.amount_gbp), "date": txn.transacted_at.isoformat(),
            "payment_type": "deposit_invoice" if deposit else "other_job_invoice" if invoice.job_id else "other_invoice",
            "invoice_status": invoice.status.value,
            "marketing_reserve_gbp": marketing_reserve(txn.amount_gbp, invoice.vat_charged),
            "corporation_tax_per_payment_gbp": None})
    return {"payments": payments, "limit": 100, "marketing_rate_percent": 5,
        "basis": "Reconciled non-duplicate positive bank lines linked to issued business invoices. Recommendations only; not pot balances or transfers. Other job invoices are not necessarily final balances. Tax must be assessed company-wide."}
