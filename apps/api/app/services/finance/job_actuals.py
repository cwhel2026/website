"""Partial actuals, not realised profit. Gross recorded costs retain VAT conservatively."""
from decimal import Decimal
from sqlalchemy import select, func, or_, and_
from app.models.crm import Customer
from app.models.finance import Expense, Invoice, InvoiceStatus
from app.models.jobs import Job, JobStatus
from app.models.quotation import Quotation
from app.models.territory import Territory

D = Decimal


def actuals_row(reference, territory, quoted, contribution, invoiced, paid, categories):
    costs = {str(getattr(k, "value", k)): D(str(v)) for k, v in categories.items()}
    total = sum(costs.values(), D("0")) if costs else None
    estimated = quoted - contribution if quoted is not None and contribution is not None else None
    return {"job_reference": reference, "territory": territory,
        "quoted_net_gbp": quoted, "estimated_contribution_gbp": contribution,
        "estimated_cost_gbp": estimated, "invoiced_net_gbp": invoiced,
        "recorded_invoice_payments_gbp": paid, "recorded_gross_costs_gbp": total,
        "cost_categories_gbp": costs,
        "partial_net_revenue_less_gross_costs_gbp": invoiced - total if invoiced is not None and total is not None else None,
        "missing_cost_categories": [k for k in ("materials", "fuel") if k not in costs],
        "cost_completeness_verified": False, "labour_and_overheads_verified": False,
        "realised_profit_gbp": None}


async def completed_job_actuals(db, limit=30):
    if not 1 <= limit <= 100:
        raise ValueError("Limit must be 1–100")
    rows = (await db.execute(select(Job, Quotation, Territory)
        .join(Customer, Customer.id == Job.customer_id)
        .outerjoin(Quotation, Quotation.id == Job.quotation_id)
        .outerjoin(Territory, Territory.id == Job.territory_id)
        .where(Job.status == JobStatus.COMPLETED, Customer.is_test.is_(False),
            or_(Job.quotation_id.is_(None), and_(Quotation.is_test.is_(False), Quotation.customer_id == Job.customer_id)))
        .order_by(Job.updated_at.desc(), Job.id).limit(limit + 1))).all()
    ids = [j.id for j, _, _ in rows[:limit]]
    if not ids:
        return {"jobs": [], "truncated": False, "basis": "No eligible completed jobs recorded."}
    invoices = (await db.execute(select(Invoice.job_id, func.sum(Invoice.subtotal_ex_vat_gbp),
        func.sum(Invoice.amount_paid_gbp)).join(Job, and_(Job.id == Invoice.job_id, Job.customer_id == Invoice.customer_id))
        .where(Invoice.job_id.in_(ids), Invoice.status.notin_((InvoiceStatus.DRAFT, InvoiceStatus.VOID)))
        .group_by(Invoice.job_id))).all()
    invoice_map = {jid: (net, paid) for jid, net, paid in invoices}
    expenses = (await db.execute(select(Expense.job_id, Expense.category, func.sum(Expense.amount_gbp))
        .where(Expense.job_id.in_(ids)).group_by(Expense.job_id, Expense.category))).all()
    expense_map = {}
    for jid, category, value in expenses:
        expense_map.setdefault(jid, {})[category] = value
    return {"jobs": [actuals_row(j.reference, t.code if t else None,
        q.subtotal_ex_vat_gbp if q else None, q.estimated_contribution_gbp if q else None,
        *invoice_map.get(j.id, (None, None)), expense_map.get(j.id, {})) for j, q, t in rows[:limit]],
        "truncated": len(rows) > limit,
        "basis": "Latest updated completed jobs, not a completion-date cohort. Invoice payments are recorded, not bank reconciled. Gross linked expenses may include VAT or stock purchases, not necessarily consumed materials. Labour, overheads and acquisition costs are not verified. No realised profit or pricing changes inferred."}
