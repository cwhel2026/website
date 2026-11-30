"""Promote only verified posting opportunities in towns with scheduled customer jobs."""
from datetime import UTC, datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.crm import CustomerProperty
from app.models.jobs import Appointment, AppointmentStatus, Job
from app.services.facebook_group_marketing import today_posting_list


async def opportunities_near_jobs(db: AsyncSession, days: int = 14) -> dict:
    now = datetime.now(UTC)
    rows = (await db.execute(
        select(CustomerProperty.town, Appointment.scheduled_start)
        .join(Job, Job.property_id == CustomerProperty.id)
        .join(Appointment, Appointment.job_id == Job.id)
        .where(
            Appointment.scheduled_start >= now,
            Appointment.scheduled_start < now + timedelta(days=days),
            Appointment.status.in_((AppointmentStatus.CONFIRMED, AppointmentStatus.PROVISIONAL))
        )
        .order_by(Appointment.scheduled_start)
        .limit(100)
    )).all()
    plan = await today_posting_list(db)
    groups = plan["groups"]
    targets = []
    for town, date in rows:
        local = [g for g in groups if g["town"] and g["town"].casefold().strip() == town.casefold().strip()]
        if local:
            targets.append({
                "town": town, "appointment_date": date.date().isoformat(),
                "eligible_groups": local[:15],
                "note": "Exact town match only. Confirm local relevance and advertising rules before sharing."
            })
    return {"days": days, "areas": targets,
            "unmatched_appointment_count": len(rows) - len(targets),
            "note": "Only scheduled appointments with a saved property town are considered; nearby villages are not inferred."}
