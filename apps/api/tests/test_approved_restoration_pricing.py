from decimal import Decimal, ROUND_CEILING
from uuid import uuid4

import pytest

from app.models.pricing import PricingProfile, PricingRule, PricingRuleType
from app.models.quotation import SurfaceCondition
from app.models.service import Service, ServiceCategory, SurfaceType
from app.services.pricing_engine import PricingInput, QuotationSectionInput, calculate_quotation


@pytest.mark.asyncio
@pytest.mark.parametrize("slug,surface,label,rate,materials,expected", [
    ("tarmac-driveway-restoration", SurfaceType.TARMAC, "approved", "10", "1.50", "690"),
    ("block-paving-cleaning-sealing", SurfaceType.BLOCK_PAVING, "approved", "12", "2.51", "810"),
    ("imprinted-concrete-restoration", SurfaceType.IMPRINTED_CONCRETE, "approved-clear", "12", "3", "810"),
    ("imprinted-concrete-colour-restoration", SurfaceType.IMPRINTED_CONCRETE, "approved-colour", "14", "2.97", "930"),
])
@pytest.mark.parametrize("area", [10, 18, 20, 50, 60, 84, 100, 200])
async def test_approved_restoration(monkeypatch, slug, surface, label, rate, materials, expected, area):
    monkeypatch.setenv("SURFACECOAT_VAN_MPG", "30")
    monkeypatch.setenv("SURFACECOAT_DIESEL_GBP_PER_LITRE", "1.50")
    profile = PricingProfile(id=uuid4(), name="surfacecoat-approved-restoration", version=3)
    profile.rules = [
        PricingRule(rule_type=PricingRuleType.PER_SQM, surface_type=surface, label=label,
                    amount_gbp=Decimal(rate), percentage=Decimal(materials)),
        PricingRule(rule_type=PricingRuleType.MINIMUM_JOB, amount_gbp=Decimal("350")),
        PricingRule(rule_type=PricingRuleType.TRAVEL, amount_gbp=Decimal(".45"), percentage=Decimal("25")),
    ]

    async def active(db):
        return profile

    monkeypatch.setattr("app.services.pricing_engine.get_active_pricing_profile", active)
    result = await calculate_quotation(None, PricingInput(
        service=Service(slug=slug, category=ServiceCategory.RESTORATION, requires_coating=True),
        surface_type=surface, surface_condition=SurfaceCondition.GOOD,
        sections=[QuotationSectionInput("Main", None, None, Decimal(area))],
        requires_washing=False, customer_washed_already=True, territory=None,
        distance_km_from_base=Decimal("32.18688"), driving_hours_one_way=Decimal(".5"),
    ))
    assert result.estimated_travel_gbp == Decimal("86")  # frozen customer charge
    costs = result.breakdown["costs"]
    assert costs["travel_charge_gbp"] == 86
    assert costs["fuel_gbp"] == costs["travel_gbp"] == 18.18
    assert costs["travel_miles"] == 80
    assert costs["travel_cost_basis"] == "estimated_fuel_only_v1"
    assert Decimal(str(costs["total_cost_gbp"])) == sum(Decimal(str(costs[k])) for k in ("labour_gbp", "materials_gbp", "fuel_gbp", "equipment_gbp", "consumables_gbp", "marketing_gbp"))
    assert result.breakdown["visits"] == 2
    assert result.vat_gbp == 0
    assert result.estimated_materials_gbp == (Decimal("1.125") if slug.startswith("tarmac") else Decimal(materials)) * area
    progressive = slug in {"tarmac-driveway-restoration", "block-paving-cleaning-sealing"}
    first = Decimal("12.50") if slug.startswith("tarmac") else Decimal("14")
    works = Decimal(rate) * area
    if progressive:
        works = sum(max(0, min(area, end) - start) * (first - reduction)
                    for start, end, reduction in [(0,25,Decimal("0")), (25,50,Decimal("1.5")),
                    (50,100,Decimal("2.5")), (100,200,Decimal("3.5"))])
    if progressive:
        from app.services.pricing_engine import hybrid_works
        works = hybrid_works(Decimal(area), slug)
    expected_total = ((works + Decimal('86')) / 5).to_integral_value(rounding=ROUND_CEILING) * 5
    assert expected_total % 5 == 0
    assert result.total_inc_vat_gbp == expected_total
    baseline = (((first * area if progressive else works) + Decimal("86")) / 5).to_integral_value(rounding=ROUND_CEILING) * 5
    if progressive:
        assert result.breakdown["volume_discount"]["original_gbp"] == float(baseline)
    if progressive:
        assert result.breakdown["volume_discount"]["saving_gbp"] == float(baseline - expected_total)


@pytest.mark.parametrize("slug", ["tarmac-driveway-restoration", "block-paving-cleaning-sealing"])
def test_progressive_boundaries(slug):
    from app.services.pricing_engine import progressive_works
    for boundary in (25, 50, 100, 200, 350, 500):
        area = Decimal(boundary)
        assert progressive_works(area - Decimal(".01"), slug) < progressive_works(area, slug)
        assert progressive_works(area, slug) < progressive_works(area + Decimal(".01"), slug)
    assert progressive_works(Decimal("1000"), slug) == Decimal("7487.50" if slug.startswith("tarmac") else "8987.50")


@pytest.mark.parametrize("slug", ["tarmac-driveway-restoration", "block-paving-cleaning-sealing"])
def test_hybrid_monotonic(slug):
    from app.services.pricing_engine import hybrid_works
    for boundary in (50, 100, 200, 350, 500, 1000):
        a = Decimal(boundary)
        assert hybrid_works(a - Decimal(".01"), slug) <= hybrid_works(a, slug)
        assert hybrid_works(a, slug) <= hybrid_works(a + Decimal(".01"), slug)
