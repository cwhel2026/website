"""Read-only owner evidence of quote email delivery and overdue customer follow-ups.

A saved request does not imply delivery, and email delivery does not imply a booked job.
No emails are resent and no records are modified.
"""
from datetime import UTC, datetime, timedelta
from sqlalchemy import select, func, and_
from app.models.crm import Customer, Enquiry, OwnerFollowUp
from app.models.quotation import Quotation
from app.models.notifications import NotificationOutbox, OutboxStatus

INTENTIONS = (
    "ready_to_book", "callback_requested", "estimate_requested",
    "repair_review_requested", "flexible_booking",
)
EMAIL_CATEGORY = "quotation_acknowledgement"


def classify_delivery(saved_status, actual_status, has_outbox):
    """The provider-backed outbox is stronger evidence than a saved enquiry flag."""
    if not has_outbox:
        return "missing_outbox"
    if actual_status == OutboxStatus.DELIVERED:
        return "sent"
    if actual_status == OutboxStatus.FAILED:
        return "failed"
    if actual_status == OutboxStatus.CANCELLED:
        return "cancelled"
    if actual_status == OutboxStatus.SENDING:
        return "sending_unconfirmed"
    if actual_status == OutboxStatus.PENDING:
        return "queued"
    return "unknown"


async def customer_communications_health(db, *, limit=30):
    """Bounded sample of genuine customer requests, newest first."""
    if not 1 <= limit <= 100:
        raise ValueError("limit must be 1-100")
    now = datetime.now(UTC)
    conditions = (
        Enquiry.intention.in_(INTENTIONS),
        Enquiry.is_test.is_(False),
        Customer.is_test.is_(False),
    )
    total = await db.scalar(
        select(func.count()).select_from(Enquiry)
        .join(Customer, Enquiry.customer_id == Customer.id)
        .where(*conditions)
    ) or 0
    rows = (await db.execute(
        select(Enquiry, Customer.full_name, Quotation.reference)
        .join(Customer, Enquiry.customer_id == Customer.id)
        .outerjoin(Quotation, and_(
            Enquiry.quotation_id == Quotation.id,
            Quotation.is_test.is_(False),
        ))
        .where(*conditions)
        .order_by(Enquiry.created_at.desc(), Enquiry.id.desc())
        .limit(limit)
    )).all()
    enquiries = [row[0] for row in rows]
    enquiry_ids = [row.id for row in enquiries]
    follow_ups = {}
    if enquiry_ids:
        task_rows = (await db.scalars(
            select(OwnerFollowUp)
            .where(OwnerFollowUp.enquiry_id.in_(enquiry_ids))
            .order_by(OwnerFollowUp.created_at.desc())
        )).all()
        for task in task_rows:
            follow_ups.setdefault(task.enquiry_id, []).append(task)
    dedupe_keys = [
        f"customer-request:{row.id}:{row.intention}" for row in enquiries
    ]
    deliveries = {}
    if dedupe_keys:
        outbox_rows = (await db.scalars(
            select(NotificationOutbox).where(
                NotificationOutbox.category == EMAIL_CATEGORY,
                NotificationOutbox.channel == "workspace_email",
                NotificationOutbox.dedupe_key.in_(dedupe_keys),
            )
        )).all()
        deliveries = {row.dedupe_key: row for row in outbox_rows}

    records = []
    status_counts = {key: 0 for key in (
        "sent", "queued", "failed", "cancelled",
        "sending_unconfirmed", "missing_outbox", "unknown"
    )}
    open_followups = 0
    overdue_followups = 0
    for enquiry, name, reference in rows:
        delivery = deliveries.get(f"customer-request:{enquiry.id}:{enquiry.intention}")
        status = classify_delivery(enquiry.email_delivery,
                                   delivery.status if delivery else None, delivery is not None)
        status_counts[status] += 1
        tasks = follow_ups.get(enquiry.id, [])
        active = [task for task in tasks if task.status == "open"]
        overdue = any(task.due_at is not None and task.due_at < now for task in active)
        open_followups += len(active)
        overdue_followups += sum(
            task.due_at is not None and task.due_at < now for task in active
        )
        records.append({
            "enquiry_id": str(enquiry.id),
            "quotation_reference": reference,
            "customer_name": name,
            "intention": enquiry.intention,
            "created_at": enquiry.created_at.isoformat(),
            "email_status": status,
            "saved_email_status": enquiry.email_delivery,
            "email_sent_at": delivery.delivered_at.isoformat() if delivery and delivery.delivered_at else None,
            "email_requires_review": status in ("failed", "missing_outbox", "sending_unconfirmed"),
            "followups_open": len(active),
            "followup_overdue": overdue,
        })
    return {
        "as_of": now.isoformat(),
        "sampled_requests": len(records),
        "total_eligible_requests": total,
        "truncated": total > len(records),
        "email_status_counts": status_counts,
        "open_followups_in_sample": open_followups,
        "overdue_followups_in_sample": overdue_followups,
        "records": records,
        "basis": (
            "Read-only newest customer requests, excluding test customers and enquiries. "
            "Email state comes from the saved Workspace outbox, not an assumed inbox arrival. "
            "Missing or interrupted sends need manual investigation; do not resend without "
            "checking Gmail Sent first. Follow-up due dates are owner tasks, not bookings. "
            "Counts refer to the sampled requests only, not all-time performance."
        ),
    }
