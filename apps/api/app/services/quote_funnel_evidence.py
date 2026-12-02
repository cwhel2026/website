"""Privacy-conscious first-party quotation funnel evidence.

A journey token represents a *calculation*, not a person. Issuance may contain
test calculations and repeated estimates. Do not claim a visitor conversion
rate, abandoned customers, or attributable advertising sales.
"""
from datetime import UTC, datetime, timedelta
from sqlalchemy import and_, cast, func, select, distinct
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import aliased

from app.models.audit import AuditEvent
from app.services.quote_journey import ISSUED, LINKED


def make_funnel_row(district, service, calculations, linked):
    issued = int(calculations or 0)
    saves = int(linked or 0)
    valid = issued > 0 and 0 <= saves <= issued
    return {
        "postcode_district": district or "unknown",
        "service": service or "unknown",
        "matured_calculations": issued,
        "linked_submissions": saves,
        "calculation_link_percent": round(100 * saves / issued, 1) if valid else None,
        "small_sample": issued < 20,
        "data_quality_warning": saves > issued,
    }


async def quotation_funnel_evidence(db, *, days=30):
    """Count *matured* token issuance cohorts and their known saved-quote links.

    The final 24h is excluded from denominators so issued tokens have had their
    full linking window. Counts are by calculation timestamp, not submit time.
    """
    if days not in (7, 30, 90):
        raise ValueError("days must be 7, 30 or 90")
    now = datetime.now(UTC)
    mature_before = now - timedelta(hours=24)
    issued = aliased(AuditEvent)
    linked = aliased(AuditEvent)
    issued_data = cast(issued.detail_json, JSONB)
    district = issued_data["district"].astext
    service = issued_data["service"].astext

    async def cohort(start, end):
        rows = (await db.execute(
            select(
                district, service,
                func.count(distinct(issued.entity_id)),
                func.count(distinct(linked.entity_id)),
            )
            .select_from(issued)
            .outerjoin(linked, and_(
                linked.action == LINKED,
                linked.actor_type == "system",
                linked.entity_id == issued.entity_id,
                linked.created_at >= issued.created_at,
            ))
            .where(
                issued.action == ISSUED,
                issued.actor_type == "system",
                issued.created_at >= start,
                issued.created_at < end,
                issued.created_at < mature_before,
            )
            .group_by(district, service)
            .order_by(func.count(distinct(issued.entity_id)).desc(), district, service)
            .limit(31)
        )).all()
        return {
            "from": start.isoformat(),
            "to": end.isoformat(),
            "groups": [make_funnel_row(*r) for r in rows[:30]],
            "truncated": len(rows) > 30,
        }
    start = now - timedelta(days=days)
    previous = start - timedelta(days=days)
    return {
        "period_days": days,
        "matured_before": mature_before.isoformat(),
        "current": await cohort(start, now),
        "previous": await cohort(previous, start),
        "basis": (
            "First-party price-calculation tokens, grouped by issue time and UK "
            "postcode district/service. The last 24h is excluded from completed "
            "cohorts. Linked submissions are distinct tokens matched to a saved "
            "quotation at the time of submission. These are not unique visitors, "
            "advertising conversions, confirmed jobs or sales. Tests, repeated "
            "calculations, deleted quotations and later changes of intention "
            "may affect results; do not label unlinked calculations as lost leads."
        ),
    }
