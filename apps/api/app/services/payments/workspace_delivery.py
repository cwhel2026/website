"""Compatibility entry point for the shared durable Workspace outbox."""
from app.services.notifications.workspace_outbox import deliver_workspace_notification

async def deliver_booking_notification(session_factory, notification_id):
    return await deliver_workspace_notification(session_factory, notification_id)
