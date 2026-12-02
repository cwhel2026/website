"""Read-only owner scenario modelling using authoritative current quote previews."""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from app.services.ai.quotation_finance_tools import preview_quote

D = Decimal


def _money(value: Decimal):
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def model_cost_scenario(base: dict, *, materials_factor=D("1"), labour_factor=D("1"), travel_factor=D("1")) -> dict:
    factors = {"materials_gbp": D(str(materials_factor)),
               "labour_gbp": D(str(labour_factor)),
               "travel_gbp": D(str(travel_factor))}
    if any(not factor.is_finite() or factor < D("0.5") or factor > D("2") for factor in factors.values()):
        raise ValueError("Cost factors must be finite values between 0.5 and 2.0")
    if base.get("error"):
        return base
    if base.get("vat_applied"):
        return {"error": "VAT-inclusive preview requires an accounting-reviewed scenario model."}
    costs = base.get("cost_breakdown") or {}
    try:
        contribution = D(str(base["estimated_profit_gbp"]))
        revenue = D(str(base["final_gbp"]))
        if not (contribution.is_finite() and revenue.is_finite()) or revenue <= 0:
            raise InvalidOperation()
        change = D("0")
        changed_inputs = {}
        for component, factor in factors.items():
            recorded = costs.get(component)
            if recorded is None:
                if factor != 1:
                    return {"error": component.replace("_gbp", "") + " cost is unknown; that factor cannot be modelled."}
                continue
            amount = D(str(recorded))
            if not amount.is_finite() or amount < 0:
                raise InvalidOperation()
            additional_cost = _money(amount * (factor - 1))
            change += additional_cost
            changed_inputs[component] = {
                "base_gbp": str(_money(amount)), "multiplier": str(factor),
                "scenario_gbp": str(_money(amount + additional_cost)),
            }
    except (ValueError, KeyError, TypeError, InvalidOperation):
        return {"error": "Saved price preview has incomplete or invalid cost evidence."}
    adjusted = _money(contribution - change)
    days = base.get("estimated_working_days")
    try:
        working_days = D(str(days)) if days is not None else None
        if working_days is not None and (not working_days.is_finite() or working_days <= 0):
            working_days = None
    except (ValueError, InvalidOperation):
        working_days = None
    return {
        "postcode": base["postcode"],
        "service_slug": base["service_slug"],
        "area_sqm": base["area_sqm"],
        "customer_price_gbp": base["final_gbp"],
        "approved_volume_discount_percent": base["discount_percent"],
        "base_estimated_contribution_gbp": str(_money(contribution)),
        "adjusted_estimated_contribution_gbp": str(adjusted),
        "estimated_cost_change_gbp": str(_money(change)),
        "adjusted_contribution_margin_percent": str((adjusted / revenue * D("100")).quantize(D("0.1"), rounding=ROUND_HALF_UP)),
        "adjusted_estimated_contribution_per_day_gbp": str(_money(adjusted / working_days)) if working_days else None,
        "cost_components": changed_inputs,
        "requires_owner_review": base.get("requires_owner_review", True),
        "costs_provisional": base.get("costs_provisional", True),
        "scenario_only": True,
        "basis": "Current pricing-engine snapshot and hypothetical cost multipliers; no customer quotation, discount, job, email, invoice, payment or configuration was changed. Estimates are not verified actual profit and repair costs may be excluded.",
    }


async def pricing_scenario(db, *, postcode: str, service_slug: str, area_sqm: D,
                           materials_factor=D("1"), labour_factor=D("1"), travel_factor=D("1")) -> dict:
    factors = [materials_factor, labour_factor, travel_factor]
    if any(not x.is_finite() or not D("0.5") <= x <= D("2") for x in factors):
        raise ValueError("Cost factors must be finite and between 0.5 and 2.0")
    base = await preview_quote(db, postcode=postcode, service_slug=service_slug, area_sqm=area_sqm)
    return model_cost_scenario(base, materials_factor=materials_factor,
                               labour_factor=labour_factor, travel_factor=travel_factor)
