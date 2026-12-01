from app.config import get_settings
from app.models.communications import OutboundMessage, OutboundStatus, MessageCategory, MessageChannel
from app.models.crm import Customer
from app.services.notifications.outbox import enqueue_notification


async def decide_reply(db, request, approved):
    message = await db.get(OutboundMessage, request.entity_id, with_for_update=True)
    if not message or message.status != OutboundStatus.PENDING_APPROVAL:
        raise ValueError("Reply is no longer awaiting approval")
    if not approved:
        message.status = OutboundStatus.CANCELLED
        return
    if get_settings().global_emergency_stop:
        raise ValueError("Emergency stop is active")
    customer = await db.get(Customer, message.customer_id)
    if (not customer or customer.is_test or not customer.consent_service_messages or
            customer.email != message.recipient or message.category != MessageCategory.TRANSACTIONAL or
            message.channel != MessageChannel.EMAIL):
        raise ValueError("Customer details or permission changed; prepare a new reply")
    await enqueue_notification(db, channel="workspace_email", category="employee_customer_reply",
        title=message.subject, body=message.body, dedupe_key=f"approved-reply:{message.id}",
        payload={"recipient": message.recipient, "subject": message.subject, "body": message.body,
                 "message_id": str(message.id)}, max_attempts=8)
    message.status = OutboundStatus.QUEUED
