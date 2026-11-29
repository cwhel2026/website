"""Approved automatic volume discounts, applied once to the complete quote.

The customer-approved rates are fixed. Margin and tier-boundary concerns are
internal warnings, never silent changes to a promised percentage.
"""
from decimal import Decimal, ROUND_HALF_UP

D = Decimal
TIERS = (
    (D("0"), D("0")), (D("50"), D("3")),
    (D("100"), D("5")), (D("200"), D("10")),
    (D("350"), D("15")), (D("500"), D("20")),
    (D("1000"), D("25")),
)
SERVICES = frozenset({"tarmac-driveway-restoration", "block-paving-cleaning-sealing"})
DEFAULT_RATES = tuple(rate for _, rate in TIERS)


def volume_discount(area: Decimal, original: Decimal, *, service_slug: str,
                    costs: Decimal = D("0"),
                    marketing_percent: Decimal = D("5"),
                    minimum_margin_percent: Decimal = D("50"),
                    rates: tuple[Decimal, ...] = DEFAULT_RATES,
                    max_automatic_percent: Decimal = D("25"),
                    enabled: bool = True) -> dict:
    """Return exact tier reduction on the customer payable price, to pennies.

    Any discount ineligible service retains the original quote. Finance and
    operations consume the persisted snapshot; they must never reapply this.
    """
    values = (area, original, costs, marketing_percent, minimum_margin_percent, max_automatic_percent, *rates)
    if any(not x.is_finite() or x < 0 for x in values) or area <= 0:
        raise ValueError("Invalid discount inputs")
    if (marketing_percent >= 100 or minimum_margin_percent >= 100 or
            len(rates) != len(TIERS) or rates[0] != 0 or
            max_automatic_percent > 25 or any(rate > 25 for rate in rates)):
        raise ValueError("Invalid margin policy")
    percent = D("0")
    if service_slug in SERVICES and enabled:
        for (threshold, _), discount in zip(TIERS, rates, strict=True):
            if area >= threshold:
                percent = min(discount, max_automatic_percent)
            else:
                break
    saving = (original * percent / D("100")).quantize(D("0.01"), rounding=ROUND_HALF_UP)
    final = original - saving
    marketing = (final * marketing_percent / D("100")).quantize(D("0.01"), rounding=ROUND_HALF_UP)
    profit = final - costs - marketing
    margin = profit / final * D("100") if final else D("0")
    return {
        "original_gbp": original,
        "saving_gbp": saving,
        "final_gbp": final,
        "tier_percent": percent,
        "applied_percent": percent,
        "marketing_gbp": marketing,
        "estimated_profit_gbp": profit,
        "estimated_profit_margin_percent": margin,
        "below_target_margin": margin < minimum_margin_percent,
    }
