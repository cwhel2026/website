import os
from datetime import datetime, UTC
from sqlalchemy import text
from app.database import SessionLocal

def monthly_limit() -> int:
    return max(0, min(900, int(os.getenv("FACEBOOK_SCAN_MONTHLY_LIMIT", "900"))))

async def reserve_search(area: str, town: str, category: str) -> int:
    now = datetime.now(UTC)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    async with SessionLocal() as db:
        async with db.begin():
            await db.execute(text("SELECT pg_advisory_xact_lock(6829134)"))
            used = await db.scalar(text("SELECT count(*) FROM facebook_scan_attempts WHERE started_at >= :start"), {"start": start})
            if used >= monthly_limit():
                raise RuntimeError("Monthly Facebook search budget exhausted")
            return await db.scalar(text("INSERT INTO facebook_scan_attempts (area,town,category,started_at,status) VALUES (:area,:town,:category,:now,'reserved') RETURNING id"), {"area":area,"town":town,"category":category,"now":now})

async def finish_search(attempt: int, status: str, count: int | None = None):
    async with SessionLocal() as db:
        async with db.begin():
            await db.execute(text("UPDATE facebook_scan_attempts SET status=:status,result_count=:count WHERE id=:id"), {"status":status,"count":count,"id":attempt})

async def budget_status() -> dict:
    start = datetime.now(UTC).replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    async with SessionLocal() as db:
        used = await db.scalar(text("SELECT count(*) FROM facebook_scan_attempts WHERE started_at >= :start"), {"start":start})
    return {"used":used,"limit":monthly_limit(),"remaining":max(0,monthly_limit()-used)}
