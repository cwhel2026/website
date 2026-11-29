from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.pricing import PricingProfile, PricingRule, PricingRuleType
from app.models.quotation import SurfaceCondition
from app.models.restoration_labour import RestorationLabourProfile
from app.models.service import Service, ServiceCategory, SurfaceType
from app.routers.restoration_products import LabourInput
from app.services.pricing_engine import PricingInput, QuotationSectionInput, calculate_quotation


class FakeSession:
    def __init__(self, labour):
        self.labour = labour

    async def get(self, model, key):
        if model is RestorationLabourProfile:
            return self.labour
        raise AssertionError(f"Unexpected model: {model}")


@pytest.mark.asyncio
async def test_service_specific_labour_changes_cost_but_not_customer_price(monkeypatch):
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
    input_data = PricingInput(
        service=Service(slug="block-paving-cleaning-sealing", category=ServiceCategory.RESTORATION,
                        requires_coating=True),
        surface_type=SurfaceType.BLOCK_PAVING, surface_condition=SurfaceCondition.GOOD,
        sections=[QuotationSectionInput("Driveway", None, None, Decimal("84"))],
        requires_washing=True, customer_washed_already=False, territory=None,
        distance_km_from_base=Decimal("32.18688"),
        driving_hours_one_way=Decimal("0.5"),
        material_specs=[],
    )
    # Explicit no specs is invalid; exercise the provisional product fallback instead.
    input_data.material_specs = None

    class SessionWithoutProducts(FakeSession):
        async def execute(self, query):
            class Result:
                def scalars(self):
                    return self
                def all(self):
                    return []
            return Result()

    provisional = await calculate_quotation(SessionWithoutProducts(None), input_data)
    assumptions = RestorationLabourProfile(
        service_slug="block-paving-cleaning-sealing", hours_per_sqm=Decimal("0.08"),
        fixed_hours=Decimal("1.5"), hourly_cost_gbp=Decimal("25"), crew_size=2,
    )
    configured = await calculate_quotation(SessionWithoutProducts(assumptions), input_data)
    assert configured.total_inc_vat_gbp == provisional.total_inc_vat_gbp
    assert configured.estimated_labour_hours == Decimal("16.44")
    assert configured.breakdown["costs"]["labour_gbp"] == 411.0
    assert configured.breakdown["costs"]["labour_basis"] == "Configured per-service labour assumptions"
    assert configured.estimated_contribution_gbp < provisional.estimated_contribution_gbp


@pytest.mark.parametrize("bad_hours", ["0", "-1", "11", "NaN"])
def test_rejects_invalid_service_hours(bad_hours):
    with pytest.raises(ValidationError):
        LabourInput(hours_per_sqm=bad_hours, fixed_hours="1", hourly_cost_gbp="25", crew_size=1)


def test_labour_config_crew_size_limits():
    with pytest.raises(ValidationError):
        LabourInput(hours_per_sqm="0.08", fixed_hours="1", hourly_cost_gbp="25", crew_size=0)
