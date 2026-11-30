from datetime import date, datetime, timedelta, UTC, time
from zoneinfo import ZoneInfo
import re
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import get_current_admin, get_current_admin_writer
from app.database import get_db
from app.models.facebook_groups import FacebookGroup, FacebookGroupPost, FacebookGroupRuleHistory
from app.models.user import User
from app.services.facebook_group_discovery import REGIONS, CATEGORIES, discover, group_url
from app.services.facebook_group_scan_orchestrator import ranked_targets
from app.services.facebook_scan_budget import budget_status
from app.services.facebook_rules_analysis import rule_suggestions
from app.services.facebook_group_territory import opportunities_near_jobs
import httpx
import os

router = APIRouter(prefix="/marketing/facebook-groups", tags=["facebook-groups"])
STATUSES = {"ready_to_post","day_specific","conditional","needs_verification","do_not_post"}
UK_ZONE = ZoneInfo("Europe/London")


def local_now() -> datetime:
    return datetime.now(UK_ZONE)


def within_post_window(window: str | None, when: datetime) -> bool:
    """Only an explicitly formatted UK local-time window may authorize posting."""
    if not window:
        return True
    match = re.fullmatch(r"([01]\\d|2[0-3]):([0-5]\\d)-([01]\\d|2[0-3]):([0-5]\\d)", window.strip())
    if match is None:
        return False
    start = time(int(match.group(1)), int(match.group(2)))
    end = time(int(match.group(3)), int(match.group(4)))
    return start <= when.time().replace(tzinfo=None) < end if start < end else False



