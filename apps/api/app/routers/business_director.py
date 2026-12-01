from typing import Annotated
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_admin, get_current_admin_writer
from app.database import get_db
from app.models.agents import AgentProfile
from app.models.user import User
from app.services.business_director import complete_task, list_open_tasks, run_business_director_scan, director_signals, director_target_review
from sqlalchemy import select

router = APIRouter(prefix="/business-director", tags=["business-director"])


@router.post("/scan")
async def scan(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin_writer)],
) -> dict:
    agent = await db.execute(select(AgentProfile).where(AgentProfile.slug == "business_director"))
    profile = agent.scalar_one_or_none()
    if not profile or profile.is_paused or profile.emergency_stop:
        raise HTTPException(503, "Business Director paused")
    tasks = await run_business_director_scan(db)
    await db.commit()
    return {
        "tasks_created": len(tasks),
        "tasks": [
            {"id": str(t.id), "title": t.title, "agent_slug": t.agent_slug, "priority": t.priority}
            for t in tasks
        ],
    }


@router.get("/tasks")
async def tasks(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> list[dict]:
    rows = await list_open_tasks(db)
    return [
        {
            "id": str(t.id),
            "title": t.title,
            "agent_slug": t.agent_slug,
            "action_key": t.action_key,
            "status": t.status.value,
            "priority": t.priority,
        }
        for t in rows
    ]


@router.post("/tasks/{task_id}/complete")
async def task_complete(
    task_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin_writer)],
) -> dict:
    t = await complete_task(db, task_id)
    if t is None:
        raise HTTPException(404)
    await db.commit()
    return {"id": str(t.id), "status": t.status.value}

@router.get("/overview")
async def overview(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> dict:
    profiles = (await db.execute(select(AgentProfile).order_by(AgentProfile.slug))).scalars().all()
    return {"signals": await director_signals(db), "agents": [{"slug": p.slug, "name": p.name, "mode": p.operating_mode.value, "paused": p.is_paused, "emergency_stop": p.emergency_stop} for p in profiles], "external_actions_enabled": False, "basis": "local_database"}


@router.get("/target-review")
async def target_review(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    monthly_target: Decimal = Query(gt=0, le=10000000),
) -> dict:
    return await director_target_review(db, monthly_target)


@router.get("/employee-work")
async def employee_work(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> list[dict]:
    import json
    from app.models.orchestration import AgentTask
    rows = (await db.scalars(select(AgentTask).where(AgentTask.action_key == "employee_execution").order_by(AgentTask.created_at.desc()).limit(50))).all()
    return [{"id": str(t.id), "title": t.title, "agent": t.agent_slug, "status": t.status.value, "attempts": t.iteration_count, "outcome": json.loads(t.outcome_json) if t.outcome_json else None, "created_at": t.created_at.isoformat(), "result": json.loads(t.result_json) if t.result_json else None} for t in rows]


@router.get('/action-centre')
async def action_centre(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> dict:
    from datetime import UTC, datetime, timedelta
    from app.models.notifications import NotificationOutbox, OutboxStatus
    from app.models.jobs import Appointment, AppointmentStatus, Job, JobStatus
    from app.models.crm import Customer
    from app.services.ai.customer_actions import sales_queue
    from app.services.notifications.workspace_outbox import CATEGORIES
    from app.models.approvals import ApprovalRequest, ApprovalStatus
    from sqlalchemy import func
    now = datetime.now(UTC)
    visits = (await db.execute(select(Appointment, Job, Customer)
        .join(Job, Job.id == Appointment.job_id).join(Customer, Customer.id == Job.customer_id)
        .where(Appointment.scheduled_start >= now - timedelta(hours=12),
            Appointment.scheduled_start < now + timedelta(days=2),
            Appointment.status.in_((AppointmentStatus.CONFIRMED, AppointmentStatus.IN_PROGRESS)),
            Job.status.not_in((JobStatus.CANCELLED, JobStatus.ON_HOLD)), Customer.is_test.is_(False))
        .order_by(Appointment.scheduled_start).limit(20))).all()
    emails = (await db.scalars(select(NotificationOutbox).where(
        NotificationOutbox.category.in_(CATEGORIES), NotificationOutbox.status.in_((OutboxStatus.PENDING, OutboxStatus.FAILED, OutboxStatus.SENDING)))
        .order_by(NotificationOutbox.created_at).limit(20))).all()
    return {'as_of': now.isoformat(), **await sales_queue(db, 10),
        'pending_approvals': await db.scalar(select(func.count()).select_from(ApprovalRequest).where(ApprovalRequest.status == ApprovalStatus.PENDING)),
        'visits': [{'id': str(a.id), 'reference': j.reference, 'customer_name': c.full_name, 'type': a.appointment_type.value,
                   'start': a.scheduled_start.isoformat(), 'postcode': a.postcode, 'weather_suitable': a.weather_suitable} for a,j,c in visits],
        'deliveries': [{'id': str(n.id), 'title': n.title, 'status': n.status.value, 'error': n.last_error,
                        'created_at': n.created_at.isoformat()} for n in emails]}


from pydantic import BaseModel, Field
from typing import Literal

class WorkOutcomeIn(BaseModel):
    result: Literal["helpful", "not_helpful", "not_used", "inconclusive"]
    notes: str = Field(min_length=10, max_length=2000)
    evidence_reference: str = Field(min_length=3, max_length=200)


@router.post("/employee-work/{task_id}/outcome")
async def review_work(task_id: UUID, body: WorkOutcomeIn,
                      db: Annotated[AsyncSession, Depends(get_db)],
                      user: Annotated[User, Depends(get_current_admin_writer)]) -> dict:
    import json
    from datetime import UTC, datetime
    from app.models.orchestration import AgentTask, TaskStatus
    from app.services.audit import record_audit
    task = await db.get(AgentTask, task_id, with_for_update=True)
    if not task or task.action_key != "employee_execution":
        raise HTTPException(404, "Employee work not found")
    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(409, "Review completed work only")
    outcome = {**body.model_dump(), "basis": "owner_reported", "reviewed_at": datetime.now(UTC).isoformat()}
    task.outcome_json = json.dumps(outcome)
    await record_audit(db, actor_type="user", actor_id=str(user.id), action="employee.outcome_reviewed",
                       entity_type="agent_task", entity_id=task.id, detail=outcome)
    await db.commit()
    return outcome
