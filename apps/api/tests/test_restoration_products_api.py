from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.routers.restoration_products import ProductInput, PRODUCT_NAMES, estimate, put_product
from app.services.restoration_materials import REQUIRED_COMPONENTS


def test_all_supported_products_have_configuration_slots():
    assert {name: set(components) for name, components in PRODUCT_NAMES.items()} == REQUIRED_COMPONENTS


@pytest.mark.parametrize("unit", ["gallon", "square metres", ""])
def test_rejects_unsupported_unit(unit):
    with pytest.raises(ValidationError):
        ProductInput(product_name="Sealer", supplier="Test supplier", unit=unit,
                     coverage_sqm_per_unit=Decimal("5"),
                     pack_size=Decimal("20"), pack_price_gbp=Decimal("99"))


def test_valid_material_configuration():
    row = ProductInput(product_name="Sealer", supplier="Test supplier", unit="litre",
                       coverage_sqm_per_unit=Decimal("4"), pack_size=Decimal("20"),
                       pack_price_gbp=Decimal("99.95"), coats=2,
                       waste_percent=Decimal("5"))
    assert row.coats == 2
    assert row.pack_price_gbp == Decimal("99.95")


@pytest.mark.parametrize("area", ["NaN", "-1", "0", "100001"])
@pytest.mark.asyncio
async def test_estimate_refuses_invalid_area_without_database_access(area):
    with pytest.raises(HTTPException) as exc:
        await estimate("block-paving-cleaning-sealing", Decimal(area), None, None)
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_upsert_refuses_unknown_component_without_database_access():
    row = ProductInput(product_name="Sealer", supplier="Supplier", unit="litre",
                       coverage_sqm_per_unit=Decimal("4"), pack_size=Decimal("20"),
                       pack_price_gbp=Decimal("99.95"))
    with pytest.raises(HTTPException) as exc:
        await put_product("block-paving-cleaning-sealing", "recolouring", row, None, None)
    assert exc.value.status_code == 404
