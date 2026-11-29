"""Routing fallback must be a transparent estimate, never a fabricated road route."""
from decimal import Decimal

import pytest

from app.services import quotation_travel


@pytest.mark.asyncio
@pytest.mark.parametrize("straight_line,expected", [
    ("0", "0.0"),
    ("1", "1.4"),
    ("12.00", "16.8"),
    ("12.01", "16.9"),
    ("40", "56.0"),
])
async def test_road_distance_fallback_uses_postcode_distance_and_ceil(monkeypatch, straight_line, expected):
    calls = []
    async def geocoded(_db, postcode):
        calls.append(postcode)
        return Decimal(straight_line)
    monkeypatch.setattr(quotation_travel, "travel_km_from_base", geocoded)
    km, hours = await quotation_travel.approximate_road_travel_from_base(None, "L39 2YG")
    assert km == Decimal(expected)
    assert hours == km / Decimal("45")
    assert calls == ["L39 2YG"]


@pytest.mark.asyncio
@pytest.mark.parametrize("distance", ["-1", "NaN", "Infinity"])
async def test_fallback_rejects_invalid_geocode_distance(monkeypatch, distance):
    async def geocoded(_db, postcode):
        return Decimal(distance)
    monkeypatch.setattr(quotation_travel, "travel_km_from_base", geocoded)
    with pytest.raises(ValueError, match="Invalid postcode distance"):
        await quotation_travel.approximate_road_travel_from_base(None, "L39 2YG")
