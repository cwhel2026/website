"""Owner-confirmed reserve balances; no bank transfers or inferred cash."""
import json
from decimal import Decimal
from sqlalchemy import select
from app.models.audit import AuditEvent

POTS = ("corporation_tax", "marketing", "materials", "operating_costs", "equipment", "emergency", "vat", "paye")

async def reserve_balances(db):
    result = {}
    for pot in POTS:
        row = await db.scalar(select(AuditEvent).where(
            AuditEvent.action == "reserve_balance_confirmed",
            AuditEvent.actor_type == "user",
            AuditEvent.entity_type == pot
        ).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(1))
        result[pot] = {"confirmed_gbp": None, "confirmed_at": None}
        if row:
            data = json.loads(row.detail_json)
            result[pot] = {"confirmed_gbp": str(Decimal(data["balance_gbp"])),
                "confirmed_at": row.created_at.isoformat()}
    return {"pots": result, "basis": "Owner-confirmed snapshots, not live bank balances. Unknown is not zero. No transfers executed."}
