"""Server-side travel distance from the operational base (not client-supplied)."""

from decimal import ROUND_CEILING, Decimal

# Conservative contingency for a missing road-distance provider. This is a
# planning assumption, NEVER a verified road journey.
ROUTING_FALLBACK_DISTANCE_FACTOR = Decimal("1.40")
ROUTING_FALLBACK_AVG_SPEED_KMH = Decimal("45")

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.geo import haversine_km
from app.services.geocode import geocode_postcode
from app.services.scheduling_engine import get_scheduling_settings


async def travel_km_from_base(db: AsyncSession, postcode: str) -> Decimal:
    settings = await get_scheduling_settings(db)
    base_lat = float(settings.base_latitude)
    base_lon = float(settings.base_longitude)
    point = await geocode_postcode(postcode)
    return haversine_km(base_lat, base_lon, point.latitude, point.longitude)

async def approximate_road_travel_from_base(db: AsyncSession, postcode: str) -> tuple[Decimal, Decimal]:
    """Estimate return-trip pricing inputs from a genuine postcode geocode.

    The straight-line route is scaled up by 40% as a declared approximation.
    No distance/time is fabricated if a real geocode is unavailable.
    """
    straight_line_km = await travel_km_from_base(db, postcode)
    if not straight_line_km.is_finite() or straight_line_km < 0:
        raise ValueError("Invalid postcode distance")
    estimated_km = (straight_line_km * ROUTING_FALLBACK_DISTANCE_FACTOR).quantize(
        Decimal("0.1"), rounding=ROUND_CEILING
    )
    driving_hours = estimated_km / ROUTING_FALLBACK_AVG_SPEED_KMH
    return estimated_km, driving_hours


async def road_travel_from_base(db: AsyncSession, postcode: str) -> tuple[Decimal, Decimal]:
    """OSRM-compatible road routing; never silently substitute straight-line travel."""
    import os
    import httpx
    from fastapi import HTTPException

    endpoint = os.environ.get("QUOTATION_ROUTING_URL", "").rstrip("/")
    if not endpoint:
        raise HTTPException(503, "Road routing is temporarily unavailable. Please contact us for an estimate.")
    settings = await get_scheduling_settings(db)
    point = await geocode_postcode(postcode)
    coordinates = f"{settings.base_longitude},{settings.base_latitude};{point.longitude},{point.latitude}"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(f"{endpoint}/route/v1/driving/{coordinates}", params={"overview": "false"})
            response.raise_for_status()
            payload = response.json()
        if payload.get("code") != "Ok":
            raise ValueError("No route")
        route = payload["routes"][0]
        km = Decimal(str(route["distance"])) / 1000
        hours = Decimal(str(route["duration"])) / 3600
        if not km.is_finite() or not hours.is_finite() or min(km, hours) < 0:
            raise ValueError("Invalid route")
        return km, hours
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, ArithmeticError) as exc:
        raise HTTPException(503, "Road routing is temporarily unavailable. Please contact us for an estimate.") from exc
