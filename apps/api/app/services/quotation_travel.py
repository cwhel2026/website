"""Server-side travel distance from the operational base (not client-supplied)."""

from decimal import ROUND_CEILING, Decimal
import logging
import os
from urllib.parse import urlsplit

# Conservative contingency for a missing road-distance provider. This is a
# planning assumption, NEVER a verified road journey.
ROUTING_FALLBACK_DISTANCE_FACTOR = Decimal("1.40")
ROUTING_FALLBACK_AVG_SPEED_KMH = Decimal("45")

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.geo import haversine_km
from app.services.geocode import geocode_postcode
from app.services.scheduling_engine import get_scheduling_settings

logger = logging.getLogger(__name__)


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


def routing_configuration_status() -> dict:
    """Owner-facing routing readiness without returning internal hostnames."""
    configured = bool(os.environ.get("QUOTATION_ROUTING_URL", "").strip())
    return {
        "configured": configured,
        "provider": "OSRM-compatible routing" if configured else "not configured",
        "fallback_enabled": True,
        "status": "configured_unverified" if configured else "missing_configuration",
    }


def _validated_endpoint() -> str | None:
    """An explicit trusted routing URL, never a customer-supplied destination."""
    configured = os.environ.get("QUOTATION_ROUTING_URL", "").strip().rstrip("/")
    if not configured:
        return None
    parsed = urlsplit(configured)
    # Production deployments may connect to a private HTTP Railway service.
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password:
        logger.warning("Quotation road router has an invalid endpoint configuration")
        return None
    return configured


async def road_travel_from_base(db: AsyncSession, postcode: str) -> tuple[Decimal, Decimal]:
    """OSRM-compatible road routing; fallback is handled by the quotation workflow."""
    import httpx
    from fastapi import HTTPException

    endpoint = _validated_endpoint()
    if not endpoint:
        logger.warning("quotation_routing_missing_or_invalid")
        raise HTTPException(503, "Road routing is temporarily unavailable.")
    settings = await get_scheduling_settings(db)
    point = await geocode_postcode(postcode)
    coordinates = f"{settings.base_longitude},{settings.base_latitude};{point.longitude},{point.latitude}"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{endpoint}/route/v1/driving/{coordinates}",
                params={"overview": "false"},
            )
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
        # Avoid logging postcode/coordinates or routing endpoint URLs.
        logger.warning("quotation_routing_provider_unavailable error_type=%s", type(exc).__name__)
        raise HTTPException(503, "Road routing is temporarily unavailable.") from exc
