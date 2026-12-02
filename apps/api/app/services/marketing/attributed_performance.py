"""Conservative Meta-to-CRM funnel attribution using existing database records.

No credit is assigned if a quote was touched by multiple campaigns. Campaign
spend stored on RegionalCampaign is a lifetime counter, not period spend, so
period CAC / ROI are withheld until independently verified Meta insights exist.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.crm import Enquiry, Customer
from app.models.finance import Invoice, InvoiceStatus
from app.models.jobs import Job, JobStatus
from app.models.marketing import AdPlatform, AttributionEvent, RegionalCampaign
from app.models.quotation import Quotation, QuotationStatus

D = Decimal


def single_touch_credit(touches: list[tuple[UUID, UUID]]) -> tuple[dict[UUID, UUID], set[UUID]]:
    """One quote receives no exclusive campaign credit if multiple IDs touched it."""
    campaigns_by_quote: dict[UUID, set[UUID]] = defaultdict(set)
    for quote_id, campaign_id in touches:
        if quote_id and campaign_id:
            campaigns_by_quote[quote_id].add(campaign_id)
    unambiguous = {qid: next(iter(ids)) for qid, ids in campaigns_by_quote.items() if len(ids) == 1}
    ambiguous = {qid for qid, ids in campaigns_by_quote.items() if len(ids) > 1}
    return unambiguous, ambiguous


async def attributed_performance(db: AsyncSession, *, days: int = 30) -> dict:
    if days not in (7, 30, 90):
        raise ValueError("Window must be 7, 30 or 90 days")
    since = datetime.now(UTC) - timedelta(days=days)
    campaigns = (await db.scalars(
        select(RegionalCampaign).where(RegionalCampaign.platform == AdPlatform.META)
        .order_by(RegionalCampaign.created_at.desc()).limit(100)
    )).all()
    events = (await db.scalars(
        select(AttributionEvent)
        .where(AttributionEvent.landed_at >= since, AttributionEvent.campaign_id.isnot(None))
        .order_by(AttributionEvent.landed_at.desc()).limit(5001)
    )).all()
    truncated = len(events) > 5000
    events = events[:5000]

    enquiry_ids = {e.enquiry_id for e in events if e.enquiry_id}
    linked_enquiries = (
        (await db.scalars(select(Enquiry).join(Customer, Customer.id == Enquiry.customer_id).where(
            Enquiry.id.in_(enquiry_ids), Enquiry.is_test.is_(False), Customer.is_test.is_(False)
        ))).all() if enquiry_ids else []
    )
    enquiry_to_quote = {e.id: e.quotation_id for e in linked_enquiries if e.quotation_id}
    qualifying_enquiry_ids = {e.id for e in linked_enquiries}

    pairs: list[tuple[UUID, UUID]] = []
    lead_sets: dict[UUID, set[UUID]] = defaultdict(set)
    for e in events:
        if e.enquiry_id in qualifying_enquiry_ids:
            lead_sets[e.campaign_id].add(e.enquiry_id)
        if e.enquiry_id is not None and e.enquiry_id not in qualifying_enquiry_ids:
            # Test enquiries must never become verified campaign conversions.
            continue
        qid = e.quotation_id or enquiry_to_quote.get(e.enquiry_id)
        if qid is not None:
            pairs.append((qid, e.campaign_id))
    credit, ambiguous = single_touch_credit(pairs)

    quotes = ((await db.scalars(
        select(Quotation).join(Customer, Customer.id == Quotation.customer_id).where(
            Quotation.id.in_(set(credit) | ambiguous),
            Quotation.is_test.is_(False), Customer.is_test.is_(False)
        )
    )).all() if credit or ambiguous else [])
    quotes_by_id = {q.id: q for q in quotes}
    # Drop any missing/test quotations before generating linked results.
    verified_credit = {qid: cid for qid, cid in credit.items() if qid in quotes_by_id}
    jobs = ((await db.scalars(
        select(Job).where(Job.quotation_id.in_(verified_credit))
    )).all() if verified_credit else [])
    eligible_jobs = {
        j.id: j for j in jobs
        if j.quotation_id in verified_credit and j.status == JobStatus.COMPLETED
    }
    invoices = ((await db.scalars(
        select(Invoice).where(
            Invoice.job_id.in_(eligible_jobs),
            Invoice.status.in_((InvoiceStatus.PAID, InvoiceStatus.PART_PAID))
        )
    )).all() if eligible_jobs else [])
    collected: dict[UUID, Decimal] = defaultdict(lambda: D("0"))
    for invoice in invoices:
        if invoice.job_id in eligible_jobs:
            collected[invoice.job_id] += max(D("0"), D(str(invoice.amount_paid_gbp or 0)))

    results: list[dict] = []
    for campaign in campaigns:
        qids = [qid for qid, cid in verified_credit.items() if cid == campaign.id]
        accepted = sum(quotes_by_id[qid].status == QuotationStatus.ACCEPTED for qid in qids)
        paid_jobs = [
            job for job in eligible_jobs.values()
            if verified_credit.get(job.quotation_id) == campaign.id and collected.get(job.id, D("0")) > 0
        ]
        revenue = sum((collected[job.id] for job in paid_jobs), D("0"))
        results.append({
            "campaign_id": str(campaign.id),
            "external_campaign_id": campaign.external_campaign_id,
            "name": campaign.name,
            "status": campaign.status.value,
            "simulation_only": campaign.simulation_only,
            "verified_linked_enquiries": len(lead_sets[campaign.id]),
            "uniquely_attributed_quotes": len(qids),
            "accepted_quotes_current_status": int(accepted),
            "completed_jobs_with_recorded_payments": len(paid_jobs),
            "recorded_collected_revenue_gbp": str(revenue),
            "lifetime_recorded_spend_gbp": str(campaign.spent_gbp) if not campaign.simulation_only else None,
            "period_cost_per_lead_gbp": None,
            "period_paid_roas": None,
            "actual_net_profit_gbp": None,
            "quality": "direct_single_campaign_touch_only",
        })
    return {
        "window_days": days,
        "source": "saved_crm_quotation_job_and_invoice_records",
        "campaigns": results,
        "linked_events_examined": len(events),
        "events_truncated": truncated,
        "ambiguous_quotation_count": len(ambiguous & set(quotes_by_id)),
        "cross_channel_spend_validated": False,
        "test_customer_records_excluded": True,
        "total_recorded_revenue_gbp": str(sum((D(x["recorded_collected_revenue_gbp"]) for x in results), D("0"))),
        "warning": (
            "Attributed invoice payments are not proof of actual profit. Labour and indirect costs may be "
            "unrecorded; Meta campaign spend recorded locally is lifetime cumulative and cannot be divided "
            "by leads in this window. Multiple campaign touches are excluded from campaign credit."
        ),
    }
