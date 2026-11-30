import os
from datetime import datetime
from zoneinfo import ZoneInfo
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.facebook_groups import FacebookGroup
from app.models.facebook_scan_attempt import FacebookScanAttempt
from app.services.facebook_scan_budget import budget_status
from app.services.facebook_group_scan_orchestrator import ranked_targets
from app.services.facebook_group_marketing import today_posting_list


async def facebook_diagnostic(db: AsyncSession) -> dict:
    total = await db.scalar(select(func.count(FacebookGroup.id)))
    pending = await db.scalar(select(func.count(FacebookGroup.id)).where(FacebookGroup.status == "needs_verification"))
    plan = await today_posting_list(db)
    budget = await budget_status()
    targets = await ranked_targets(db, limit=5)
    last = await db.scalar(select(FacebookScanAttempt).order_by(FacebookScanAttempt.started_at.desc()).limit(1))
    from app.services.worker_health import worker_health
    health = await worker_health(db, broker_ping=None)
    schedules = [s for s in health["schedules"] if s["task_name"] == "facebook_group_discovery"]
    return {
        "UK time": datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="minutes"),
        "Groups discovered": total,
        "Awaiting verification": pending,
        "Eligible now": plan["count"],
        "Brave key configured on API": bool(os.getenv("BRAVE_SEARCH_API_KEY")),
        "Scanner enabled on API": os.getenv("FACEBOOK_SCAN_ENABLED", "true").lower() in {"1", "true", "yes"},
        "Local monthly quota": budget,
        "Last search": {"time": last.started_at.isoformat(), "town": last.town, "status": last.status, "results": last.result_count} if last else "No attempts recorded",
        "Priority towns": [f"{t['town']} / {t['category']}" for t in targets],
        "Worker scheduler": health["scheduler"],
        "Discovery schedule": [{k: s[k] for k in ("status", "next_run_at", "last_success_at", "last_failure_at")} for s in schedules],
        "Provider connectivity": "Not tested; no paid searches made",
        "AI usage": "None",
    }


async def facebook_scan_now(db: AsyncSession) -> dict:
    """Explicit owner request; use the same quota and importer as the worker."""
    from app.services.facebook_group_scan_orchestrator import scan_and_import
    if not os.getenv("BRAVE_SEARCH_API_KEY"):
        return {"status": "not_configured", "detail": "BRAVE_SEARCH_API_KEY missing on API service"}
    if os.getenv("FACEBOOK_SCAN_ENABLED", "true").lower() not in {"1", "true", "yes"}:
        return {"status": "disabled"}
    result = await scan_and_import(db, max_scans=1)
    return {**result, "AI usage": "None", "Posting": "No posts published"}
