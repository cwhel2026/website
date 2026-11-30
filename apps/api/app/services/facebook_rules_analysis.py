"""Conservative rule-text assistant. Suggestions are never posting authorisations."""
import re

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
EXPLICIT_BANS = [
    r"no (?:business|commercial|promotional|advertising|advertisement|self.promotion|selling services) posts?",
    r"(?:business|commercial|promotional|advertising|advertisement) posts? (?:are )?(?:not allowed|prohibited|banned)",
    r"no (?:external )?links?",
]
DAY_TEXT = r"\b(" + "|".join(DAYS) + r")s?\b"

def rule_suggestions(text: str) -> dict:
    """Extract hints from voluntarily supplied rule text, not private Facebook data."""
    if not text or not text.strip():
        raise ValueError("Paste the group rules to analyse")
    cleaned = re.sub(r"\s+", " ", text).strip()[:12000]
    business_pattern = r"\b(?:business(?:es)?|advertis\w*|promot\w*|commercial|services?|self.promotion|traders?|page posts?|sharing|external links?|offers?|discounts?)\b"
    relevant = [part.strip() for part in re.split(r"\n+|(?<=[.!?])\s+", text) if re.search(business_pattern, part, re.I)]
    business_evidence = "\n".join(relevant)[:12000]
    # Preserve contextual frequency and approval clauses even when they omit business keywords.
    lowered = cleaned.lower()
    found_days = sorted(set(re.findall(DAY_TEXT, lowered)), key=DAYS.index)
    frequency = None
    if re.search(r"once (?:every|per) week|one post per week|weekly limit", lowered):
        frequency = 7
    if re.search(r"once (?:every|per) (?:month|30 days)|monthly limit", lowered):
        frequency = 30
    for match in re.finditer(r"(?:every|once per) (\d{1,3}) days", lowered):
        frequency = int(match.group(1))
    frequency = frequency if frequency and frequency <= 365 else None
    ban_business = bool(re.search(EXPLICIT_BANS[0] + "|" + EXPLICIT_BANS[1], lowered))
    ban_links = bool(re.search(EXPLICIT_BANS[2], lowered))
    admin = bool(re.search(r"admin (?:approval|required|must approve)|subject to admin approval", lowered))
    thread = bool(re.search(r"(?:advertising|promotion|business) thread|pinned (?:advert|promotion) post", lowered))
    return {
        "status": "unverified_suggestions",
        "requires_manual_review": True,
        "days_mentioned": found_days,
        "frequency_days_mentioned": frequency,
        "business_prohibition_mentioned": ban_business,
        "external_link_prohibition_mentioned": ban_links,
        "admin_approval_mentioned": admin,
        "advertising_thread_mentioned": thread,
        "original_rules": cleaned,
        "business_rule_evidence": business_evidence,
        "business_permission_confirmed": False,
        "warning": "Words may be negated or refer to examples; verify exact permissions, Page sharing, time windows and the original rules before approving.",
    }
