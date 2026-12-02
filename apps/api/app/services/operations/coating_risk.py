"""Read-only two-stage restoration deadlines, with no fabricated weather claims."""
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import select
from app.models.jobs import Job, JobStatus, Appointment, AppointmentStatus, AppointmentType
from app.models.crm import Customer


def risk_state(target: date | None, today: date, *, weather_suitable=None, booked=False) -> str:
    """A confirmed booking does not waive the seven-day target."""
    if target is None:
        return "missing_target"
    if target < today:
        return "overdue"
    if target <= today + timedelta(days=2):
        if weather_suitable is False:
            return "due_soon_weather_flagged"
        return "due_soon"
    if booked:
        return "scheduled"
    return "within_window"


async def coating_deadline_queue(db, *, today: date | None = None) -> dict:
    today = today or datetime.now(UTC).astimezone(ZoneInfo("Europe/London")).date()
    rows = (await db.scalars(
        select(Job).join(Customer, Job.customer_id == Customer.id)
        .where(
            Job.requires_two_stage.is_(True),
            Job.preparation_completed_at.is_not(None),
            Job.coating_completed_at.is_(None),
            Job.status.notin_((JobStatus.COMPLETED, JobStatus.CANCELLED)),
            Customer.is_test.is_(False),
        )
        .order_by(Job.seven_day_target_date.asc().nullsfirst(), Job.created_at)
        .limit(101)
    )).all()
    ids = [row.id for row in rows[:100]]
    appointments = (await db.scalars(
        select(Appointment).where(
            Appointment.job_id.in_(ids),
            Appointment.appointment_type == AppointmentType.COATING,
            Appointment.status.in_((AppointmentStatus.CONFIRMED, AppointmentStatus.PROVISIONAL)),
        ).order_by(Appointment.scheduled_start.asc())
    )).all() if ids else []
    by_job = {}
    for appointment in appointments:
        by_job.setdefault(appointment.job_id, appointment)

    records = []
    counters = {}
    for job in rows[:100]:
        booked = by_job.get(job.id)
        state = risk_state(
            job.seven_day_target_date, today,
            weather_suitable=booked.weather_suitable if booked else None,
            booked=booked is not None and booked.status == AppointmentStatus.CONFIRMED,
        )
        counters[state] = counters.get(state, 0) + 1
        records.append({
            "reference": job.reference,
            "status": state,
            "preparation_completed_at": job.preparation_completed_at.isoformat(),
            "seven_day_target_date": job.seven_day_target_date.isoformat() if job.seven_day_target_date else None,
            "drying_status": job.drying_status.value if job.drying_status else "unknown",
            "coating_appointment_at": booked.scheduled_start.isoformat() if booked else None,
            "appointment_status": booked.status.value if booked else None,
            "weather_suitable_at_last_record": booked.weather_suitable if booked else None,
        })
    return {
        "today_uk": today.isoformat(),
        "jobs": records, "counts": counters,
        "truncated": len(rows) > 100,
        "basis": "Open non-test two-stage jobs with recorded preparation completion. Weather flag is a stored appointment assessment, not a live forecast. A provisional appointment is not confirmed. No rescheduling, booking or customer contact occurred.",
    }
