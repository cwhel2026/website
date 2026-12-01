"""Reminders for explicitly verified obligations only."""
from datetime import datetime
from zoneinfo import ZoneInfo
from sqlalchemy import select
from app.models.compliance import ComplianceObligation, ComplianceStatus
from app.models.notifications import NotificationOutbox
from app.services.notifications.outbox import enqueue_notification

def reminder_stage(days):
    if days < 0:
        return "overdue"
    return next((str(n) for n in (0, 7, 14, 30, 60, 90) if days <= n), None)

async def queue_accountant_reminders(db):
    today = datetime.now(ZoneInfo("Europe/London")).date()
    rows = (await db.scalars(select(ComplianceObligation).where(
        ComplianceObligation.rule_version == "owner_verified_v1",
        ComplianceObligation.due_date.is_not(None),
        ComplianceObligation.status.in_([ComplianceStatus.UPCOMING,
            ComplianceStatus.PREPARATION_REQUIRED, ComplianceStatus.PAYMENT_REQUIRED,
            ComplianceStatus.OVERDUE, ComplianceStatus.AWAITING_APPROVAL])
    ))).all()
    count = 0
    for row in rows:
        days = (row.due_date - today).days
        stage = reminder_stage(days)
        if stage is None:
            continue
        key = f"accountant:{row.id}:{row.due_date}:{stage}"
        if await db.scalar(select(NotificationOutbox.id).where(NotificationOutbox.dedupe_key == key)):
            continue
        await enqueue_notification(db, channel="telegram", category="finance_compliance",
            title="Arthur | Accountant review",
            body=f"{row.title}. Verified deadline: {row.due_date}. Days remaining: {days}. Review records and contact your accountant if not already arranged. No filing or payment performed.",
            dedupe_key=key)
        count += 1
    return count
