from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models.pricing import PricingProfile, PricingRule, PricingRuleType
from app.models.quotation import SurfaceCondition
from app.models.service import Service, ServiceCategory, SurfaceType
from app.services.pricing_engine import PricingInput, QuotationSectionInput, calculate_quotation
from app.services import quotation_workflow


@pytest.mark.asyncio
async def test_poor_condition_does_not_block_booking_or_change_published_rate(monkeypatch):
    profile = PricingProfile(id=uuid4(), name="surfacecoat-approved-restoration", version=3)
    profile.rules = [
        PricingRule(rule_type=PricingRuleType.PER_SQM, surface_type=SurfaceType.BLOCK_PAVING,
                    label="approved", amount_gbp=Decimal("12"), percentage=Decimal("2.51")),
        PricingRule(rule_type=PricingRuleType.MINIMUM_JOB, amount_gbp=Decimal("350")),
        PricingRule(rule_type=PricingRuleType.TRAVEL, amount_gbp=Decimal("0.45"),
                    percentage=Decimal("25")),
    ]

    async def active(_db):
        return profile

    monkeypatch.setattr("app.services.pricing_engine.get_active_pricing_profile", active)
    base = dict(
        service=Service(slug="block-paving-cleaning-sealing", category=ServiceCategory.RESTORATION,
                        requires_coating=True),
        surface_type=SurfaceType.BLOCK_PAVING,
        sections=[QuotationSectionInput("Drive", Decimal("12"), Decimal("7"), Decimal("84"))],
        requires_washing=True, customer_washed_already=False, territory=None,
        distance_km_from_base=Decimal("32.18688"), driving_hours_one_way=Decimal("0.5"),
    )
    good = await calculate_quotation(None, PricingInput(**base, surface_condition=SurfaceCondition.GOOD))
    poor = await calculate_quotation(None, PricingInput(**base, surface_condition=SurfaceCondition.POOR))
    assert good.total_inc_vat_gbp == poor.total_inc_vat_gbp == Decimal("1062.15")
    assert not good.requires_approval
    assert not poor.requires_approval
    assert poor.breakdown["condition_recorded"] == "poor"


@pytest.mark.asyncio
async def test_unavailable_road_router_returns_postcode_estimate(monkeypatch):
    service = Service(slug="block-paving-cleaning-sealing",
                      surface_types="block_paving", category=ServiceCategory.RESTORATION,
                      requires_coating=True)

    async def territory(_db, _postcode, _town):
        return SimpleNamespace(id=uuid4(), name="Lancashire")

    async def profile(_db):
        return SimpleNamespace(id=uuid4(), name="surfacecoat-approved-restoration")

    async def unavailable(_db, _postcode):
        raise HTTPException(503, "Routing unavailable")

    async def approximate(_db, _postcode):
        assert _postcode == "L39 2YG"
        return Decimal("16.8"), Decimal("0.3733333333333333333333333")

    async def vat(_db, _date):
        return False, Decimal("0"), Decimal("0")

    calculated = []
    async def price(_db, data):
        calculated.append(data)
        return SimpleNamespace(total_inc_vat_gbp=Decimal("1050"), requires_approval=False,
                               breakdown={"travel_estimated": data.travel_estimated})

    monkeypatch.setattr(quotation_workflow, "resolve_territory_for_postcode", territory)
    monkeypatch.setattr(quotation_workflow, "get_active_pricing_profile", profile)
    monkeypatch.setattr(quotation_workflow, "road_travel_from_base", unavailable)
    monkeypatch.setattr(quotation_workflow, "approximate_road_travel_from_base", approximate)
    monkeypatch.setattr(quotation_workflow, "vat_position_on", vat)
    monkeypatch.setattr(quotation_workflow, "calculate_quotation", price)

    from app.schemas.quotation import QuotationSectionIn
    result, fingerprint, supported, reason, area = await quotation_workflow.price_quotation_inputs(
        None, service=service, surface_type=SurfaceType.BLOCK_PAVING,
        surface_condition=SurfaceCondition.POOR,
        sections_raw=[QuotationSectionIn(label="Drive", length_m=Decimal("12"),
                                          width_m=Decimal("7"), area_sqm=Decimal("84"))],
        requires_washing=True, customer_washed_already=False,
        postcode="L39 2YG", town="Ormskirk",
    )
    assert result.total_inc_vat_gbp == Decimal("1050")
    assert supported is True
    assert area is not None
    assert reason is None
    assert fingerprint
    assert len(calculated) == 1
    assert calculated[0].travel_estimated is True
    assert calculated[0].distance_km_from_base == Decimal("16.8")
    assert calculated[0].surface_condition == SurfaceCondition.POOR


@pytest.mark.asyncio
async def test_healthy_router_does_not_use_fallback(monkeypatch):
    service = Service(slug="block-paving-cleaning-sealing",
                      surface_types="block_paving", category=ServiceCategory.RESTORATION,
                      requires_coating=True)

    async def territory(_db, _postcode, _town):
        return SimpleNamespace(id=uuid4(), name="Lancashire")

    async def profile(_db):
        return SimpleNamespace(id=uuid4(), name="surfacecoat-approved-restoration")

    async def route(_db, _postcode):
        return Decimal("12.0"), Decimal("0.3")

    async def no_fallback(*args, **kwargs):
        raise AssertionError("Fallback should not be used for a healthy routing provider")

    async def vat(_db, _date):
        return False, Decimal("0"), Decimal("0")

    async def price(_db, data):
        assert data.travel_estimated is False
        assert data.distance_km_from_base == Decimal("12.0")
        return SimpleNamespace(total_inc_vat_gbp=Decimal("1050"))

    monkeypatch.setattr(quotation_workflow, "resolve_territory_for_postcode", territory)
    monkeypatch.setattr(quotation_workflow, "get_active_pricing_profile", profile)
    monkeypatch.setattr(quotation_workflow, "road_travel_from_base", route)
    monkeypatch.setattr(quotation_workflow, "approximate_road_travel_from_base", no_fallback)
    monkeypatch.setattr(quotation_workflow, "vat_position_on", vat)
    monkeypatch.setattr(quotation_workflow, "calculate_quotation", price)

    from app.schemas.quotation import QuotationSectionIn
    result, *_ = await quotation_workflow.price_quotation_inputs(
        None, service=service, surface_type=SurfaceType.BLOCK_PAVING,
        surface_condition=SurfaceCondition.GOOD,
        sections_raw=[QuotationSectionIn(label="Drive", length_m=Decimal("12"),
                                          width_m=Decimal("7"), area_sqm=Decimal("84"))],
        requires_washing=True, customer_washed_already=False,
        postcode="L39 2YG", town="Ormskirk",
    )
    assert result.total_inc_vat_gbp == Decimal("1050")
