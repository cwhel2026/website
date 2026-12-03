"""Anonymous price activity, separate from customer enquiries."""
from datetime import UTC, datetime
import hashlib
import json
import re

from sqlalchemy import select
from app.models.notifications import NotificationOutbox
from app.services.notifications.outbox import enqueue_notification
from app.services.quotation_workflow import section_area


def pricing_event(body, out, pricing):
    postcode = re.sub(r"\s+", "", body.postcode.upper())
    district = postcode[:-3] if len(postcode) > 3 else postcode
    sections = [{"length_m": str(s.length_m) if s.length_m else None,
                 "width_m": str(s.width_m) if s.width_m else None,
                 "area_sqm": str(section_area(s))} for s in body.sections]
    costs = pricing.breakdown.get("costs") or {}
    return {"postcode_district": district, "service": body.service_slug,
            "surface": body.surface_type.value, "condition": body.surface_condition.value,
            "sections": sections, "area_sqm": str(out.total_area_sqm),
            "total_gbp": str(out.total_gbp), "discount_percent": str(out.discount_percent),
            "cost_breakdown": {key: str(costs[key]) for key in ("materials_gbp", "labour_gbp", "travel_gbp", "equipment_gbp", "consumables_gbp", "marketing_gbp", "total_cost_gbp") if costs.get(key) is not None},
            "travel_cost_basis": costs.get("travel_cost_basis"),
            "travel_charge_gbp": costs.get("travel_charge_gbp"),
            "travel_miles": costs.get("travel_miles"),
            "fuel_mpg_uk": costs.get("fuel_mpg_uk"),
            "diesel_gbp_per_litre": costs.get("diesel_gbp_per_litre"),
            "fuel_assumption_source": costs.get("fuel_assumption_source"),
            "estimated_cost_gbp": costs.get("total_cost_gbp"),
            "estimated_profit_gbp": costs.get("estimated_profit_gbp"),
            "repair_allowance_gbp": str(out.repair_allowance_gbp)}


async def record_pricing_event(db, body, out, pricing):
    event = pricing_event(body, out, pricing)
    # Identical anonymous inputs within a UTC ten-minute bucket are collapsed.
    bucket = int(datetime.now(UTC).timestamp()) // 600
    digest = hashlib.sha256(json.dumps(event, sort_keys=True).encode()).hexdigest()
    key = f"anonymous-price:{bucket}:{digest}"
    existing = await db.scalar(select(NotificationOutbox.id).where(NotificationOutbox.dedupe_key == key))
    if existing:
        return
    lines = [f"Area: {event['postcode_district']}", f"Service: {event['service']}",
             f"Condition: {event['condition']}", f"Total area: {event['area_sqm']} m²"]
    for section in event["sections"][:10]:
        lines.append(f"Section: {section['length_m']} x {section['width_m']} m; {section['area_sqm']} m²"
                     if section["length_m"] and section["width_m"] else f"Section: {section['area_sqm']} m²")
    lines.extend([f"Estimated price: £{event['total_gbp']}",
                  f"Volume discount: {event['discount_percent']}%",
                  f"Provisional repairs: £{event['repair_allowance_gbp']}"])
    for label, field in [("Estimated cost", "estimated_cost_gbp"), ("Estimated contribution", "estimated_profit_gbp")]:
        if event[field] is not None:
            lines.append(f"{label}: £{event[field]}")
    if event.get("travel_cost_basis") == "estimated_fuel_only_v1":
        lines.append(f"Travel charge (before discount): £{event['travel_charge_gbp']} · Estimated fuel: £{event['cost_breakdown']['travel_gbp']}")
        lines.append("Contribution excludes driving labour and vehicle overheads.")
    lines.append("Anonymous calculation only. No contact details or booking request.")
    await enqueue_notification(db, channel="telegram", category="anonymous_pricing",
        title="New website price calculation", body="\n".join(lines),
        dedupe_key=key, payload={"pricing_event": event})
