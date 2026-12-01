"""Durable Workspace delivery. Ambiguous email sends require review, not blind retries."""
import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from sqlalchemy import select

from app.config import get_settings
from app.models.crm import Enquiry
from app.models.notifications import NotificationOutbox, OutboxStatus
from app.services.google_workspace import WorkspaceClient
from app.services.workspace_connection import access_token

CATEGORIES = ("quotation_acknowledgement", "employee_customer_reply", "booking_confirmation")
logger = logging.getLogger(__name__)


def enabled(settings, category):
    if settings.global_emergency_stop:
        return False
    return (settings.workspace_booking_delivery_enabled if category == "booking_confirmation"
            else settings.customer_request_email_enabled)


async def reflect_status(db, row, payload):
    if row.category == "quotation_acknowledgement" and payload.get("enquiry_id"):
        enquiry = await db.get(Enquiry, UUID(payload["enquiry_id"]))
        if enquiry and enquiry.intention == payload.get("intention"):
            enquiry.email_delivery = {OutboxStatus.DELIVERED: "sent", OutboxStatus.FAILED: "failed",
                                      OutboxStatus.CANCELLED: "cancelled"}.get(row.status, "queued")
    if row.category == "employee_customer_reply" and payload.get("message_id"):
        from app.models.communications import OutboundMessage, OutboundStatus
        message = await db.get(OutboundMessage, UUID(payload["message_id"]))
        if message:
            message.status = {OutboxStatus.DELIVERED: OutboundStatus.SENT,
                              OutboxStatus.FAILED: OutboundStatus.FAILED,
                              OutboxStatus.CANCELLED: OutboundStatus.CANCELLED}.get(row.status, OutboundStatus.QUEUED)
            message.sent_at = row.delivered_at


async def recipient_still_eligible(db, row, payload):
    from app.models.crm import Customer
    if row.category == "quotation_acknowledgement":
        from app.models.quotation import Quotation
        quote = await db.get(Quotation, UUID(payload["quotation_id"]))
        enquiry = await db.get(Enquiry, UUID(payload["enquiry_id"]))
        customer = await db.get(Customer, quote.customer_id) if quote else None
        return bool(quote and not quote.is_test and enquiry and not enquiry.is_test and customer
                    and not customer.is_test and customer.email == payload["recipient"])
    if row.category == "employee_customer_reply":
        from app.models.communications import OutboundMessage, OutboundStatus
        message = await db.get(OutboundMessage, UUID(payload["message_id"]))
        customer = await db.get(Customer, message.customer_id) if message else None
        return bool(message and message.status == OutboundStatus.QUEUED and customer and not customer.is_test
                    and customer.consent_service_messages and customer.email == payload["recipient"])
    return True


async def recover_stale(db):
    rows = (await db.scalars(select(NotificationOutbox).where(
        NotificationOutbox.category.in_(CATEGORIES),
        NotificationOutbox.channel.in_(("workspace_email", "workspace_calendar")),
        NotificationOutbox.status == OutboxStatus.SENDING,
        NotificationOutbox.updated_at < datetime.now(UTC) - timedelta(minutes=10),
    ).with_for_update(skip_locked=True))).all()
    for row in rows:
        row.status = OutboxStatus.PENDING if row.channel == "workspace_calendar" else OutboxStatus.FAILED
        row.last_error = "Interrupted delivery: check the provider before retrying email"
        try:
            await reflect_status(db, row, json.loads(row.payload_json))
        except (ValueError, KeyError, TypeError):
            row.status = OutboxStatus.FAILED
            row.last_error = "Invalid saved delivery payload; owner review required"
    await db.commit()
    return len(rows)


