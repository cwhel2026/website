"""Read-only payment candidates. Never posts or marks invoices paid."""
import re
from decimal import Decimal

from sqlalchemy import select

from app.models.crm import Customer
from app.models.finance import BankTransaction, Invoice, InvoiceStatus


def reference_matches(description: str, reference: str) -> bool:
    if not reference or len(reference.strip()) < 4:
        return False
    return bool(re.search(
        r"(?<![A-Za-z0-9])" + re.escape(reference.strip()) + r"(?![A-Za-z0-9])",
        description, re.IGNORECASE,
    ))


def assess_payment(transaction, invoices):
    if transaction.amount_gbp <= 0 or transaction.is_duplicate:
        return {"status": "excluded", "candidates": []}
    if transaction.matched_invoice_id or transaction.is_reconciled:
        return {"status": "already_recorded", "candidates": []}
    candidates = []
    for invoice in invoices:
        if invoice.issue_date > transaction.transacted_at:
            continue
        outstanding = invoice.total_inc_vat_gbp - (invoice.amount_paid_gbp or Decimal("0"))
        if outstanding <= 0:
            continue
        reference = reference_matches(transaction.description, invoice.invoice_number)
        exact = outstanding == transaction.amount_gbp
        if not reference and not exact:
            continue
        candidates.append({
            "invoice_id": str(invoice.id),
            "invoice_number": invoice.invoice_number,
            "job_id": str(invoice.job_id) if invoice.job_id else None,
            "outstanding_gbp": str(outstanding),
            "reference_match": reference,
            "exact_balance_match": exact,
            "overpayment": transaction.amount_gbp > outstanding,
        })
    candidates.sort(key=lambda row: (
        not row["reference_match"], not row["exact_balance_match"], row["invoice_number"]
    ))
    strong = [row for row in candidates if row["reference_match"]]
    status = "unmatched"
    if candidates:
        status = "review_required"
    if len(strong) == 1 and not strong[0]["overpayment"]:
        status = "reference_candidate"
    return {"status": status, "candidates": candidates[:10], "candidate_count": len(candidates)}


async def payment_review(db):
    transactions = (await db.scalars(
        select(BankTransaction).where(
            BankTransaction.amount_gbp > 0,
            BankTransaction.is_duplicate.is_(False),
            BankTransaction.is_reconciled.is_(False),
            BankTransaction.matched_invoice_id.is_(None),
        ).order_by(BankTransaction.transacted_at.desc(), BankTransaction.id).limit(101)
    )).all()
    invoices = (await db.scalars(
        select(Invoice).join(Customer, Customer.id == Invoice.customer_id).where(
            Customer.is_test.is_(False),
            Invoice.status.in_([InvoiceStatus.SENT, InvoiceStatus.PART_PAID, InvoiceStatus.OVERDUE]),
        ).order_by(Invoice.issue_date.desc(), Invoice.id).limit(1001)
    )).all()
    return {
        "basis": "Local imported records only; suggestions require review. No ledger writes.",
        "transactions_truncated": len(transactions) > 100,
        "invoices_truncated": len(invoices) > 1000,
        "records": [
            {
                "transaction_id": str(txn.id),
                "amount_gbp": str(txn.amount_gbp),
                "date": txn.transacted_at.isoformat(),
                **assess_payment(txn, invoices[:1000]),
            }
            for txn in transactions[:100]
        ],
    }
