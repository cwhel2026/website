from collections import defaultdict
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_admin
from app.database import get_db
from app.models.jobs import Appointment, Job
from app.models.territory import Territory
from app.models.user import User

router = APIRouter(prefix="/regional", tags=["regional"])


class TerritoryLoadOut(BaseModel):
    territory_code: str
    territory_name: str
    appointment_count: int
    job_references: list[str]


@router.get("/workload", response_model=list[TerritoryLoadOut])
async def regional_workload(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    from_dt: datetime = Query(..., alias="from"),
    to_dt: datetime = Query(..., alias="to"),
) -> list[TerritoryLoadOut]:
    result = await db.execute(
        select(Appointment, Job, Territory)
        .join(Job)
        .outerjoin(Territory, Job.territory_id == Territory.id)
        .where(Appointment.scheduled_start >= from_dt, Appointment.scheduled_start <= to_dt)
    )
    buckets: dict[str, TerritoryLoadOut] = {}
    refs: dict[str, set[str]] = defaultdict(set)
    counts: dict[str, int] = defaultdict(int)
    names: dict[str, str] = {}
    for appt, job, territory in result.all():
        code = territory.code if territory else "?"
        names[code] = territory.name if territory else "Unassigned"
        counts[code] += 1
        refs[code].add(job.reference)
    for code, count in counts.items():
        buckets[code] = TerritoryLoadOut(
            territory_code=code,
            territory_name=names[code],
            appointment_count=count,
            job_references=sorted(refs[code]),
        )
    return sorted(buckets.values(), key=lambda x: x.territory_code)

@router.get("/outcomes")
async def outcomes(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    days: int = Query(30),
) -> dict:
    from fastapi import HTTPException
    from app.services.marketing.regional_outcomes import regional_outcomes
    if days not in (7, 30, 90):
        raise HTTPException(422, "Window must be 7, 30 or 90 days")
    return await regional_outcomes(db, days)


@router.get("/job-clustering")
async def clustering(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    days: int = Query(14),
) -> dict:
    from fastapi import HTTPException
    from app.services.job_clustering import job_clustering
    if days not in (7, 14, 30):
        raise HTTPException(422, "Window must be 7, 14 or 30 days")
    return await job_clustering(db, days)


@router.get("/employee-experience/{department}")
async def experience(
    department: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    days: int = Query(30),
) -> dict:
    from fastapi import HTTPException
    from app.services.ai.employee_experience import employee_experience
    try:
        return await employee_experience(db, department, days)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/job-actuals")
async def job_actuals(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    limit: int = Query(30, ge=1, le=100),
) -> dict:
    from app.services.finance.job_actuals import completed_job_actuals
    return await completed_job_actuals(db, limit)
