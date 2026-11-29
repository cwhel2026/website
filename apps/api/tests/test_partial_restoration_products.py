"""Partial supplier setup must never block a customer-facing quotation."""
from decimal import Decimal
from uuid import uuid4
import pytest

from app.models.pricing import PricingProfile, PricingRule, PricingRuleType
from app.models.quotation import SurfaceCondition
from app.models.service import Service, ServiceCategory, SurfaceType
from app.models.restoration_product import RestorationProduct
from app.services.pricing_engine import PricingInput, QuotationSectionInput, calculate_quotation


class PartialProductsSession:
    async def get(self, model, key):
        return None

    async def execute(self, statement):
        class Rows:
            def scalars(self):
                return self

            def all(self):
                return [
                    RestorationProduct(
                        service_slug="block-paving-cleaning-sealing", component="joint_sand",
                        product_name="Joint sand", supplier="Verified supplier", unit="kg",
                        coverage_sqm_per_unit=Decimal("2"), pack_size=Decimal("25"),
                        pack_price_gbp=Decimal("10"), coats=1,
                        waste_percent=Decimal("0"),
                    )
                ]
        return Rows()


@pytest.mark.asyncio
async def test_partial_material_configuration_preserves_quote(monkeypatch):
    profile = PricingProfile(id=uuid4(), name="surfacecoat-approved-restoration", version=3)
    profile.rules = [
        PricingRule(rule_type=PricingRuleType.PER_SQM,
                    surface_type=SurfaceType.BLOCK_PAVING, label="approved",
                    amount_gbp=Decimal("12"), percentage=Decimal("2.51")),
        PricingRule(rule_type=PricingRuleType.MINIMUM_JOB, amount_gbp=Decimal("350")),
        PricingRule(rule_type=PricingRuleType.TRAVEL, amount_gbp=Decimal("0.45"),
                    percentage=Decimal("25")),
    ]

    async def active(_session):
        return profile
    monkeypatch.setattr("app.services.pricing_engine.get_active_pricing_profile", active)
    quote = await calculate_quotation(PartialProductsSession(), PricingInput(
        service=Service(slug="block-paving-cleaning-sealing",
                        category=ServiceCategory.RESTORATION, requires_coating=True),
        surface_type=SurfaceType.BLOCK_PAVING, surface_condition=SurfaceCondition.GOOD,
        sections=[QuotationSectionInput("Drive", None, None, Decimal("84"))],
        requires_washing=True, customer_washed_already=False, territory=None,
        distance_km_from_base=Decimal("32.18688"),
        driving_hours_one_way=Decimal("0.5"),
    ))
    assert quote.total_inc_vat_gbp == Decimal("1062.15")
    assert quote.estimated_materials_gbp == Decimal("210.84")
    assert quote.breakdown["costs"]["material_plan"] is None
    assert quote.breakdown["costs"]["materials_basis"] == "Provisional retail cost allowance"
