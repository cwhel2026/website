from decimal import Decimal

import pytest

from app.services.volume_discounts import volume_discount

D = Decimal


@pytest.mark.parametrize("area,expected", [
    ("1", "0"), ("49.99", "0"), ("50", "3"), ("99.99", "3"),
    ("100", "5"), ("199.99", "5"), ("200", "10"),
    ("349.99", "10"), ("350", "15"), ("499.99", "15"),
    ("500", "20"), ("999.99", "20"), ("1000", "25"),
    ("1050.25", "25"),
])
def test_approved_decimal_tiers(area, expected):
    output = volume_discount(D(area), D("5070"), service_slug="tarmac-driveway-restoration")
    assert output["tier_percent"] == D(expected)
    assert output["saving_gbp"] == (D("5070") * D(expected) / 100).quantize(D(".01"))


def test_500_sqm_preston_customer_example():
    result = volume_discount(D("500"), D("5070"), service_slug="tarmac-driveway-restoration")
    assert result["original_gbp"] == D("5070")
    assert result["saving_gbp"] == D("1014.00")
    assert result["final_gbp"] == D("4056.00")
    assert result["applied_percent"] == 20


def test_block_paving_and_noneligible():
    assert volume_discount(D("100"), D("1000"), service_slug="block-paving-cleaning-sealing")["final_gbp"] == D("950")
    assert volume_discount(D("500"), D("1000"), service_slug="imprinted-concrete-restoration")["final_gbp"] == D("1000")


def test_margin_warning_does_not_reduce_customer_discount():
    result = volume_discount(D("500"), D("5070"), service_slug="tarmac-driveway-restoration", costs=D("3000"))
    assert result["final_gbp"] == D("4056")
    assert result["below_target_margin"] is True


def test_rejects_negative_inputs():
    with pytest.raises(ValueError):
        volume_discount(D("-1"), D("500"), service_slug="tarmac-driveway-restoration")
