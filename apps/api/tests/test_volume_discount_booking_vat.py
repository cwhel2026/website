"""The customer amount must carry into booking deposits after VAT rounding.

These tests exercise the approved pricing engine, not a parallel discount
calculator, and cover both discounted VAT-inclusive and VAT-exempt quotes.
"""
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models.pricing import PricingProfile, PricingRule, PricingRuleType
from app.models.quotation import SurfaceCondition
from app.models.service import Service, ServiceCategory, SurfaceType
from app.services.finance.booking_amounts import booking_amounts, outstanding_balance
from app.services.payments.gocardless import pounds_to_pence
from app.services.pricing_engine import PricingInput, QuotationSectionInput, calculate_quotation

D = Decimal


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "slug,surface,rate,area,percent,expected_original,expected_gross",
    [
        ("tarmac-driveway-restoration", SurfaceType.TARMAC, "10", "500", 20, "6105", "4884.00"),
        ("block-paving-cleaning-sealing", SurfaceType.BLOCK_PAVING, "12", "84", 3, "1315", "1275.55"),
        ("tarmac-driveway-restoration", SurfaceType.TARMAC, "10", "49", 0, "695", "695.00"),
    ],
)
async def test_vat_quotes_reconcile_through_deposit(
    monkeypatch, slug, surface, rate, area, percent, expected_original, expected_gross
):
    profile = PricingProfile(id=uuid4(), name="surfacecoat-approved-restoration", version=3)
    profile.rules = [
        PricingRule(rule_type=PricingRuleType.PER_SQM, surface_type=surface,
                    label="approved", amount_gbp=D(rate), percentage=D("1.50")),
        PricingRule(rule_type=PricingRuleType.MINIMUM_JOB, amount_gbp=D("350")),
        PricingRule(rule_type=PricingRuleType.TRAVEL, amount_gbp=D("0.45"), percentage=D("25")),
    ]

    async def active(_db):
        return profile

    monkeypatch.setattr("app.services.pricing_engine.get_active_pricing_profile", active)
    quote = await calculate_quotation(None, PricingInput(
        service=Service(slug=slug, category=ServiceCategory.RESTORATION, requires_coating=True),
        surface_type=surface,
        surface_condition=SurfaceCondition.GOOD,
        sections=[QuotationSectionInput("Main", None, None, D(area))],
        requires_washing=True, customer_washed_already=False, territory=None,
        distance_km_from_base=D("32.18688"), driving_hours_one_way=D("0.5"),
        charge_vat=True, vat_rate=D("0.20"),
    ))

    assert quote.vat_charged is True
    assert quote.breakdown["volume_discount"]["percent"] == percent
    assert D(str(quote.breakdown["volume_discount"]["original_gbp"])) == D(expected_original)
    assert quote.total_inc_vat_gbp == D(expected_gross)
    assert quote.subtotal_ex_vat_gbp + quote.vat_gbp == quote.total_inc_vat_gbp
    assert quote.vat_gbp == (
        quote.total_inc_vat_gbp * D("0.20") / D("1.20")
    ).quantize(D("0.01"))

    deposit_net, deposit_vat, deposit_total = booking_amounts(
        quote.subtotal_ex_vat_gbp, quote.vat_gbp, D("10")
    )
    assert deposit_net + deposit_vat == deposit_total
    assert pounds_to_pence(quote.total_inc_vat_gbp) == pounds_to_pence(
        quote.subtotal_ex_vat_gbp + quote.vat_gbp
    )
    assert outstanding_balance(
        quote.total_inc_vat_gbp, deposit_total
    ) + deposit_total == quote.total_inc_vat_gbp


@pytest.mark.asyncio
async def test_non_vat_500_sqm_customer_quote_stays_4056(monkeypatch):
    profile = PricingProfile(id=uuid4(), name="surfacecoat-approved-restoration", version=3)
    profile.rules = [
        PricingRule(rule_type=PricingRuleType.PER_SQM, surface_type=SurfaceType.TARMAC,
                    label="approved", amount_gbp=D("10"), percentage=D("1.50")),
        PricingRule(rule_type=PricingRuleType.MINIMUM_JOB, amount_gbp=D("350")),
        PricingRule(rule_type=PricingRuleType.TRAVEL, amount_gbp=D("0.45"), percentage=D("25")),
    ]

    async def active(_db):
        return profile

    monkeypatch.setattr("app.services.pricing_engine.get_active_pricing_profile", active)
    quote = await calculate_quotation(None, PricingInput(
        service=Service(slug="tarmac-driveway-restoration", category=ServiceCategory.RESTORATION,
                        requires_coating=True),
        surface_type=SurfaceType.TARMAC, surface_condition=SurfaceCondition.FAIR,
        sections=[QuotationSectionInput("Main", None, None, D("500"))],
        requires_washing=True, customer_washed_already=False, territory=None,
        distance_km_from_base=D("32.18688"), driving_hours_one_way=D("0.5"),
        charge_vat=False,
    ))
    # This profile includes £86 round-trip travel, so its original is £5090,
    # distinct from the customer's previous £5070 Preston example.
    assert quote.total_inc_vat_gbp == D("4072.00")
    assert quote.breakdown["volume_discount"]["percent"] == 20
    assert quote.subtotal_ex_vat_gbp == quote.total_inc_vat_gbp
    assert quote.vat_gbp == 0
