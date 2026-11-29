"""Travel is part of the final quote total, not a customer-facing line item."""
from decimal import Decimal
from uuid import uuid4
import pytest

from app.models.pricing import PricingProfile, PricingRule, PricingRuleType
from app.models.quotation import SurfaceCondition
from app.models.service import Service, ServiceCategory, SurfaceType
from app.services.pricing_engine import PricingInput, QuotationSectionInput, calculate_quotation
from app.services import quotation_travel


@pytest.mark.asyncio
async def test_quote_total_includes_internal_travel_but_displays_one_price(monkeypatch):
    profile = PricingProfile(id=uuid4(), name="surfacecoat-approved-restoration", version=3)
    profile.rules = [
        PricingRule(rule_type=PricingRuleType.PER_SQM, surface_type=SurfaceType.BLOCK_PAVING,
                    label="approved", amount_gbp=Decimal("12"), percentage=Decimal("2.51")),
        PricingRule(rule_type=PricingRuleType.MINIMUM_JOB, amount_gbp=Decimal("350")),
        PricingRule(rule_type=PricingRuleType.TRAVEL, amount_gbp=Decimal("0.45"), percentage=Decimal("25")),
    ]
    async def active(_db):
        return profile
    monkeypatch.setattr("app.services.pricing_engine.get_active_pricing_profile", active)
    result = await calculate_quotation(None, PricingInput(
        service=Service(slug="block-paving-cleaning-sealing",
                        category=ServiceCategory.RESTORATION, requires_coating=True),
        surface_type=SurfaceType.BLOCK_PAVING,
        surface_condition=SurfaceCondition.POOR,
        sections=[QuotationSectionInput("Drive", Decimal("12"), Decimal("7"), Decimal("84"))],
        requires_washing=True, customer_washed_already=False,
        territory=None,
        distance_km_from_base=Decimal("32.18688"),
        driving_hours_one_way=Decimal("0.5"),
        travel_estimated=True,
    ))
    assert result.total_inc_vat_gbp == Decimal("1062.15")
    assert result.estimated_travel_gbp == Decimal("86")
    assert result.breakdown["travel_basis"] == "postcode_approximation"
    assert result.breakdown["travel_estimated"] is True


def test_admin_routing_configuration_exposes_no_credentials(monkeypatch):
    monkeypatch.delenv("QUOTATION_ROUTING_URL", raising=False)
    missing = quotation_travel.routing_configuration_status()
    assert missing["configured"] is False
    assert missing["fallback_enabled"] is True
    monkeypatch.setenv("QUOTATION_ROUTING_URL", "https://private-routing.example/api?secret=sensitive")
    configured = quotation_travel.routing_configuration_status()
    assert configured["configured"] is True
    assert "sensitive" not in str(configured)
    assert "private-routing" not in str(configured)


def test_invalid_router_configuration_is_rejected(monkeypatch):
    for value in ["garbage", "file:///etc/passwd", "https://user:secret@example.com"]:
        monkeypatch.setenv("QUOTATION_ROUTING_URL", value)
        assert quotation_travel._validated_endpoint() is None
