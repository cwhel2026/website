"""Observational creative diagnostics; never automatically pause or scale ads."""
from datetime import date, timedelta
from app.services.marketing.meta_campaign_insights import fetch_meta_campaign_insights
from app.services.marketing.optimisation import money


def compare_ads(current, previous):
    if any(not x.get("ok") or x.get("possibly_truncated") or x.get("account_currency") != "GBP" for x in (current, previous)):
        return {"ready": False, "reason": "Complete GBP ad insights required"}
    old = {a["ad_id"]: a for a in previous.get("ads", [])}
    reviews = []
    for a in current.get("ads", []):
        b = old.get(a["ad_id"], {})
        state = "insufficient_comparable_evidence"
        try:
            start, end, prior_start, prior_end = [date.fromisoformat(x) for x in (a.get("date_start"), a.get("date_stop"), b.get("date_start"), b.get("date_stop"))]
            comparable = end-start == prior_end-prior_start == timedelta(days=6) and start-prior_end == timedelta(days=1)
        except (ValueError, TypeError):
            comparable = False
        ctr, old_ctr, freq, old_freq = [money(x) for x in (a.get("link_ctr_percent"), b.get("link_ctr_percent"), a.get("frequency"), b.get("frequency"))]
        if comparable and min(a.get("impressions", 0), b.get("impressions", 0)) >= 1000 and min(a.get("link_clicks") or 0, b.get("link_clicks") or 0) >= 20 and all(x is not None for x in (ctr, old_ctr, freq, old_freq)) and old_ctr > 0:
            state = "review_possible_fatigue" if ctr <= old_ctr * money("0.75") and freq > old_freq else "no_fatigue_signal_under_heuristic"
        reviews.append({"ad_id": a["ad_id"], "ad_name": a.get("ad_name"), "review": state, "current": a, "previous": b or None})
    return {"ready": True, "reviews": reviews[:30], "truncated": len(reviews)>30, "basis": "Adjacent seven-day windows; 1000 impressions and 20 link clicks per window, 25% CTR decline with rising frequency are provisional review heuristics, not statistical proof. No spend changes."}


async def creative_review():
    current = await fetch_meta_campaign_insights(days=7, level="ad")
    previous = await fetch_meta_campaign_insights(days=7, level="ad", previous_week=True)
    return compare_ads(current, previous)
