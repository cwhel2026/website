"""Owner review only: proximity is not a road route or a safe booking."""
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from itertools import combinations
from math import isfinite
from zoneinfo import ZoneInfo
from sqlalchemy import select, and_, or_
from app.models.crm import Customer
from app.models.jobs import Appointment, AppointmentStatus, AppointmentType, Job, JobStatus
from app.models.quotation import Quotation
from app.services.geo import haversine_km

LONDON = ZoneInfo("Europe/London")
ACTIVE = (AppointmentStatus.CONFIRMED, AppointmentStatus.PROVISIONAL, AppointmentStatus.IN_PROGRESS)


def valid_point(a):
    return (a.latitude is not None and a.longitude is not None
        and isfinite(a.latitude) and isfinite(a.longitude)
        and abs(a.latitude) <= 90 and abs(a.longitude) <= 180)


def nearby_pairs(rows, radius_km=10):
    pairs = []
    for (a, j), (b, k) in combinations(rows, 2):
        if j.id == k.id or not valid_point(a) or not valid_point(b):
            continue
        distance = float(haversine_km(a.latitude, a.longitude, b.latitude, b.longitude))
        if distance > radius_km:
            continue
        same_day = a.scheduled_start.astimezone(LONDON).date() == b.scheduled_start.astimezone(LONDON).date()
        pairs.append({"jobs": [j.reference, k.reference], "straight_line_km": round(distance, 1),
            "same_day": same_day, "visits": [a.appointment_type.value, b.appointment_type.value],
            "starts": [a.scheduled_start.isoformat(), b.scheduled_start.isoformat()],
            "action": "review_existing_route" if same_day else "review_future_local_demand_only"})
    return sorted(pairs, key=lambda p: (not p["same_day"], p["straight_line_km"]))[:30]


def coating_review(job, appointments, today):
    if not job.requires_two_stage or job.coating_completed_at or not job.seven_day_target_date:
        return None
    deadline = job.seven_day_target_date
    coats = [a for a in appointments if a.appointment_type == AppointmentType.COATING and a.status in ACTIVE]
    safe = any(a.status == AppointmentStatus.CONFIRMED and a.weather_suitable is True
        and a.scheduled_end.astimezone(LONDON).date() <= deadline for a in coats)
    if safe:
        return None
    return {"job": job.reference, "target_date": deadline.isoformat(),
        "days_remaining": (deadline - today).days,
        "reason": "no_confirmed_coating_with_recorded_suitable_weather_before_target",
        "action": "review_live_forecast_drying_and_existing_scheduler"}


async def job_clustering(db, days=14):
    if days not in (7, 14, 30):
        raise ValueError("Unsupported window")
    now = datetime.now(UTC)
    end = now + timedelta(days=days)
    eligible = (Customer.is_test.is_(False),
        or_(Job.quotation_id.is_(None), Quotation.is_test.is_(False)),
        Job.status.notin_((JobStatus.CANCELLED, JobStatus.COMPLETED, JobStatus.DRAFT, JobStatus.ON_HOLD)))
    rows = (await db.execute(select(Appointment, Job).join(Job, Job.id == Appointment.job_id)
        .join(Customer, Customer.id == Job.customer_id)
        .outerjoin(Quotation, Quotation.id == Job.quotation_id)
        .where(*eligible, Appointment.status.in_(ACTIVE), Appointment.scheduled_end > now,
            Appointment.scheduled_start < end)
        .order_by(Appointment.scheduled_start).limit(201))).all()
    jobs = (await db.scalars(select(Job).join(Customer, Customer.id == Job.customer_id)
        .outerjoin(Quotation, Quotation.id == Job.quotation_id)
        .where(*eligible, Job.requires_two_stage.is_(True), Job.coating_completed_at.is_(None),
            Job.seven_day_target_date.is_not(None), Job.seven_day_target_date <= end.astimezone(LONDON).date())
        .order_by(Job.seven_day_target_date).limit(101))).all()
    # Fetch coating records separately so the diary sample cannot hide an existing booking.
    by_job = defaultdict(list)
    if jobs:
        coats = (await db.scalars(select(Appointment).where(Appointment.job_id.in_([j.id for j in jobs[:100]]),
            Appointment.appointment_type == AppointmentType.COATING, Appointment.status.in_(ACTIVE),
            Appointment.scheduled_end > now))).all()
        for a in coats:
            by_job[a.job_id].append(a)
    reviews = [r for j in jobs[:100] if (r := coating_review(j, by_job[j.id], now.astimezone(LONDON).date()))]
    reviews.sort(key=lambda r: (r["days_remaining"], r["job"]))
    return {"urgent_coating_reviews": sum(r["days_remaining"] <= 2 for r in reviews),
        "overdue_coating_reviews": sum(r["days_remaining"] < 0 for r in reviews),
        "window_days": days, "appointments_examined": len(rows[:200]),
        "missing_coordinates": sum(not valid_point(a) for a, _ in rows[:200]),
        "nearby_pairs": nearby_pairs(rows[:200]), "coating_reviews": reviews,
        "truncated": len(rows) > 200 or len(jobs) > 100,
        "basis": "Straight-line proximity only, not verified driving time or fuel savings. Recorded weather flags are not live forecasts. No appointments moved; use existing scheduler and owner approval for changes."}
