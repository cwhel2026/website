"""Read-only cohort metrics; never infer causality or actual profit."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from sqlalchemy import select, func, case
from app.models.quotation import Quotation, QuotationStatus
from app.models.crm import Customer, CustomerProperty
from app.models.service import Service


def cohort_metrics(count, accepted, revenue, contribution, review):
    return {"saved_quotes": count, "currently_accepted": accepted,
            "acceptance_percent": round(100 * accepted / count, 1) if count else None,
            "quoted_value_ex_vat_gbp": str(revenue or Decimal("0")),
            "estimated_contribution_gbp": str(contribution or Decimal("0")),
            "requires_review": review, "small_sample": count < 20}


async def performance_evidence(db, days=30):
    if days not in (7, 30, 90):
        raise ValueError("Unsupported evidence window")
    now = datetime.now(UTC)
    async def cohort(start, end):
        district = func.coalesce(func.regexp_replace(func.upper(func.replace(CustomerProperty.postcode, " ", "")), r"[0-9][A-Z]{2}$", ""), "unknown")
        service = func.coalesce(Service.slug, "unknown")
        rows = (await db.execute(select(
            district, service, func.count(Quotation.id),
            func.sum(case((Quotation.status == QuotationStatus.ACCEPTED, 1), else_=0)),
            func.sum(Quotation.total_inc_vat_gbp - Quotation.vat_gbp),
            func.sum(Quotation.estimated_contribution_gbp),
            func.sum(case((Quotation.requires_approval.is_(True), 1), else_=0)),
        ).join(Customer, Customer.id == Quotation.customer_id)
         .outerjoin(CustomerProperty, CustomerProperty.id == Quotation.property_id)
         .outerjoin(Service, Service.id == Quotation.service_id)
         .where(Quotation.is_test.is_(False), Customer.is_test.is_(False),
                Quotation.created_at >= start, Quotation.created_at < end)
         .group_by(district, service).order_by(func.count(Quotation.id).desc(), district, service).limit(31))).all()
        return {"start": start.isoformat(), "end": end.isoformat(),
                "truncated": len(rows) > 30,
                "groups": [{"district": d, "service": s, **cohort_metrics(n,a,v,p,r)}
                           for d,s,n,a,v,p,r in rows[:30]]}
    boundary = now - timedelta(days=days)
    return {"current": await cohort(boundary, now),
            "previous": await cohort(boundary - timedelta(days=days), boundary),
            "basis": "Saved non-test quotation creation cohorts, current status only. Not unique visitors, paid bookings, cash or actual profit. Older cohorts have longer to convert. No causal attribution to pricing or marketing changes. Small samples are exploratory only."}


async def anonymous_activity(db, days=30):
    """Notification-backed activity counts, independent of delivery success."""
    from app.models.notifications import NotificationOutbox
    from sqlalchemy import cast, Text
    from sqlalchemy.dialects.postgresql import JSONB
    if days not in (7, 30, 90):
        raise ValueError("Unsupported evidence window")
    now = datetime.now(UTC)
    event = cast(NotificationOutbox.payload_json, JSONB)["pricing_event"]
    district = event["postcode_district"].astext
    service = event["service"].astext
    async def window(start, end):
        rows = (await db.execute(select(district, service, func.count(NotificationOutbox.id))
            .where(NotificationOutbox.category == "anonymous_pricing",
                   NotificationOutbox.channel == "telegram",
                   NotificationOutbox.created_at >= start,
                   NotificationOutbox.created_at < end,
                   district.is_not(None), service.is_not(None))
            .group_by(district, service)
            .order_by(func.count(NotificationOutbox.id).desc(), district, service)
            .limit(31))).all()
        return {"start": start.isoformat(), "end": end.isoformat(),
                "truncated": len(rows) > 30,
                "groups": [{"district": d, "service": s, "calculation_events": n}
                           for d,s,n in rows[:30]]}
    boundary = now - timedelta(days=days)
    return {"current": await window(boundary, now),
            "previous": await window(boundary - timedelta(days=days), boundary),
            "basis": "Recorded anonymous calculation events, deduplicated by identical inputs within ten-minute buckets. May include owner tests and repeated visitors. Not linked to saved quotes; no visitor conversion or abandonment rate can be inferred."}
