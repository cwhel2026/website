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


def compare_tax_reserves(tax, balances, now=None):
    """Compare estimates only; never treat unknown or stale cash as available."""
    from datetime import UTC, datetime, timedelta
    now = now or datetime.now(UTC)
    rows = {}
    for pot in ("corporation_tax", "vat", "paye"):
        bucket = tax.get(pot, {})
        saved = balances.get("pots", {}).get(pot, {})
        target = bucket.get("amount_gbp")
        confirmed = saved.get("confirmed_gbp")
        timestamp = saved.get("confirmed_at")
        fresh = False
        if timestamp:
            age = now - datetime.fromisoformat(timestamp)
            fresh = timedelta(0) <= age <= timedelta(days=7)
        gap = None
        if target is not None and confirmed is not None and fresh and not tax.get("data_stale", True):
            gap = str(max(Decimal(0), Decimal(str(target)) - Decimal(str(confirmed))).quantize(Decimal(".01")))
        rows[pot] = {"estimated_target_gbp": target, "confirmed_gbp": confirmed,
            "confirmed_at": timestamp, "confirmation_fresh": fresh,
            "indicative_shortfall_gbp": gap}
    return {"tax_pots": rows, "salary_affordability_verified": False,
        "basis": "Indicative comparison only. Tax estimates may omit prior payments and adjustments; confirmed pots are not bank-verified. Never authorise salary from this comparison."}
