"""Owner-set revenue objectives; audit history preserves revisions."""
import json
from sqlalchemy import select
from app.models.audit import AuditEvent

async def read_objectives(db):
    rows = (await db.scalars(select(AuditEvent).where(AuditEvent.action == "revenue_objective_set", AuditEvent.actor_type == "user").order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(500))).all()
    objectives = {}
    for row in rows:
        data = json.loads(row.detail_json)
        objectives.setdefault(data["month"], data["target_gbp"])
    return {"objectives": objectives, "basis": "Latest owner-set targets, not forecasts or spending approvals."}
