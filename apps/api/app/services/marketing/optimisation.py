"""Read-only campaign review. Platform windows and CRM cohorts are not identical."""
from decimal import Decimal, InvalidOperation
from collections import Counter
from app.services.marketing.meta_campaign_insights import fetch_meta_campaign_insights
from app.services.marketing.attributed_performance import attributed_performance


def money(value):
    try:
        d = Decimal(str(value))
        return d if d.is_finite() and d >= 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def review_campaigns(platform, crm):
    if not platform.get("ok") or platform.get("account_currency") != "GBP" or platform.get("possibly_truncated"):
        return {"ready": False, "reason": "Complete GBP Meta insights required", "campaigns": [], "spend_changes_authorised": False}
    local = [c for c in crm.get("campaigns", []) if not c.get("simulation_only") and c.get("external_campaign_id")]
    counts = Counter(str(c["external_campaign_id"]) for c in local)
    by_id = {str(c["external_campaign_id"]): c for c in local}
    rows = []
    for p in platform.get("campaigns", []):
        cid = str(p.get("campaign_id"))
        c = by_id.get(cid) if counts[cid] == 1 else None
        spend = money(p.get("spend_account_currency"))
        clicks = p.get("clicks", 0)
        leads = c.get("verified_linked_enquiries", 0) if c else None
        if c is None or crm.get("events_truncated"):
            action = "verify_tracking"
        elif spend is None or clicks < 100:
            action = "collect_more_evidence"
        elif leads == 0:
            action = "review_tracking_offer_and_landing_page"
        elif c.get("completed_jobs_with_recorded_payments", 0) == 0:
            action = "review_booking_conversion_and_conversion_lag"
        else:
            action = "review_capacity_and_actual_margin_before_scaling"
        impressions = money(p.get("impressions"))
        click_count = money(clicks)
        cpm = (spend * 1000 / impressions).quantize(Decimal(".01")) if spend is not None and impressions else None
        cpc = (spend / click_count).quantize(Decimal(".01")) if spend is not None and click_count else None
        ctr = (click_count * 100 / impressions).quantize(Decimal(".01")) if click_count is not None and impressions else None
        rows.append({"platform_cpm_gbp": str(cpm) if cpm is not None else None,
            "platform_all_click_cpc_gbp": str(cpc) if cpc is not None else None,
            "platform_all_click_ctr_percent": str(ctr) if ctr is not None else None,
            "campaign_id": cid, "name": p.get("campaign_name"),
            "platform_spend_gbp": str(spend) if spend is not None else None,
            "platform_clicks": clicks, "platform_impressions": p.get("impressions"),
            "platform_date_start": p.get("date_start"), "platform_date_stop": p.get("date_stop"),
            "crm_linked_enquiries": leads,
            "crm_accepted_quotes": c.get("accepted_quotes_current_status") if c else None,
            "crm_paid_completed_jobs": c.get("completed_jobs_with_recorded_payments") if c else None,
            "crm_recorded_payments_gbp": c.get("recorded_collected_revenue_gbp") if c else None,
            "review_action": action, "budget_change_gbp": None})
    return {"ready": True, "campaigns": rows, "spend_changes_authorised": False,
        "basis": "Exact external campaign ID match only. Meta dates and CRM attribution cohorts differ; no period CPL, ROAS, profit or winner inferred. Click metrics include all platform clicks, not verified website visits. 100 clicks is a review heuristic, not statistical significance. No automatic customer follow-ups."}


async def marketing_optimisation(db, days=7):
    if days not in (7, 30):
        raise ValueError("Unsupported window")
    platform = await fetch_meta_campaign_insights(days=days)
    if not platform.get("ok"):
        return {"ready": False, "reason": platform.get("reason"), "campaigns": [], "spend_changes_authorised": False}
    return {"window_days": days, **review_campaigns(platform, await attributed_performance(db, days=days))}
