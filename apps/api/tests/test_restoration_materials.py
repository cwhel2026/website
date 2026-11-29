from decimal import Decimal as D

import pytest

from app.services.restoration_materials import MaterialSpec, estimate_materials


def test_block_paving_consumption_and_purchase_cost():
    result = estimate_materials("block-paving-cleaning-sealing", D("84"), [
        MaterialSpec("joint_sand", "kg", D("2"), D("25"), D("10")),
        MaterialSpec("clear_sealer", "litre", D("4"), D("20"), D("100"), coats=2, waste_percent=D("10")),
    ])
    assert result["lines"][0]["quantity"] == "42.000"
    assert result["lines"][0]["packs"] == 2
    assert result["lines"][1]["quantity"] == "46.200"
    assert result["lines"][1]["packs"] == 3
    assert result["consumed_cost_gbp"] == "247.80"
    assert result["purchase_cost_gbp"] == "320.00"


def test_missing_sand_rejected():
    with pytest.raises(ValueError):
        estimate_materials("block-paving-cleaning-sealing", D("84"), [
            MaterialSpec("clear_sealer", "litre", D("4"), D("20"), D("100")),
        ])


@pytest.mark.parametrize("coverage", ["0", "-1", "NaN", "Infinity"])
def test_invalid_coverage_rejected(coverage):
    with pytest.raises(ValueError):
        estimate_materials("tarmac-driveway-restoration", D("84"), [
            MaterialSpec("recolouring", "litre", D(coverage), D("20"), D("100")),
        ])
