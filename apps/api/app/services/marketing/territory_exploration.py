"""Read-only exploration queue. Recorded campaign activity is not proof of demand."""
from sqlalchemy import select, func
from app.models.marketing import RegionalCampaign, AdPlatform
from app.models.territory import Territory
from app.services.marketing.capacity_engine import territory_demand_insights


def exploration_order(rows):
    return sorted(rows, key=lambda r: (r["recorded_paid_campaigns"] > 0, r["last_campaign_created_at"] or "", -r["upcoming_appointments"], r["territory_code"]))


async def territory_exploration(db):
    capacity, insights = await territory_demand_insights(db)
    active = (await db.scalars(select(Territory).where(Territory.is_active.is_(True)))).all()
    history = (await db.execute(
        select(RegionalCampaign.territory_id, func.count(), func.max(RegionalCampaign.created_at))
        .where(RegionalCampaign.platform == AdPlatform.META,
               RegionalCampaign.simulation_only.is_(False),
               RegionalCampaign.external_campaign_id.isnot(None),
               RegionalCampaign.spent_gbp > 0)
        .group_by(RegionalCampaign.territory_id)
    )).all()
    by_id = {str(t): (n, last) for t, n, last in history}
    cap = {str(t.territory_id): t for t in insights}
    rows = []
    for t in active:
        n, last = by_id.get(str(t.id), (0, None))
        c = cap.get(str(t.id))
        rows.append({
            "territory_code": t.code, "territory_name": t.name,
            "recorded_paid_campaigns": n,
            "last_campaign_created_at": last.isoformat() if last else None,
            "upcoming_appointments": c.appointments_next_14_days if c else 0,
            "classification": "previously_recorded_paid_activity" if n else "no_recorded_paid_activity",
        })
    ranked = exploration_order(rows)
    return {"territories": ranked, "total": len(ranked),
            "exploration_candidate": ranked[0] if ranked and capacity.recommend_advertising else None,
            "capacity_allows_review": capacity.recommend_advertising,
            "spend_authorised": False,
            "basis": "All active configured territories; prioritises no recorded paid activity, then oldest campaign creation. Local spend history may be incomplete; creation is not last delivery. Capacity is a coarse estimate. Verify service coverage, live Meta history, budget and route economics before launch."}
