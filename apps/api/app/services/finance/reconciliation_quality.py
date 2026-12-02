"""Read-only invoice/payment data quality. Local records are not bank verification."""
from decimal import Decimal, InvalidOperation
from sqlalchemy import func, select
from app.models.finance import Invoice, InvoiceStatus, Payment
from app.models.crm import Customer


def review_invoice_payment(invoice, ledger_total=None, ledger_count=0):
    """Return evidence warnings, never infer bank or processor verification."""
    try:
        total = Decimal(str(invoice.total_inc_vat_gbp))
        reported = Decimal(str(invoice.amount_paid_gbp or 0))
        local = Decimal(str(ledger_total or 0))
        if any(not n.is_finite() for n in (total, reported, local)):
            raise InvalidOperation()
    except (InvalidOperation, ValueError, TypeError):
        return ["invalid_payment_amount"]
    status = invoice.status
    if isinstance(status, str):
        status = InvoiceStatus(status)
    warnings = []
    if total <= 0 or reported < 0 or local < 0:
        warnings.append("invalid_or_negative_balance")
    if reported > total:
        warnings.append("reported_overpayment")
    if status == InvoiceStatus.PAID and reported != total:
        warnings.append("paid_status_and_amount_disagree")
    if status == InvoiceStatus.PART_PAID and not (0 < reported < total):
        warnings.append("part_paid_status_and_amount_disagree")
    if status in (InvoiceStatus.SENT, InvoiceStatus.OVERDUE) and reported >= total and total > 0:
        warnings.append("open_status_but_fully_paid_amount")
    if ledger_count:
        if local != reported:
            warnings.append("local_payment_ledger_disagrees")
    elif reported > 0:
        warnings.append("reported_payment_without_local_event")
    return warnings


async def reconciliation_quality(db):
    """Latest 500 genuine issued invoices; known gaps remain explicitly unknown."""
    ledger = (select(
        Payment.invoice_id.label("invoice_id"),
        func.sum(Payment.amount_gbp).label("ledger_total"),
        func.count(Payment.id).label("ledger_count"),
    ).where(Payment.invoice_id.is_not(None)).group_by(Payment.invoice_id).subquery())
    rows = (await db.execute(
        select(Invoice, ledger.c.ledger_total, ledger.c.ledger_count)
        .join(Customer, Customer.id == Invoice.customer_id)
        .outerjoin(ledger, ledger.c.invoice_id == Invoice.id)
        .where(Customer.is_test.is_(False),
               Invoice.status.notin_((InvoiceStatus.DRAFT, InvoiceStatus.VOID)))
        .order_by(Invoice.created_at.desc(), Invoice.id)
        .limit(501)
    )).all()
    sampled = rows[:500]
    records = []
    issue_count = 0
    reported_collected = Decimal("0")
    for invoice, ledger_total, count in sampled:
        warnings = review_invoice_payment(invoice, ledger_total, count or 0)
        if warnings:
            issue_count += 1
        reported_collected += Decimal(str(invoice.amount_paid_gbp or 0))
        if warnings and len(records) < 50:
            records.append({
                "invoice_number": invoice.invoice_number,
                "status": invoice.status.value,
                "invoice_total_gbp": str(invoice.total_inc_vat_gbp),
                "locally_reported_paid_gbp": str(invoice.amount_paid_gbp),
                "local_payment_event_total_gbp": str(ledger_total) if count else None,
                "warnings": warnings,
            })
    return {
        "sampled_issued_invoices": len(sampled),
        "invoices_with_evidence_warnings": issue_count,
        "reported_paid_amount_sample_gbp": str(reported_collected),
        "bank_verified_paid_amount_gbp": None,
        "provider_verified_paid_amount_gbp": None,
        "truncated_at": 500 if len(rows) > 500 else None,
        "warning_records": records,
        "warning_records_truncated": issue_count > len(records),
        "basis": (
            "Owner-only review of local invoice/payment consistency, latest 500 "
            "non-test issued invoices. A missing local Payment row may be valid "
            "when an external accounting sync is authoritative. Bank and payment "
            "provider verification are unknown without separately verified "
            "matching identifiers. Do not infer bank balance, actual net profit, "
            "tax due, or GoCardless settlement from this report."
        ),
    }
