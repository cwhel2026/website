from datetime import timedelta
from zoneinfo import ZoneInfo
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

async def today_posting_list(db: AsyncSession) -> dict:
    from app.routers.facebook_groups import eligible_groups
    rows = await eligible_groups(db, datetime.now(ZoneInfo("Europe/London")).date())
    eligible = [{"id": str(g.id), "name": g.name, "town": g.town, "area": g.area, "members": g.member_count, "status": g.status, "facebook_url": g.facebook_url, "rules": g.terms_summary, "next_rules_review_date": (g.rules_verified_at + timedelta(days=g.rules_review_interval_days)).isoformat()} for g in rows]
    return {"count": len(eligible), "groups": eligible, "rules": "Database-backed only; unverified, stale and conditional groups are excluded."}