class GroupIn(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    facebook_url: str = Field(min_length=10, max_length=500)
    area: str | None = None
    town: str | None = None
    village: str | None = None
    county: str | None = "Lancashire"
    postcode_area: str | None = None
    member_count: int | None = Field(default=None, ge=0)
    category: str = "community"
    privacy_status: str = "unknown"
    description: str | None = None
    business_advertising_allowed: bool | None = None
    service_advertising_allowed: bool | None = None
    page_posts_allowed: bool | None = None
    shared_page_posts_allowed: bool | None = None
    external_links_allowed: bool | None = None
    before_after_images_allowed: bool | None = None
    promotional_offers_allowed: bool | None = None
    admin_approval_required: bool | None = None
    advertising_thread_required: bool | None = None
    max_post_frequency_days: int | None = Field(default=None, ge=1)
    permitted_days: str | None = None
    permitted_times: str | None = None
    restrictions: str | None = None
    terms_summary: str | None = None
    source_evidence: str | None = None
    rules_verified_at: date | None = None
    rules_review_interval_days: int = Field(default=30, ge=1, le=365)
    last_activity_check: date | None = None
    notes: str | None = None

    @field_validator("permitted_days")
    @classmethod
    def validate_permitted_days(cls, value: str | None) -> str | None:
        if not value:
            return None
        valid = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
        days = [part.strip().lower() for part in value.split(",")]
        if not all(day in valid for day in days):
            raise ValueError("Use comma-separated weekday names, e.g. Monday,Friday")
        return ",".join(dict.fromkeys(days))

    @field_validator("permitted_times")
    @classmethod
    def validate_permitted_times(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"([01]\\d|2[0-3]):[0-5]\\d-([01]\\d|2[0-3]):[0-5]\\d", value):
            raise ValueError("Use HH:MM-HH:MM in UK local time")
        return value

class GroupImportItem(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    facebook_url: str = Field(min_length=10, max_length=500)
    area: str | None = None
    town: str | None = None
    village: str | None = None
    county: str | None = None
    postcode_area: str | None = None
    member_count: int | None = Field(default=None, ge=0)
    category: str = "community"
    privacy_status: str = "unknown"
    description: str | None = None
    source_evidence: str | None = None
    notes: str | None = None

    @field_validator("facebook_url")
    @classmethod
    def validate_facebook_url(cls, value: str) -> str:
        canonical = group_url(value.strip())
        if not canonical:
            raise ValueError("A specific Facebook group URL is required")
        return canonical

class GroupBulkImport(BaseModel):
    groups: list[GroupImportItem] = Field(min_length=1, max_length=250)

class PostIn(BaseModel):
    post_reference: str | None = None
    posted_at: datetime | None = None
    status: str = "posted"
    notes: str | None = None
    result_notes: str | None = None

def derive_status(g: GroupIn | FacebookGroup) -> str:
    if g.business_advertising_allowed is False or g.service_advertising_allowed is False:
        return "do_not_post"
    if g.page_posts_allowed is False or g.shared_page_posts_allowed is False:
        return "do_not_post"
    if (
        g.business_advertising_allowed is None
        or g.service_advertising_allowed is None
        or g.page_posts_allowed is None
        or g.shared_page_posts_allowed is None
    ):
        return "needs_verification"
    if g.admin_approval_required or g.advertising_thread_required:
        return "conditional"
    if g.permitted_days:
        return "day_specific"
    return "ready_to_post"

def serialise(g: FacebookGroup) -> dict:
    next_review = g.rules_verified_at + timedelta(days=g.rules_review_interval_days) if g.rules_verified_at else None
    return {"id":str(g.id),"name":g.name,"facebook_url":g.facebook_url,"area":g.area,"town":g.town,"village":g.village,
      "county":g.county,"postcode_area":g.postcode_area,"member_count":g.member_count,"category":g.category,"privacy_status":g.privacy_status,
      "description":g.description,"business_advertising_allowed":g.business_advertising_allowed,"service_advertising_allowed":g.service_advertising_allowed,
      "page_posts_allowed":g.page_posts_allowed,"shared_page_posts_allowed":g.shared_page_posts_allowed,"external_links_allowed":g.external_links_allowed,
      "before_after_images_allowed":g.before_after_images_allowed,"promotional_offers_allowed":g.promotional_offers_allowed,
      "admin_approval_required":g.admin_approval_required,"advertising_thread_required":g.advertising_thread_required,"max_post_frequency_days":g.max_post_frequency_days,
      "permitted_days":g.permitted_days,"permitted_times":g.permitted_times,"restrictions":g.restrictions,"terms_summary":g.terms_summary,
      "source_evidence":g.source_evidence,"rules_verified_at":g.rules_verified_at.isoformat() if g.rules_verified_at else None,
      "next_rules_review_date":next_review.isoformat() if next_review else None,"rules_review_interval_days":g.rules_review_interval_days,
      "last_activity_check":g.last_activity_check.isoformat() if g.last_activity_check else None,"status":g.status,"notes":g.notes}

@router.get("")
async def list_groups(db: Annotated[AsyncSession, Depends(get_db)], _: Annotated[User, Depends(get_current_admin)],
                      status: str | None=None,town: str | None=None,area: str | None=None,category: str | None=None,q: str | None=None,
                      limit: int=Query(100,ge=1,le=500)) -> dict:
    stmt=select(FacebookGroup).order_by(FacebookGroup.member_count.desc().nullslast(),FacebookGroup.name).limit(limit)
    if status in STATUSES: stmt=stmt.where(FacebookGroup.status==status)
    if town: stmt=stmt.where(FacebookGroup.town.ilike("%"+town+"%"))
    if area: stmt=stmt.where(FacebookGroup.area.ilike("%"+area+"%"))
    if category: stmt=stmt.where(FacebookGroup.category==category)
    if q: stmt=stmt.where(FacebookGroup.name.ilike("%"+q+"%"))
    rows=(await db.execute(stmt)).scalars().all()
    return {"groups":[serialise(g) for g in rows],"count":len(rows)}

@router.get("/summary")
async def summary(db: Annotated[AsyncSession, Depends(get_db)], _: Annotated[User, Depends(get_current_admin)]) -> dict:
    today=local_now().date()
    total=await db.scalar(select(func.count()).select_from(FacebookGroup)) or 0
    counts={s:int(await db.scalar(select(func.count()).select_from(FacebookGroup).where(FacebookGroup.status==s)) or 0) for s in STATUSES}
    eligible=await eligible_groups(db,today)
    dated=(await db.execute(select(FacebookGroup.rules_verified_at,FacebookGroup.rules_review_interval_days))).all()
    stale=sum(1 for verified, interval in dated if verified is None or today > verified + timedelta(days=interval or 30))
    return {"total":int(total),**counts,"today_eligible":len(eligible),"rules_recheck":int(stale)}

@router.get("/eligible-today")
async def eligible_today(db: Annotated[AsyncSession, Depends(get_db)], _: Annotated[User, Depends(get_current_admin)]) -> dict:
    rows=await eligible_groups(db,local_now().date())
    return {"groups":[serialise(g) for g in rows],"count":len(rows)}

def posting_slot(g, day: date, last: datetime | None, now: datetime) -> datetime | None:
    if g.status not in {"ready_to_post", "day_specific"} or derive_status(g) not in {"ready_to_post", "day_specific"} or not g.source_evidence:
        return None
    if not g.rules_verified_at or day > g.rules_verified_at + timedelta(days=g.rules_review_interval_days):
        return None
    if g.permitted_days and day.strftime("%A").lower() not in {d.strip().lower() for d in g.permitted_days.split(",")}:
        return None
    start, end = time.min, time.max
    if g.permitted_times:
        try:
            a, b = g.permitted_times.split("-")
            start, end = time.fromisoformat(a), time.fromisoformat(b)
        except ValueError:
            return None
    slot = max(datetime.combine(day, start, UK_ZONE), now)
    if last and g.max_post_frequency_days:
        slot = max(slot, (last + timedelta(days=g.max_post_frequency_days)).astimezone(UK_ZONE))
    if slot.date() != day or slot.time().replace(tzinfo=None) >= end:
        return None
    return slot

async def calendar_inventory(db):
    groups = (await db.scalars(select(FacebookGroup).where(FacebookGroup.status.in_(("ready_to_post","day_specific"))))).all()
    last = dict((await db.execute(select(FacebookGroupPost.group_id, func.max(FacebookGroupPost.posted_at)).where(FacebookGroupPost.status=="posted").group_by(FacebookGroupPost.group_id))).all())
    return groups, last

async def eligible_groups(db: AsyncSession, day: date):
    groups, last = await calendar_inventory(db)
    now = local_now()
    return [g for g in groups if posting_slot(g, day, last.get(g.id), now) and (day != now.date() or within_post_window(g.permitted_times, now)) and (not last.get(g.id) or not g.max_post_frequency_days or now >= last[g.id]+timedelta(days=g.max_post_frequency_days) or day != now.date())]

async def posting_calendar(db: AsyncSession) -> dict:
    groups, last = await calendar_inventory(db)
    now = local_now()
    days = []
    for offset in range(7):
        day = now.date()+timedelta(days=offset)
        entries = []
        for g in groups:
            slot = posting_slot(g, day, last.get(g.id), now)
            if slot:
                entries.append({"name":g.name,"town":g.town,"url":g.facebook_url,"earliest":slot.isoformat(),"window":g.permitted_times,"frequency_days":g.max_post_frequency_days,"restrictions":g.restrictions,"rules":g.terms_summary,"last_post":last[g.id].isoformat() if g.id in last else None})
        days.append({"date":day.isoformat(),"count":len(entries),"groups":entries})
    return {"timezone":"Europe/London","days":days,"note":"Forecast assumes no intervening posts; recalculate after each recorded post."}

@router.get("/calendar")
async def calendar_endpoint(db: Annotated[AsyncSession, Depends(get_db)], _: Annotated[User, Depends(get_current_admin)]) -> dict:
    return await posting_calendar(db)

@router.get("/ai/today")
async def ai_today(db: Annotated[AsyncSession, Depends(get_db)], _: Annotated[User, Depends(get_current_admin)]) -> dict:
    rows=await eligible_groups(db,local_now().date())
    return {"answer":"Today's Facebook posting list","groups":[{"id":str(g.id),"name":g.name,"town":g.town,"members":g.member_count,"status":g.status,"url":g.facebook_url,"rules":g.terms_summary} for g in rows]}

@router.get("/discovery/coverage")
async def discovery_coverage(db: Annotated[AsyncSession, Depends(get_db)], _: Annotated[User, Depends(get_current_admin)]) -> dict:
    rows = (await db.execute(select(FacebookGroup.area, FacebookGroup.town, FacebookGroup.category, func.count()).group_by(FacebookGroup.area, FacebookGroup.town, FacebookGroup.category))).all()
    counts = {(area, town, category): count for area, town, category, count in rows}
    targets = [{"area": area, "town": town, "category": category, "known_groups": counts.get((area, town, category), 0)} for area, towns in REGIONS.items() for town in towns for category in CATEGORIES]
    return {"configured": bool(os.getenv("BRAVE_SEARCH_API_KEY")), "regions": REGIONS, "categories": CATEGORIES, "targets": sorted(targets, key=lambda item: item["known_groups"])}

class DiscoveryRequest(BaseModel):
    area: str
    town: str
    category: str

@router.post("/discovery/scan")
async def scan_groups(body: DiscoveryRequest, _: Annotated[User, Depends(get_current_admin_writer)]) -> dict:
    try:
        return await discover(body.area, body.town, body.category)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Public search provider unavailable") from exc


@router.get("/discovery/state")
async def scanner_state(db: Annotated[AsyncSession, Depends(get_db)],
                        _: Annotated[User, Depends(get_current_admin)]) -> dict:
    pending = await db.scalar(select(func.count(FacebookGroup.id)).where(FacebookGroup.status == "needs_verification"))
    return {"budget": await budget_status(), "priority_targets": await ranked_targets(db, limit=20),
            "pending_verification": int(pending or 0),
            "automatic_searches_per_day": 30, "manual_sharing_only": True}


@router.post("/discovery/queue")
async def queue_scanner(_: Annotated[User, Depends(get_current_admin_writer)]) -> dict:
    from app.worker.tasks import facebook_group_discovery
    try:
        queued = facebook_group_discovery.delay()
    except Exception as exc:
        raise HTTPException(503, "Background scanner unavailable. Check worker/Redis connection.") from exc
    return {"status": "queued", "task_id": queued.id,
            "note": "Queue accepted; group results and search quota will update after execution."}


class RuleTextIn(BaseModel):
    text: str = Field(min_length=5, max_length=12000)


@router.post("/rules/analyse")
async def analyse_rule_text(body: RuleTextIn,
                            _: Annotated[User, Depends(get_current_admin)]) -> dict:
    return rule_suggestions(body.text)


class ConfirmedRules(BaseModel):
    terms_summary: str = Field(min_length=10, max_length=12000)
    source_evidence: str = Field(min_length=10, max_length=12000)
    business_advertising_allowed: bool
    service_advertising_allowed: bool
    page_posts_allowed: bool
    shared_page_posts_allowed: bool
    external_links_allowed: bool | None = None
    before_after_images_allowed: bool | None = None
    promotional_offers_allowed: bool | None = None
    admin_approval_required: bool = False
    advertising_thread_required: bool = False
    max_post_frequency_days: int | None = Field(default=None, ge=1, le=365)
    permitted_days: str | None = None
    permitted_times: str | None = None
    restrictions: str | None = None

    @field_validator("permitted_times")
    @classmethod
    def validate_times(cls, value: str | None) -> str | None:
        return GroupIn.validate_permitted_times(value)

    @field_validator("permitted_days")
    @classmethod
    def check_weekdays(cls, value: str | None) -> str | None:
        return GroupIn.validate_permitted_days(value)


@router.post("/{group_id}/rules/confirm")
async def confirm_rules(group_id: UUID, body: ConfirmedRules,
                        db: Annotated[AsyncSession, Depends(get_db)],
                        user: Annotated[User, Depends(get_current_admin_writer)]) -> dict:
    """Human review required: never approve solely from search snippets or automated suggestions."""
    g = await db.get(FacebookGroup, group_id, with_for_update=True)
    if g is None:
        raise HTTPException(404, "Group not found")
    for key, value in body.model_dump().items():
        setattr(g, key, value)
    g.status = derive_status(g)
    g.rules_verified_at = date.today()
    db.add(FacebookGroupRuleHistory(
        group_id=g.id, status=g.status, terms_summary=g.terms_summary,
        evidence=g.source_evidence, verified_at=g.rules_verified_at, verified_by=user.id
    ))
    await db.commit()
    await db.refresh(g)
    return serialise(g)


@router.get("/job-areas")
async def job_area_opportunities(db: Annotated[AsyncSession, Depends(get_db)],
                                 _: Annotated[User, Depends(get_current_admin)]) -> dict:
    return await opportunities_near_jobs(db)


@router.get("/performance")
async def posting_performance(db: Annotated[AsyncSession, Depends(get_db)],
                              _: Annotated[User, Depends(get_current_admin)]) -> dict:
    since = datetime.now(UTC) - timedelta(days=30)
    rows = (await db.execute(
        select(FacebookGroup.id, FacebookGroup.name, FacebookGroup.town, func.count(FacebookGroupPost.id))
        .join(FacebookGroupPost, FacebookGroup.id == FacebookGroupPost.group_id)
        .where(FacebookGroupPost.posted_at >= since, FacebookGroupPost.status == "posted")
        .group_by(FacebookGroup.id, FacebookGroup.name, FacebookGroup.town)
        .order_by(func.count(FacebookGroupPost.id).desc()).limit(20)
    )).all()
    total_posts = await db.scalar(select(func.count(FacebookGroupPost.id)).where(FacebookGroupPost.posted_at >= since, FacebookGroupPost.status == "posted")) or 0
    return {"period_days": 30,
            "posts_recorded": int(total_posts),
            "groups": [{"id": str(row[0]), "name": row[1], "town": row[2], "posts": int(row[3])} for row in rows],
            "enquiries_attributed": None, "bookings_attributed": None, "revenue_attributed": None,
            "note": "Posting history is recorded; group-level enquiry, booking and revenue attribution is not yet connected."}


@router.get("/{group_id}")
async def get_group(group_id: UUID,db: Annotated[AsyncSession, Depends(get_db)],_: Annotated[User, Depends(get_current_admin)]) -> dict:
    g=await db.get(FacebookGroup,group_id)
    if not g: raise HTTPException(404,"Group not found")
    posts=(await db.execute(select(FacebookGroupPost).where(FacebookGroupPost.group_id==group_id).order_by(FacebookGroupPost.posted_at.desc()).limit(50))).scalars().all()
    return {**serialise(g),"posting_history":[{"id":str(p.id),"posted_at":p.posted_at.isoformat(),"status":p.status,"post_reference":p.post_reference,"notes":p.notes,"result_notes":p.result_notes} for p in posts]}

@router.post("/import")
async def import_groups(body: GroupBulkImport, db: Annotated[AsyncSession, Depends(get_db)],
                        _: Annotated[User, Depends(get_current_admin_writer)]) -> dict:
    """Import public group leads without claiming their posting rules were verified."""
    existing = (await db.execute(select(FacebookGroup.facebook_url))).scalars().all()
    known = {url.lower().rstrip("/") for url in existing}
    created, duplicates = [], []
    for item in body.groups:
        canonical = item.facebook_url.lower().rstrip("/")
        if canonical in known:
            duplicates.append(item.facebook_url)
            continue
        fields = item.model_dump()
        group = FacebookGroup(**fields, status="needs_verification", rules_verified_at=None)
        db.add(group)
        await db.flush()
        created.append({"id": str(group.id), "name": group.name, "facebook_url": group.facebook_url})
        known.add(canonical)
    await db.commit()
    return {"imported": len(created), "skipped_duplicates": len(duplicates),
            "groups": created, "duplicate_urls": duplicates,
            "note": "All imported groups require manual advertising and Page-sharing rule verification before eligibility."}

@router.post("")
async def create_group(body: GroupIn,db: Annotated[AsyncSession, Depends(get_db)],_: Annotated[User, Depends(get_current_admin_writer)]) -> dict:
    fields=body.model_dump(exclude={"rules_verified_at"})
    g=FacebookGroup(**fields); g.status="needs_verification" if derive_status(body)!="do_not_post" else "do_not_post"
    db.add(g); await db.commit(); await db.refresh(g); return serialise(g)

@router.patch("/{group_id}")
async def update_group(group_id: UUID,body: GroupIn,db: Annotated[AsyncSession, Depends(get_db)],user: Annotated[User, Depends(get_current_admin_writer)]) -> dict:
    g=await db.get(FacebookGroup,group_id,with_for_update=True)
    if not g: raise HTTPException(404,"Group not found")
    for k,v in body.model_dump(exclude={"rules_verified_at"}).items(): setattr(g,k,v)
    g.rules_verified_at=None
    g.status="needs_verification" if derive_status(body)!="do_not_post" else "do_not_post"
    await db.commit(); await db.refresh(g); return serialise(g)

@router.post("/{group_id}/verify")
async def verify_group(group_id: UUID,db: Annotated[AsyncSession, Depends(get_db)],user: Annotated[User, Depends(get_current_admin_writer)]) -> dict:
    g=await db.get(FacebookGroup,group_id,with_for_update=True)
    if not g: raise HTTPException(404,"Group not found")
    if not g.source_evidence or not g.terms_summary or derive_status(g)=="needs_verification":
        raise HTTPException(409,"Complete rule evidence and advertising permissions before verification")
    g.status=derive_status(g)
    g.rules_verified_at=local_now().date()
    db.add(FacebookGroupRuleHistory(group_id=g.id,status=g.status,terms_summary=g.terms_summary,evidence=g.source_evidence,verified_at=g.rules_verified_at,verified_by=user.id))
    await db.commit(); return serialise(g)

@router.post("/{group_id}/posts")
async def record_post(group_id: UUID,body: PostIn,db: Annotated[AsyncSession, Depends(get_db)],user: Annotated[User, Depends(get_current_admin_writer)]) -> dict:
    g=await db.get(FacebookGroup,group_id,with_for_update=True)
    if not g: raise HTTPException(404,"Group not found")
    if g.status not in {"ready_to_post", "day_specific"} or derive_status(g) not in {"ready_to_post", "day_specific"}:
        raise HTTPException(409,"Group is not cleared for ordinary posting")
    if not g.rules_verified_at or not g.source_evidence or local_now().date() > g.rules_verified_at + timedelta(days=g.rules_review_interval_days):
        raise HTTPException(409,"Current rule evidence is required")
    if g.permitted_days and local_now().strftime("%A").lower() not in g.permitted_days.split(","):
        raise HTTPException(409,"Posting is not permitted today")
    if not within_post_window(g.permitted_times, local_now()):
        raise HTTPException(409,"Outside the verified permitted posting hours")
    if g.max_post_frequency_days:
        last = await db.scalar(select(func.max(FacebookGroupPost.posted_at)).where(FacebookGroupPost.group_id == group_id, FacebookGroupPost.status == "posted"))
        if last and datetime.now(UTC) < last + timedelta(days=g.max_post_frequency_days):
            raise HTTPException(409,"Posting frequency limit has not elapsed")
    if body.status != "posted":
        raise HTTPException(422,"Use this endpoint only to record a completed manual post")
    row=FacebookGroupPost(group_id=group_id,posted_at=body.posted_at or datetime.now(UTC),posted_by=user.id,status=body.status,post_reference=body.post_reference,notes=body.notes,result_notes=body.result_notes)
    db.add(row); await db.commit(); return {"ok":True,"id":str(row.id)}
