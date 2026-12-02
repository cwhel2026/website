"""First-party per-calculation correlation, not a visitor identifier or authorisation."""
import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from sqlalchemy import select, text
from app.models.audit import AuditEvent
from app.services.audit import record_audit

ISSUED = "quote_journey_issued"
LINKED = "quote_journey_linked"


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


async def issue_journey(db, fingerprint, district, service):
    token = secrets.token_urlsafe(32)
    await record_audit(db, actor_type="system", actor_id=None, action=ISSUED,
        entity_type="quote_journey", entity_id=token_digest(token),
        detail={"fingerprint": fingerprint, "district": district, "service": service})
    return token


async def link_journey(db, token, fingerprint, quotation_id):
    if not token or len(token) != 43:
        return False
    digest = token_digest(token)
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": digest})
    issued = await db.scalar(select(AuditEvent).where(
        AuditEvent.action == ISSUED, AuditEvent.entity_id == digest,
        AuditEvent.actor_type == "system",
        AuditEvent.created_at >= datetime.now(UTC) - timedelta(hours=24)))
    if not issued or json.loads(issued.detail_json).get("fingerprint") != fingerprint:
        return False
    if await db.scalar(select(AuditEvent.id).where(
        AuditEvent.action == LINKED, AuditEvent.entity_id == digest).limit(1)):
        return False
    await record_audit(db, actor_type="system", actor_id=None, action=LINKED,
        entity_type="quote_journey", entity_id=digest,
        detail={"quotation_id": str(quotation_id)})
    return True
