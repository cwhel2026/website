"""Public, unauthenticated rules research; never grants posting permission."""
import re
from html.parser import HTMLParser
from datetime import UTC, datetime, timedelta
import httpx
from sqlalchemy import select
from app.models.facebook_groups import FacebookGroup, FacebookGroupRuleHistory
from app.services.facebook_group_discovery import group_url
from app.services.facebook_rules_analysis import rule_suggestions

class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.hidden += 1
    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}:
            self.hidden = max(0, self.hidden - 1)
    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip())

async def research_public_rules(db, limit=10):
    groups = (await db.scalars(select(FacebookGroup).where(
        FacebookGroup.status.in_(("needs_verification", "ready_to_post", "day_specific", "conditional")),
        (FacebookGroup.last_activity_check.is_(None) | (FacebookGroup.last_activity_check < (datetime.now(UTC)-timedelta(days=30)).date()))
    ).order_by(FacebookGroup.created_at).limit(limit))).all()
    found = 0
    async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
        for group in groups:
            url = group_url(group.facebook_url)
            outcome = "Public rules unavailable; manual verification required."
            if url:
                try:
                    response = await client.get(url + "/about/")
                    if response.status_code == 200 and len(response.content) <= 2_000_000:
                        parser = VisibleText()
                        parser.feed(response.text)
                        visible = "\n".join(parser.parts)
                        match = re.search(r"(?im)^group rules(?: from the admins)?\s*$", visible)
                        if match:
                            excerpt = visible[match.end():match.end()+6000].strip()
                            if excerpt and not re.search(r"(?i)log in to (?:see|view)|private group", excerpt):
                                hints = rule_suggestions(excerpt)
                                outcome = "Public rules candidate; manual confirmation required. " + str({k:v for k,v in hints.items() if k != "original_rules"})
                                group.source_evidence = ((group.source_evidence or "") + "\nPublic rules candidate: " + url + "/about/\n" + excerpt)[-16000:]
                                found += 1
                except httpx.HTTPError:
                    outcome = "Public rules request failed; manual verification required."
            if group.status != "needs_verification":
                db.add(FacebookGroupRuleHistory(group_id=group.id, status=group.status, terms_summary=group.terms_summary, evidence=group.source_evidence, verified_at=group.rules_verified_at or datetime.now(UTC).date()))
                group.status = "needs_verification"
                group.rules_verified_at = None
            group.terms_summary = outcome
            group.last_activity_check = datetime.now(UTC).date()
        await db.commit()
    return {"reviewed": len(groups), "public_candidates": found, "manual_review": len(groups)}
