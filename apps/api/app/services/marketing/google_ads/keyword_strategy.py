"""Planning hypotheses, never automatic keyword exclusions or bids."""
from decimal import Decimal, InvalidOperation

SEED_GROUPS = {
    "paint_alternative": ["tarmac paint", "tarmac driveway paint", "professional tarmac painting", "tarmac paint application cost"],
    "restoration": ["tarmac restoration", "restore faded tarmac", "make tarmac black again"],
    "replacement_alternative": ["alternative to replacing driveway", "restore old tarmac driveway"],
    "block_paving": ["block paving cleaning and sealing", "block paving restoration"],
}


def target_cpc(contribution, retained, click_to_enquiry, enquiry_to_completed):
    try:
        c, r, l, b = (Decimal(str(x)) for x in (contribution, retained, click_to_enquiry, enquiry_to_completed))
        if not all(x.is_finite() for x in (c, r, l, b)) or min(c, r) < 0 or not (0 <= l <= 1 and 0 <= b <= 1):
            return None
        return str((max(Decimal(0), c-r)*l*b).quantize(Decimal(".01")))
    except (InvalidOperation, ValueError, TypeError):
        return None


def classify_intent(term: str) -> dict:
    """Transparent initial hypotheses, not a trained conversion predictor."""
    import re
    text = " ".join(re.findall(r"[a-z0-9]+", term.lower()))
    if not text:
        return {"intent": "unknown", "action": "manual_review"}
    if re.search(r"\b(jobs|vacancies|salary|apprenticeship|wholesale|trade supplier|pressure washer hire)\b", text):
        return {"intent": "likely_non_customer", "action": "review_negative_candidate"}
    if re.search(r"\b(professional|service|company|contractor|application cost|quote|quotation)\b", text):
        return {"intent": "service_seeking", "action": "review_core_keyword"}
    if re.search(r"\b(paint|sealer|rejuvenator|restorer|diy|how to)\b", text):
        return {"intent": "product_or_diy", "action": "separate_conversion_experiment"}
    if re.search(r"\b(restoration|restore|recolouring|resealing|cleaning and sealing|resurface|resurfacing)\b", text):
        return {"intent": "restoration_interest", "action": "review_service_fit"}
    return {"intent": "ambiguous", "action": "manual_review"}


async def discover_keywords(group: str, geo_ids: list[str]) -> dict:
    from app.services.marketing.google_ads.google_ads_service import GoogleAdsClient
    if group not in SEED_GROUPS:
        return {"ok": False, "reason": "Unknown seed group"}
    result = await GoogleAdsClient().keyword_ideas(seeds=SEED_GROUPS[group], geo_ids=geo_ids)
    if not result.ok:
        return {"ok": False, "reason": result.message, "dry_run": result.dry_run}
    ideas = []
    for row in result.payload.get("ideas", []):
        if not isinstance(row, dict) or not isinstance(row.get("text"), str):
            continue
        ideas.append({"keyword": row["text"], **classify_intent(row["text"]),
                      "historical_metrics": row.get("keywordIdeaMetrics")})
    return {"ok": True, "group": group, "geo_ids": geo_ids, "ideas": ideas,
            "possibly_truncated": result.payload.get("possibly_truncated"),
            "basis": "Historical Google estimates and rule-based intent hypotheses. Bid ranges in account currency. No keyword or spend changes."}
