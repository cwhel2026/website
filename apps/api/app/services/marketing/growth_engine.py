"""Alex's evidence-labelled, approval-only Meta acquisition playbook.

This is a read-only decision engine. It does not create ads, audiences, spend
money, publish, or infer that speculative creative angles will convert.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, ROUND_DOWN
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.marketing import AdPlatform, RegionalCampaign
from app.models.marketing_experiment import MarketingExperiment
from app.services.marketing.budget_controls import get_or_create_budget_policy
from app.services.marketing.capacity_engine import territory_demand_insights
from app.services.marketing.territory_exploration import territory_exploration
from app.services.marketing.profitability_full import marketing_profitability_full
from app.services.marketing.creative_brief import build_weekly_creative_brief
from app.services.marketing.competitor_research import list_competitor_findings

D = Decimal
CENT = D("0.01")

SERVICE_LABELS = {
    "tarmac-driveway-restoration": "tarmac restoration",
    "block-paving-cleaning-sealing": "block paving restoration",
}

# Campaign angles are hypotheses, not historical winners. These make demand
# visible to homeowners who may never search for the trade name of the service.
ANGLE_LIBRARY: tuple[dict[str, str], ...] = (
    {
        "id": "transformation", "framework": "Before–After–Bridge",
        "hypothesis": "A real same-location transformation increases qualified quote starts.",
        "headline": "Same driveway. A completely different appearance.",
        "copy": "Faded driveway? See what professional {service} could do in {area}. Get your free, instant estimate.",
        "creative": "Permission-cleared before/after images of the exact same driveway, matching angles and lighting.",
        "kpi": "qualified_quote_starts",
    },
    {
        "id": "alternative_to_replace", "framework": "PAS",
        "hypothesis": "Positioning restoration as an alternative to replacement increases quotation intent.",
        "headline": "Before replacing your driveway, consider restoration.",
        "copy": "A tired-looking driveway doesn't always need replacing. Explore {service} in {area} and get a personalised quote.",
        "creative": "Real video showing surface preparation and coating application, without unsupported savings claims.",
        "kpi": "qualified_quotes",
    },
    {
        "id": "kerb_appeal", "framework": "AIDA",
        "hypothesis": "Home appearance and kerb appeal outperform technical coating descriptions.",
        "headline": "Bring back your home's kerb appeal.",
        "copy": "Give the entrance to your home a fresh look with professional {service} around {area}. Check your instant price online.",
        "creative": "Wide real property entrance with permission; show the finished surface without digital exaggeration.",
        "kpi": "qualified_quotes",
    },
    {
        "id": "volume_offer", "framework": "Hook–Story–Offer",
        "hypothesis": "Transparent size-based pricing improves conversion on larger jobs.",
        "headline": "Larger driveway? Check your size-based saving.",
        "copy": "Our instant quotation calculates eligible size-based savings. Check the exact price for your {service} in {area}.",
        "creative": "A clear size-based offer using current verified quotation rules, with eligibility and no fake countdown.",
        "kpi": "qualified_quotes_50sqm_plus",
    },
    {
        "id": "local_work", "framework": "Social proof",
        "hypothesis": "Genuine local project evidence increases trust and completed bookings.",
        "headline": "Driveway restoration in {area}.",
        "copy": "See real SurfaceCoat projects and the care that goes into {service}. Get a free quote for your property in {area}.",
        "creative": "Verified recent job footage, exact locality only with customer permission; no invented testimonials.",
        "kpi": "completed_paid_jobs",
    },
)

def creative_tests(area: str, *, service_slug: str = "tarmac-driveway-restoration") -> list[dict[str, Any]]:
    """Deterministic drafts. No claims of measured results or AI-generated real projects."""
    if service_slug not in SERVICE_LABELS:
        raise ValueError("Unsupported restoration service")
    if not isinstance(area, str) or not 1 <= len(area.strip()) <= 100:
        raise ValueError("Verified service area required")
    safe_area = area.strip()
    return [
        {
            **template,
            "headline": template["headline"].format(area=safe_area),
            "copy": template["copy"].format(area=safe_area, service=SERVICE_LABELS[service_slug]),
            "territory": safe_area,
            "service_slug": service_slug,
            "placement_ideas": ["Facebook Feed", "Instagram Feed", "Instagram Reels"],
            "status": "hypothesis_only",
            "evidence": "industry framework, not a SurfaceCoat performance result",
            "cta": "Get an instant quote",
            "landing_path": "/quote",
            "needs_real_media_and_owner_approval": True,
        }
        for template in ANGLE_LIBRARY
    ]


def recommended_budget(*, weekly_cap: Decimal, daily_cap: Decimal,
                       meta_daily_cap: Decimal, capacity_daily_cap: Decimal,
                       spare_slots: int, emergency_pause: bool) -> dict[str, Any]:
    """Respect all known constraints. This is *never* an ad spend authorisation."""
    inputs = (weekly_cap, daily_cap, meta_daily_cap, capacity_daily_cap)
    if any(not x.is_finite() or x < 0 for x in inputs):
        raise ValueError("Invalid budget")
    if spare_slots < 0:
        raise ValueError("Invalid capacity")
    if emergency_pause or spare_slots == 0:
        available = D("0")
        reason = "Emergency pause or no remaining service capacity"
    else:
        # A configured zero platform/daily cap means no spend authorisation,
        # not a licence to ignore the limit.
        available = min(weekly_cap / D("7"), daily_cap, meta_daily_cap, capacity_daily_cap)
        reason = "Constrained by owner policy and working capacity"
    weekly = (available * D("7")).quantize(CENT, rounding=ROUND_DOWN)
    return {
        "suggested_daily_gbp": str(available.quantize(CENT, rounding=ROUND_DOWN)),
        "suggested_weekly_gbp": str(weekly),
        "status": "scenario_only",
        "requires_explicit_owner_campaign_approval": True,
        "reason": reason,
        "limitations": "Does not prove affordability, available reserves, Meta billing or ad account readiness",
    }


def rank_territories(territories: list[Any]) -> list[dict[str, Any]]:
    """Prefer diary-area clustering, but never pretend high demand proves conversions."""
    out = []
    for t in territories:
        appointment_count = int(t.appointments_next_14_days)
        spaces = int(t.allocated_spare_slots)
        eligible = bool(t.recommend_advertising) and spaces > 0
        out.append({
            "territory_code": t.territory_code,
            "territory_name": t.territory_name,
            "upcoming_appointments": appointment_count,
            "recent_enquiries": int(t.enquiries_next_14_days),
            "recent_quotations": int(t.quotations_next_14_days),
            "allocated_spare_slots": spaces,
            "eligible_for_test": eligible,
            "cluster_with_existing_work": appointment_count > 0,
            "priority_score": (100 if eligible else 0) + min(20, appointment_count * 6) + min(15, int(t.demand_score)),
            "reason": t.recommendation if eligible else "Capacity or owner budget rules do not support new campaigns",
            "confidence": "operational_schedule_only",
        })
    return sorted(out, key=lambda x: (x["eligible_for_test"], x["priority_score"]), reverse=True)


async def build_growth_snapshot(db: AsyncSession) -> dict:
    capacity, territories = await territory_demand_insights(db)
    policy = await get_or_create_budget_policy(db)
    ranked = rank_territories(territories)
    budget = recommended_budget(
        weekly_cap=D(str(policy.weekly_limit_gbp)),
        daily_cap=D(str(policy.daily_limit_gbp)),
        meta_daily_cap=D(str(policy.meta_daily_limit_gbp)),
        capacity_daily_cap=D(str(capacity.advertising_daily_budget_cap_gbp)),
        spare_slots=capacity.spare_slots,
        emergency_pause=bool(policy.emergency_pause_all),
    )
    focus = next((t for t in ranked if t["eligible_for_test"]), None)
    area = focus["territory_name"] if focus else None
    experiments = (await db.scalars(
        select(MarketingExperiment).order_by(MarketingExperiment.created_at.desc()).limit(10)
    )).all()
    meta_campaigns = (await db.scalars(
        select(RegionalCampaign).where(RegionalCampaign.platform == AdPlatform.META)
        .order_by(RegionalCampaign.created_at.desc()).limit(30)
    )).all()
    performance = await marketing_profitability_full(db, days=30)
    organic_learning = await build_weekly_creative_brief(db)
    verified_competitor_records = await list_competitor_findings(db, limit=6)

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": "owner_approval_only",
        "mission": "Turn otherwise unsearched driveway restoration into profitable, completed jobs",
        "focus_area": area,
        "area_evidence": "Existing diary and CRM only; not verified Meta demand or household targeting",
        "global_capacity": {"booked_slots": capacity.booked_slots, "spare_slots": capacity.spare_slots,
                            "horizon_days": capacity.horizon_days, "note": capacity.note},
        "areas": ranked,
        "territory_exploration": await territory_exploration(db),
        "budget_scenario": budget,
        "owner_controls": {
            "weekly_limit_gbp": str(policy.weekly_limit_gbp),
            "meta_daily_limit_gbp": str(policy.meta_daily_limit_gbp),
            "live_paid_spend_approved": bool(policy.live_paid_spend_approved),
            "emergency_pause_all": bool(policy.emergency_pause_all),
        },
        "creatives": creative_tests(area or "your service area") if area else [],
        "creative_frameworks_available": [t["framework"] for t in ANGLE_LIBRARY],
        "campaigns_on_file": [
            {"id": str(c.id), "name": c.name, "status": c.status.value,
             "simulation_only": c.simulation_only, "external_id_present": bool(c.external_campaign_id)}
            for c in meta_campaigns
        ],
        "organic_learning": {
            "posts_analysed": organic_learning.get("posts_analysed", 0),
            "observed_angles": organic_learning.get("angle_counts", {}),
            "boost_candidates": organic_learning.get("top_boost_candidates", [])[:3],
            "quality": "organic engagement is directional only; not a paid-creative conversion experiment",
        },
        "competitor_research": {
            "findings": verified_competitor_records,
            "quality": "records from existing permitted research sources only; ad spend and competitor profits unknown",
        },
        "experiment_history": [
            {"id": str(e.id), "name": e.name, "status": e.status.value,
             "hypothesis": e.hypothesis,
             "result_status": "unverified_variant_level_performance"}
            for e in experiments
        ],
        "funnel": {
            "attributed_profits_verified": False,
            "source": "CRM/finance; not campaign-linked actual profitability",
            "collected_revenue_paid_jobs_gbp": performance.get("collected_revenue_paid_jobs_gbp"),
            "advertising_spend_gbp": performance.get("advertising_spend_gbp"),
            "advertising_spend_unknown": performance.get("advertising_spend_unknown"),
            "marketing_roi": None,
            "customer_acquisition_cost_gbp": None,
            "warning": "Company-wide revenue cannot be attributed to Meta campaigns. Real paid job profit requires linked campaign, invoice and job-cost records.",
        },
        "strategy": {
            "targeting": "Broad eligible local service geography rather than niche tarmac interests",
            "audience": "Local homeowners who may value driveway appearance; exact targeting constrained by Meta rules and account",
            "objective": "Lead/quotation acquisition, optimising progressively for completed paid jobs after reliable CRM feedback",
            "structure": "Start with a small number of distinct creatives; no unverified winner selection",
            "testing": "Test a creative hypothesis, allow a meaningful sample, compare qualified outcomes, retain a control",
            "offer": "Area-tier volume discount only when the service and area qualify",
            "retargeting": "Only if consent, audience eligibility and sufficient volume are verified",
        },
        "guardrails": [
            "Never publish ads, activate spend, message prospects or change budgets from this endpoint",
            "All images must be genuine licensed/permission-cleared projects; label illustrations clearly",
            "Never invent reviews, performance data, scarcity, booking dates or local jobs",
            "No claims of proven campaign winners without equivalent attributable samples",
            "No retargeting, pixels or conversions events without proper consent and verified permissions",
            "Marketing reserve is a virtual allocation, not confirmation of available cash",
        ],
    }
