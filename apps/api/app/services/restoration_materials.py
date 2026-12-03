"""Internal restoration material estimates; no invented supplier defaults."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

REQUIRED_COMPONENTS = {
    "tarmac-driveway-restoration": {"recolouring"},
    "block-paving-cleaning-sealing": {"joint_sand", "clear_sealer"},
    "imprinted-concrete-restoration": {"clear_sealer"},
    "imprinted-concrete-colour-restoration": {"coloured_sealer"},
}


@dataclass(frozen=True)
class MaterialSpec:
    component: str
    unit: str
    coverage_sqm_per_unit: Decimal
    pack_size: Decimal
    pack_price_gbp: Decimal
    coats: int = 1
    waste_percent: Decimal = Decimal("0")


def estimate_materials(service_slug: str, area: Decimal, specs: list[MaterialSpec]) -> dict:
    required = REQUIRED_COMPONENTS.get(service_slug)
    if not required or not area.is_finite() or area <= 0:
        raise ValueError("Unsupported service or invalid area")
    components = {spec.component for spec in specs}
    if not required.issubset(components) or len(components) != len(specs):
        raise ValueError("Missing or duplicate material configuration")
    lines = []
    consumed_total = Decimal("0")
    purchase_total = Decimal("0")
    for spec in specs:
        values = (spec.coverage_sqm_per_unit, spec.pack_size, spec.pack_price_gbp, spec.waste_percent)
        if (not all(v.is_finite() for v in values) or min(values[:2]) <= 0
                or spec.pack_price_gbp < 0 or not 0 <= spec.waste_percent <= 100
                or not isinstance(spec.coats, int) or not 1 <= spec.coats <= 10
                or spec.unit not in {"litre", "kg", "tub"}):
            raise ValueError("Invalid material configuration")
        quantity = area * spec.coats / spec.coverage_sqm_per_unit * (1 + spec.waste_percent / 100)
        packs = (quantity / spec.pack_size).to_integral_value(rounding=ROUND_CEILING)
        consumed = (quantity / spec.pack_size * spec.pack_price_gbp).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        purchase = (packs * spec.pack_price_gbp).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        consumed_total += consumed
        purchase_total += purchase
        lines.append({"component": spec.component, "unit": spec.unit,
                      "quantity": str(quantity.quantize(Decimal(".001"), rounding=ROUND_CEILING)),
                      "packs": int(packs), "consumed_cost_gbp": str(consumed),
                      "purchase_cost_gbp": str(purchase)})
    return {"lines": lines, "consumed_cost_gbp": str(consumed_total),
            "purchase_cost_gbp": str(purchase_total)}


def marlcoating_default() -> MaterialSpec:
    """Owner-confirmed pack price and coverage, one application."""
    return MaterialSpec("recolouring", "tub", Decimal("80"), Decimal("1"), Decimal("90"))
