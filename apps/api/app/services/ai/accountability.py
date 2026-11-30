"""Evidence-based employee work metrics; no fabricated activity or automatic spending."""
from datetime import UTC, datetime, timedelta
from sqlalchemy import func, select
from app.models.orchestration import AgentTask, TaskStatus
from app.models.agents import AgentProfile

RESPONSIBILITIES = {
    "marketing": ("Olivia", "Research commercial prospects and prepare compliant outreach for approval"),
    "finance": ("Arthur", "Review recorded job costs, missing evidence and margins"),
    "personal_assistant": ("Alex", "Review outstanding work, scheduling and operational blockers"),
}

async def accountability_snapshot(db):
    since = datetime.now(UTC) - timedelta(days=7)
    rows = (await db.execute(select(AgentTask.agent_slug, AgentTask.status, func.count()).where(AgentTask.created_at >= since).group_by(AgentTask.agent_slug, AgentTask.status))).all()
    counts = {(slug, status): int(n) for slug, status, n in rows}
    profiles = {p.slug: p for p in (await db.scalars(select(AgentProfile))).all()}
    result = []
    for slug, (name, duty) in RESPONSIBILITIES.items():
        profile = profiles.get(slug)
        result.append({"name": name, "agent_slug": slug, "responsibility": duty,
            "enabled": bool(profile and not profile.is_paused and not profile.emergency_stop),
            "tasks_created_last_7_days": {status.value: counts.get((slug, status), 0) for status in TaskStatus},
            "basis": "Recorded task states for tasks created in the last seven days; not sales or productivity estimates."})
    return result


async def queue_daily_reviews(db):
    import json
    from uuid import NAMESPACE_URL, uuid5
    from zoneinfo import ZoneInfo
    day = datetime.now(ZoneInfo("Europe/London")).date()
    queued = 0
    for slug, kind in (("marketing", "marketing_review"), ("finance", "finance_review"), ("personal_assistant", "operations_review")):
        profile = await db.scalar(select(AgentProfile).where(AgentProfile.slug == slug).with_for_update())
        if not profile or profile.is_paused or profile.emergency_stop:
            continue
        pending = await db.scalar(select(AgentTask.id).where(AgentTask.agent_slug == slug, AgentTask.action_key == "employee_execution", AgentTask.assigned_by == "scheduled_review", AgentTask.status.in_([TaskStatus.QUEUED, TaskStatus.RUNNING])).limit(1))
        if pending:
            continue
        ident = uuid5(NAMESPACE_URL, f"surfacecoat:daily-review:{slug}:{day}")
        if await db.get(AgentTask, ident):
            continue
        db.add(AgentTask(id=ident, agent_slug=slug, assigned_by="scheduled_review", action_key="employee_execution",
            title=RESPONSIBILITIES[slug][1], payload_json=json.dumps({"kind": kind, "brief": RESPONSIBILITIES[slug][1]}), status=TaskStatus.QUEUED))
        queued += 1
    await db.flush()
    return queued
