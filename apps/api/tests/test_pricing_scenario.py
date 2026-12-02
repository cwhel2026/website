"""Hypothetical cost changes are Decimal-safe and cannot mutate prices."""
from decimal import Decimal
import pytest
from app.services.pricing_scenario import model_cost_scenario


def _base():
    return {
        "postcode": "PR1 1AA",
        "service_slug": "tarmac-driveway-restoration",
        "area_sqm": "50",
        "final_gbp": "500.00", "discount_percent": "3",
        "estimated_profit_gbp": "200.00", "vat_applied": False,
        "estimated_working_days": 2, "costs_provisional": True,
        "requires_owner_review": False,
        "cost_breakdown": {
            "materials_gbp": "100.00", "labour_gbp": "100.00",
            "travel_gbp": "50.00",
        }
    }


def test_material_cost_increase_reduces_contribution_not_customer_price():
    result = model_cost_scenario(_base(), materials_factor=Decimal("1.2"))
    assert result["customer_price_gbp"] == "500.00"
    assert result["approved_volume_discount_percent"] == "3"
    assert result["estimated_cost_change_gbp"] == "20.00"
    assert result["adjusted_estimated_contribution_gbp"] == "180.00"
    assert result["adjusted_contribution_margin_percent"] == "36.0"
    assert result["adjusted_estimated_contribution_per_day_gbp"] == "90.00"
    assert result["scenario_only"] is True


def test_missing_cost_may_not_be_invented():
    base = _base()
    del base["cost_breakdown"]["travel_gbp"]
    assert "unknown" in model_cost_scenario(base, travel_factor=Decimal("1.25"))["error"]
    assert "error" not in model_cost_scenario(base)["basis"]


def test_vat_requires_specialist_review():
    base = _base()
    base["vat_applied"] = True
    assert "accounting" in model_cost_scenario(base)["error"]


@pytest.mark.parametrize("factor", [Decimal("0.49"), Decimal("2.01"), Decimal("NaN"), Decimal("Infinity")])
def test_factors_must_be_finite_and_bounded(factor):
    with pytest.raises(ValueError):
        model_cost_scenario(_base(), labour_factor=factor)
