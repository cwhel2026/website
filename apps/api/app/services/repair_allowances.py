"""Tarmac repair allowances are provisional additions AFTER restoration discounts."""
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.quotation import SurfaceCondition
from app.models.repair_allowance_policy import RepairAllowancePolicy

SERVICE = "tarmac-driveway-restoration"
DEFAULTS = {
    SurfaceCondition.GOOD: Decimal("0.00"),
    SurfaceCondition.FAIR: Decimal("50.00"),
    SurfaceCondition.POOR: Decimal("100.00"),
    SurfaceCondition.HEAVILY_DEGRADED: Decimal("200.00"),
}
ATTRS = {
    SurfaceCondition.GOOD: "good_gbp",
    SurfaceCondition.FAIR: "minor_gbp",
    SurfaceCondition.POOR: "moderate_gbp",
    SurfaceCondition.HEAVILY_DEGRADED: "significant_gbp",
}
LABELS = {
    SurfaceCondition.GOOD: "Good condition",
    SurfaceCondition.FAIR: "Minor damage",
    SurfaceCondition.POOR: "Moderate damage",
    SurfaceCondition.HEAVILY_DEGRADED: "Significant damage",
}


def money(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def repair_allowance(db, service_slug: str, condition: SurfaceCondition) -> Decimal:
    if service_slug != SERVICE:
        return Decimal("0.00")
    row = await db.get(RepairAllowancePolicy, SERVICE) if isinstance(db, AsyncSession) else None
    result = getattr(row, ATTRS[condition]) if row is not None else DEFAULTS[condition]
    return money(Decimal(str(result)))


def apply_repair_allowance(pricing, condition: SurfaceCondition, allowance: Decimal) -> None:
    """Mutate a calculated restoration quote only once, preserving its discount snapshot.

    Cost and profit estimates remain restoration-only, because photographs have not
    confirmed the work, labour or materials needed for repairs.
    """
    allowance = money(allowance)
    if allowance < 0 or not allowance.is_finite():
        raise ValueError("Invalid repair allowance")
    restoration = money(pricing.total_inc_vat_gbp)
    pricing.breakdown["repair_allowance"] = {
        "condition": condition.value,
        "condition_label": LABELS[condition],
        "provisional_gbp": float(allowance),
        "restoration_discounted_gbp": float(restoration),
        "subject_to_owner_review": condition != SurfaceCondition.GOOD,
        "profit_estimates_exclude_repairs": True,
    }
    if allowance == 0:
        return
    combined = money(restoration + allowance)
    pricing.total_inc_vat_gbp = combined
    if pricing.vat_charged:
        rate = Decimal(str(pricing.vat_rate_percent)) / Decimal("100")
        pricing.vat_gbp = money(combined * rate / (Decimal("1") + rate))
        pricing.subtotal_ex_vat_gbp = money(combined - pricing.vat_gbp)
    else:
        pricing.subtotal_ex_vat_gbp = combined
        pricing.vat_gbp = Decimal("0.00")
    pricing.breakdown["customer_total_gbp"] = float(combined)
    pricing.breakdown["repair_allowance"]["provisional_total_gbp"] = float(combined)
    pricing.breakdown["costs"]["cost_inputs_provisional"] = True
    pricing.requires_approval = True
    # Do not manufacture a profit estimate for unknown repair work.
    pricing.breakdown["repair_allowance"]["costs_unverified"] = True
