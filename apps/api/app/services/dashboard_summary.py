"""Owner command centre compact read-only data, no customer PII or table dumps."""
from datetime import UTC, datetime
from sqlalchemy import func, select, or_
from app.models.crm import Customer, Enquiry
from app.models.quotation import Quotation
from app.models.finance import Invoice, InvoiceStatus
from app.models.approvals import ApprovalRequest, ApprovalStatus


async def dashboard_summary(db):
    quotes = (await db.execute(select(
        Quotation.reference, Quotation.total_inc_vat_gbp, Quotation.status, Quotation.created_at
    ).join(Customer, Quotation.customer_id == Customer.id)
     .where(Quotation.is_test.is_(False), Customer.is_test.is_(False))
     .order_by(Quotation.created_at.desc()).limit(5))).all()
    enquiries = (await db.execute(select(
        Enquiry.id, Enquiry.stage, Enquiry.created_at
    ).join(Customer, Enquiry.customer_id == Customer.id)
     .where(Enquiry.is_test.is_(False), Customer.is_test.is_(False))
     .order_by(Enquiry.created_at.desc()).limit(5))).all()
    outstanding = (await db.execute(select(
        Invoice.invoice_number, Invoice.status,
        Invoice.total_inc_vat_gbp, Invoice.amount_paid_gbp,
    ).join(Customer, Invoice.customer_id == Customer.id)
     .outerjoin(Quotation, Invoice.quotation_id == Quotation.id)
     .where(Customer.is_test.is_(False),
            or_(Invoice.quotation_id.is_(None), Quotation.is_test.is_(False)),
            Invoice.status.in_((InvoiceStatus.SENT, InvoiceStatus.PART_PAID, InvoiceStatus.OVERDUE)),
            Invoice.total_inc_vat_gbp > Invoice.amount_paid_gbp)
     .order_by(Invoice.created_at.desc()).limit(5))).all()
    approvals = (await db.execute(select(
        ApprovalRequest.id, ApprovalRequest.title
    ).where(ApprovalRequest.status == ApprovalStatus.PENDING)
     .order_by(ApprovalRequest.created_at.desc()).limit(5))).all()

    return {
        "as_of": datetime.now(UTC).isoformat(),
        "recent_quotes": [{"reference": ref, "total_inc_vat_gbp": str(total),
                           "status": status.value, "created_at": created.isoformat()}
                          for ref,total,status,created in quotes],
        "recent_enquiries": [{"id": str(ident), "stage": stage.value, "created_at": created.isoformat()}
                             for ident,stage,created in enquiries],
        "outstanding_invoices": [{"invoice_number": ref, "status": status.value,
                                  "total_inc_vat_gbp": str(total), "amount_paid_gbp": str(paid or 0)}
                                 for ref,status,total,paid in outstanding],
        "pending_approvals": [{"id": str(ident), "title": title, "status": "pending"}
                              for ident,title in approvals],
        "lists_bounded_to": 5,
        "basis": "Owner-only read-only latest 5 genuine items in each category. No full customer, quotation or invoice table is transferred. Invoice outstanding amount is locally recorded, not verified bank settlement.",
    }
