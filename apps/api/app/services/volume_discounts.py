"""Volume discount policy. All amounts are Decimal and VAT-exclusive unless noted."""
from decimal import Decimal, ROUND_CEILING

D = Decimal
TIERS = tuple((D(a), D(p)) for a, p in [
    ("0", "0"), ("50", ".03"), ("100", ".05"), ("200", ".10"),
    ("350", ".15"), ("500", ".20"), ("1000", ".25"),
])
SERVICES = {"tarmac-driveway-restoration", "block-paving-cleaning-sealing"}


def ceil_penny(value: Decimal) -> Decimal:
    return value.quantize(D(".01"), rounding=ROUND_CEILING)


def volume_discount(area: Decimal, original: Decimal, unit_rate: Decimal,
                    fixed: Decimal, direct_cost: Decimal, *,
                    minimum_margin: Decimal = D(".50"),
                    marketing: Decimal = D(".05"),
                    minimum_works: Decimal = D("350")) -> dict:
    """Cap discount by all previous tier boundary prices and required revenue.

    Fixed charges participate in the discount, but the minimum works charge
    remains protected. Boundary plateaus prevent a larger job costing less.
    """
    if not all(x.is_finite() and x >= 0 for x in
               (area, original, unit_rate, fixed, direct_cost, minimum_works)):
        raise ValueError("Invalid volume discount inputs")
    if not D(0) <= minimum_margin < 1 - marketing or not D(0) <= marketing < 1:
        raise ValueError("Invalid margin policy")
    rate = D(0)
    boundary_floor = D(0)
    for threshold, next_rate in TIERS:
        if area < threshold:
            break
        if threshold:
            # Original quotation is rounded upwards to £5.
            boundary_original = ((max(minimum_works, threshold * unit_rate) + fixed)
                                 / 5).to_integral_value(rounding=ROUND_CEILING) * 5
            boundary_floor = max(boundary_floor, boundary_original * (1 - rate))
        rate = next_rate
    margin_floor = direct_cost / (1 - minimum_margin - marketing)
    final = min(original, ceil_penny(max(
        original * (1 - rate), boundary_floor, margin_floor,
        minimum_works + fixed,
    )))
    saving = original - final
    return {
        "original_gbp": original, "saving_gbp": saving, "final_gbp": final,
        "tier_percent": rate * 100,
        "applied_percent": saving / original * 100 if original else D(0),
        "margin_limited": margin_floor > original * (1 - rate),
        "boundary_limited": boundary_floor > original * (1 - rate),
    }
