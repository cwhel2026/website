from datetime import date, timedelta
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.facebook_groups import FacebookGroup, FacebookGroupPost

async def today_posting_list(db: AsyncSession) -> dict:
    today=date.today()
    rows=(await db.execute(select(FacebookGroup).where(FacebookGroup.status.in_(("ready_to_post","day_specific","conditional"))).order_by(FacebookGroup.member_count.desc().nullslast()))).scalars().all()
    eligible=[]
    for g in rows:
        if not g.rules_verified_at or today > g.rules_verified_at + timedelta(days=g.rules_review_interval_days):
            continue
        if g.permitted_days and today.strftime("%A").lower() not in {d.strip().lower() for d in g.permitted_days.split(",")}:
            continue
        last=await db.scalar(select(func.max(FacebookGroupPost.posted_at)).where(FacebookGroupPost.group_id==g.id))
        if last and g.max_post_frequency_days:
            from datetime import datetime, UTC
            if datetime.now(UTC) < last + timedelta(days=g.max_post_frequency_days):
                continue
        eligible.append({"id":str(g.id),"name":g.name,"town":g.town,"area":g.area,"members":g.member_count,"status":g.status,"facebook_url":g.facebook_url,"rules":g.terms_summary,"next_rules_review_date":(g.rules_verified_at+timedelta(days=g.rules_review_interval_days)).isoformat() if g.rules_verified_at else None})
    return {"count":len(eligible),"groups":eligible,"rules":"Database-backed only; groups with stale or unverified rules are excluded."}
