"""Provisional repair charges remain separate from restoration discounts."""
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.models.quotation import SurfaceCondition
from app.services.repair_allowances import (
    DEFAULTS, SERVICE, apply_repair_allowance, repair_allowance,
)
from app.services.volume_discounts import volume_discount


@pytest.mark.parametrize("condition,charge", [
    (SurfaceCondition.GOOD, "0.00"),
    (SurfaceCondition.FAIR, "50.00"),
    (SurfaceCondition.POOR, "100.00"),
    (SurfaceCondition.HEAVILY_DEGRADED, "200.00"),
])
async def test_default_policy_by_condition(condition, charge):
    assert DEFAULTS[condition] == Decimal(charge)
    assert await repair_allowance(None, SERVICE, condition) == Decimal(charge)
    assert await repair_allowance(None, "block-paving-cleaning-sealing", condition) == 0


@pytest.mark.parametrize("condition", list(SurfaceCondition))
def test_repair_allowance_after_discount_only(condition):
    discount = volume_discount(
        Decimal("500"), Decimal("5070"), service_slug=SERVICE
    )
    assert discount["saving_gbp"] == Decimal("1014.00")
    pricing = SimpleNamespace(
        total_inc_vat_gbp=discount["final_gbp"],
        subtotal_ex_vat_gbp=discount["final_gbp"],
        vat_gbp=Decimal("0"),
        vat_charged=False,
        vat_rate_percent=Decimal("0"),
        requires_approval=False,
        breakdown={"volume_discount": {
            "original_gbp": float(discount["original_gbp"]),
            "saving_gbp": float(discount["saving_gbp"]),
            "percent": 20,
            "final_gbp": float(discount["final_gbp"]),
        }, "costs": {"cost_inputs_provisional": False}},
    )
    apply_repair_allowance(pricing, condition, DEFAULTS[condition])
    expected = discount["final_gbp"] + DEFAULTS[condition]
    assert pricing.total_inc_vat_gbp == expected
    assert pricing.breakdown["volume_discount"]["saving_gbp"] == 1014.0
    assert pricing.breakdown["volume_discount"]["final_gbp"] == 4056.0
    assert pricing.breakdown["repair_allowance"]["provisional_gbp"] == float(DEFAULTS[condition])
    assert pricing.requires_approval is (condition != SurfaceCondition.GOOD)


def test_vat_total_reconciles_after_repair_allowance():
    pricing = SimpleNamespace(
        total_inc_vat_gbp=Decimal("600.00"),
        subtotal_ex_vat_gbp=Decimal("500.00"),
        vat_gbp=Decimal("100.00"),
        vat_charged=True,
        vat_rate_percent=Decimal("20"),
        requires_approval=False,
        breakdown={"costs": {}, "volume_discount": {"final_gbp": 600.0}},
    )
    apply_repair_allowance(pricing, SurfaceCondition.POOR, Decimal("100"))
    assert pricing.total_inc_vat_gbp == Decimal("700.00")
    assert pricing.subtotal_ex_vat_gbp == Decimal("583.33")
    assert pricing.vat_gbp == Decimal("116.67")
    assert pricing.subtotal_ex_vat_gbp + pricing.vat_gbp == pricing.total_inc_vat_gbp


def test_negative_repair_allowance_rejected():
    p = SimpleNamespace(total_inc_vat_gbp=Decimal("100"), breakdown={"costs": {}})
    with pytest.raises(ValueError):
        apply_repair_allowance(p, SurfaceCondition.FAIR, Decimal("-1"))