async def deliver_workspace_notification(session_factory, notification_id):
    settings = get_settings()
    async with session_factory() as db:
        row = await db.get(NotificationOutbox, notification_id)
        if not row or row.category not in CATEGORIES or not enabled(settings, row.category):
            return "disabled"
    async with httpx.AsyncClient(timeout=20) as http:
        try:
            async with session_factory() as token_db:
                token = await access_token(token_db, http)
        except (httpx.HTTPError, ValueError, KeyError):
            # No send was attempted. Back off while the connection is unavailable.
            async with session_factory() as db:
                row = await db.scalar(select(NotificationOutbox).where(
                    NotificationOutbox.id == notification_id, NotificationOutbox.status == OutboxStatus.PENDING
                ).with_for_update(skip_locked=True))
                if row:
                    row.last_error = "Workspace connection unavailable; reconnect the business mailbox"
                    row.scheduled_for = datetime.now(UTC) + timedelta(minutes=5)
                    await db.commit()
            return "connection_unavailable"
        client = WorkspaceClient(http, token)
        async with session_factory() as db:
            row = await db.scalar(select(NotificationOutbox).where(
                NotificationOutbox.id == notification_id, NotificationOutbox.category.in_(CATEGORIES),
                NotificationOutbox.channel.in_(("workspace_email", "workspace_calendar")),
                NotificationOutbox.status == OutboxStatus.PENDING,
                (NotificationOutbox.scheduled_for.is_(None) | (NotificationOutbox.scheduled_for <= datetime.now(UTC))),
            ).with_for_update(skip_locked=True))
            if not row:
                return "not_pending"
            try:
                payload = json.loads(row.payload_json)
                if not isinstance(payload, dict):
                    raise ValueError("Invalid payload")
                if row.channel == "workspace_email" and not all(isinstance(payload.get(k), str) and payload[k] for k in ("recipient", "subject", "body")):
                    raise ValueError("Invalid email")
            except (ValueError, TypeError):
                row.status = OutboxStatus.FAILED
                row.last_error = "Invalid saved delivery payload; owner review required"
                await db.commit()
                return "failed"
            try:
                eligible = await recipient_still_eligible(db, row, payload)
            except (ValueError, KeyError, TypeError):
                row.status = OutboxStatus.FAILED
                row.last_error = "Invalid saved delivery payload; owner review required"
                await db.commit()
                return "failed"
            if not eligible:
                row.status = OutboxStatus.CANCELLED
                row.last_error = "Customer details, permission or test status changed; review required"
                await reflect_status(db, row, payload)
                await db.commit()
                return "cancelled"
            if row.attempts >= row.max_attempts:
                row.status = OutboxStatus.FAILED
                row.last_error = "Delivery attempt limit reached"
                await reflect_status(db, row, payload)
                await db.commit()
                return "failed"
            row.attempts += 1
            row.status = OutboxStatus.SENDING
            row.updated_at = datetime.now(UTC)
            await db.commit()
            try:
                if row.channel == "workspace_email":
                    result = await client.send_email(settings.google_workspace_email, payload["recipient"], payload["subject"], payload["body"])
                else:
                    result = await client.publish_booking_event(payload)
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                retryable = row.channel == "workspace_calendar" or (isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429)
                row.status = OutboxStatus.PENDING if retryable and row.attempts < row.max_attempts else OutboxStatus.FAILED
                row.scheduled_for = datetime.now(UTC) + timedelta(minutes=min(60, 2 ** row.attempts))
                row.last_error = "Workspace delivery unsuccessful; check provider before retrying email"
            else:
                row.status = OutboxStatus.DELIVERED
                row.delivered_at = datetime.now(UTC)
                row.last_error = None
                payload["provider_id"] = result.get("id")
                row.payload_json = json.dumps(payload)
            await reflect_status(db, row, payload)
            await db.commit()
            return row.status.value


async def process_workspace_outbox(session_factory):
    categories = [category for category in CATEGORIES if enabled(get_settings(), category)]
    if not categories:
        return 0
    async with session_factory() as db:
        await recover_stale(db)
        rows = (await db.execute(select(NotificationOutbox.id, NotificationOutbox.category).where(
            NotificationOutbox.category.in_(categories),
            NotificationOutbox.channel.in_(("workspace_email", "workspace_calendar")),
            NotificationOutbox.status == OutboxStatus.PENDING,
            (NotificationOutbox.scheduled_for.is_(None) | (NotificationOutbox.scheduled_for <= datetime.now(UTC))),
        ).order_by(NotificationOutbox.created_at).limit(30))).all()
    delivered = 0
    for ident, category in rows:
        if enabled(get_settings(), category):
            try:
                delivered += (await deliver_workspace_notification(session_factory, ident)) == "delivered"
            except Exception:
                logger.exception("Workspace delivery processing failed for %s", ident)
    return delivered
