"""Regional quote cohorts with independently aggregated downstream outcomes."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from sqlalchemy import select, func, case, and_
from app.models.crm import Customer, CustomerProperty, Enquiry
from app.models.quotation import Quotation, QuotationStatus
from app.models.jobs import Job, JobStatus
from app.models.finance import Invoice, InvoiceStatus


def regional_query(start, end):
    district = func.coalesce(func.nullif(func.regexp_replace(
        func.upper(func.replace(CustomerProperty.postcode, " ", "")), r"[0-9][A-Z]{2}$", ""), ""), "unknown")
    quotes = (select(Quotation.id.label("qid"), Quotation.customer_id.label("cid"),
        district.label("district"), Quotation.status.label("status"))
        .join(Customer, Customer.id == Quotation.customer_id)
        .outerjoin(CustomerProperty, and_(CustomerProperty.id == Quotation.property_id,
            CustomerProperty.customer_id == Quotation.customer_id))
        .where(Quotation.is_test.is_(False), Customer.is_test.is_(False),
            Quotation.created_at >= start, Quotation.created_at < end)).cte("regional_quotes")
    enquiries = (select(quotes.c.qid, func.count(Enquiry.id).label("n"))
        .join(Enquiry, and_(Enquiry.quotation_id == quotes.c.qid, Enquiry.customer_id == quotes.c.cid))
        .where(Enquiry.is_test.is_(False)).group_by(quotes.c.qid)).cte("regional_enquiries")
    jobs = (select(quotes.c.qid, Job.id.label("jid"), Job.status.label("status"), Job.customer_id.label("cid"))
        .join(Job, and_(Job.quotation_id == quotes.c.qid, Job.customer_id == quotes.c.cid))
        .where(Job.status != JobStatus.CANCELLED)).cte("regional_jobs")
    payments = (select(jobs.c.jid, func.sum(Invoice.amount_paid_gbp).label("paid"))
        .join(Invoice, and_(Invoice.job_id == jobs.c.jid, Invoice.customer_id == jobs.c.cid))
        .where(Invoice.status.in_((InvoiceStatus.PAID, InvoiceStatus.PART_PAID)))
        .group_by(jobs.c.jid)).cte("regional_payments")
    outcomes = (select(jobs.c.qid, func.count(jobs.c.jid).label("jobs"),
        func.sum(case((jobs.c.status == JobStatus.COMPLETED, 1), else_=0)).label("completed"),
        func.sum(case((jobs.c.status == JobStatus.COMPLETED, func.coalesce(payments.c.paid, 0)), else_=0)).label("paid"))
        .outerjoin(payments, payments.c.jid == jobs.c.jid).group_by(jobs.c.qid)).cte("regional_outcomes")
    return (select(quotes.c.district, func.count(quotes.c.qid),
        func.sum(case((quotes.c.status == QuotationStatus.ACCEPTED, 1), else_=0)),
        func.coalesce(func.sum(enquiries.c.n), 0), func.coalesce(func.sum(outcomes.c.jobs), 0),
        func.coalesce(func.sum(outcomes.c.completed), 0), func.coalesce(func.sum(outcomes.c.paid), 0))
        .outerjoin(enquiries, enquiries.c.qid == quotes.c.qid)
        .outerjoin(outcomes, outcomes.c.qid == quotes.c.qid)
        .group_by(quotes.c.district).order_by(func.count(quotes.c.qid).desc(), quotes.c.district).limit(51))


def outcome_row(row):
    district, quotes, accepted, enquiries, jobs, completed, paid = row
    return {"district": district, "quotes": quotes, "accepted_quotes": accepted,
        "linked_enquiries": enquiries, "noncancelled_job_records": jobs,
        "completed_jobs": completed, "recorded_completed_job_payments_gbp": str(paid or Decimal("0")),
        "acceptance_percent": round(100 * accepted / quotes, 1) if quotes else None,
        "small_sample": quotes < 20,
        "recommendation": "exploratory_only" if quotes < 20 else "review_capacity_and_verified_ad_spend"}


async def regional_outcomes(db, days=30):
    if days not in (7, 30, 90):
        raise ValueError("Unsupported window")
    now = datetime.now(UTC)
    rows = (await db.execute(regional_query(now - timedelta(days=days), now))).all()
    return {"window_days": days, "groups": [outcome_row(r) for r in rows[:50]],
        "truncated": len(rows) > 50,
        "basis": "Non-test quote creation cohort; linked enquiries only; current job and invoice states, not period cash flow. Job records are not confirmed appointments. Recorded payments are not profit or ad attribution. No automatic spend."}
