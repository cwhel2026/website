"""Read-only quotation profitability tools for authenticated AI employees.

Historical quotes are read from immutable versioned pricing snapshots; never
recalculate a customer's already accepted amount with current settings.
"""
import json
from decimal import Decimal, ROUND_FLOOR
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.quotation import Quotation, QuotationCalculation, QuotationStatus

D = Decimal
PENDING = (QuotationStatus.DRAFT, QuotationStatus.PROVISIONAL,
           QuotationStatus.PENDING_APPROVAL, QuotationStatus.SENT)


def _money(value) -> Decimal:
    return D(str(value or 0))


def _optional_money(value):
    return str(_money(value)) if value is not None else None


def summarise(q: Quotation, breakdown: dict) -> dict:
    discount = breakdown.get("volume_discount") or {}
    costs = breakdown.get("costs") or {}
    final = q.total_inc_vat_gbp
    original = _money(discount.get("original_gbp", final))
    saving = _money(discount.get("saving_gbp"))
    return {
        "reference": q.reference, "status": q.status.value if hasattr(q.status, "value") else str(q.status),
        "area_sqm": str(q.total_area_sqm),
        "original_gbp": str(original), "discount_percent": str(discount.get("percent", 0)),
        "saving_gbp": str(saving), "final_gbp": str(final),
        "marketing_percent": str(discount.get("marketing_percent", 5)),
        "materials_gbp": _optional_money(costs.get("materials_gbp")),
        "labour_gbp": _optional_money(costs.get("labour_gbp")),
        "travel_gbp": _optional_money(costs.get("travel_gbp")),
        "travel_cost_basis": costs.get("travel_cost_basis", "legacy_travel_allowance"),
        "travel_charge_gbp": _optional_money(costs.get("travel_charge_gbp")),
        "fuel_gbp": _optional_money(costs.get("fuel_gbp")),
        "travel_miles": costs.get("travel_miles"),
        "fuel_mpg_uk": costs.get("fuel_mpg_uk"),
        "diesel_gbp_per_litre": costs.get("diesel_gbp_per_litre"),
        "fuel_assumption_source": costs.get("fuel_assumption_source"),
        "equipment_gbp": _optional_money(costs.get("equipment_gbp")),
        "consumables_gbp": _optional_money(costs.get("consumables_gbp")),
        "marketing_gbp": _optional_money(costs.get("marketing_gbp")),
        "estimated_total_cost_gbp": _optional_money(costs.get("total_cost_gbp")),
        "estimated_profit_gbp": str(q.estimated_contribution_gbp),
        "estimated_profit_margin_percent": str(costs.get("estimated_profit_margin_percent", round(float(breakdown.get("margin_ratio", 0)) * 100, 2))),
        "estimated_working_days": breakdown.get("estimated_working_days"),
        "estimated_profit_per_day_gbp": breakdown.get("estimated_profit_per_working_day_gbp"),
        "costs_provisional": costs.get("cost_inputs_provisional", True),
        "requires_owner_review": bool(q.requires_approval),
        "historical_snapshot": True,
    }


async def saved_quotation(db: AsyncSession, reference: str) -> dict:
    if not isinstance(reference, str) or not 1 <= len(reference.strip()) <= 20:
        return {"error": "An exact existing quotation reference is required."}
    q = await db.scalar(select(Quotation).where(
        Quotation.reference == reference.strip().upper(), Quotation.is_test.is_(False)))
    if q is None:
        return {"error": "Quotation not found. Request an exact quotation reference."}
    calc = await db.scalar(
        select(QuotationCalculation).where(QuotationCalculation.quotation_id == q.id)
        .order_by(QuotationCalculation.version.desc()).limit(1)
    )
    result = summarise(q, json.loads(calc.breakdown_json) if calc else {})
    from app.models.crm import Enquiry, OwnerFollowUp
    enquiry = await db.get(Enquiry, q.enquiry_id) if q.enquiry_id else None
    if enquiry and not enquiry.is_test:
        tasks = (await db.scalars(select(OwnerFollowUp).where(
            OwnerFollowUp.enquiry_id == enquiry.id,
            OwnerFollowUp.status == "open",
        ).order_by(OwnerFollowUp.created_at).limit(10))).all()
        result["enquiry"] = {
            "stage": enquiry.stage.value,
            "intention": enquiry.intention,
            "email_delivery": enquiry.email_delivery,
            "telegram_notified": enquiry.telegram_notified,
            "open_follow_ups": [{"title": task.title, "due_at": task.due_at.isoformat() if task.due_at else None} for task in tasks],
        }
    from app.models.audit import AuditEvent
    assessments = (await db.scalars(select(AuditEvent).where(
        AuditEvent.action == "quotation_photo_assessed",
        AuditEvent.entity_type == "quotation",
        AuditEvent.entity_id == str(q.id),
        AuditEvent.actor_type == "system",
    ).order_by(AuditEvent.created_at.desc()).limit(5))).all()
    result["photo_assessments"] = [
        {"created_at": event.created_at.isoformat(), "untrusted_advisory_text": json.loads(event.detail_json).get("assessment", "")[:2000]}
        for event in assessments
    ]
    result["review_note"] = "Saved estimate only. External messaging photographs are not automatically linked. Confirm final scope and price with owner before booking."
    return result


async def outstanding_quotations(db: AsyncSession) -> dict:
    quotes = (await db.scalars(select(Quotation)
              .where(Quotation.status.in_(PENDING), Quotation.is_test.is_(False))
              .order_by(Quotation.created_at.desc()).limit(100))).all()
    if not quotes:
        return {"quotations": [], "estimated_total_revenue_gbp": "0",
                "estimated_total_profit_gbp": "0", "basis": "No outstanding saved quotations."}
    ids = [q.id for q in quotes]
    calcs = (await db.scalars(select(QuotationCalculation)
             .where(QuotationCalculation.quotation_id.in_(ids))
             .order_by(QuotationCalculation.version.desc()))).all()
    by_quote = {}
    for calc in calcs:
        by_quote.setdefault(calc.quotation_id, json.loads(calc.breakdown_json))
    summaries = [summarise(q, by_quote.get(q.id, {})) for q in quotes]
    total_revenue = sum((q.total_inc_vat_gbp - q.vat_gbp for q in quotes), D("0"))
    total_profit = sum((q.estimated_contribution_gbp for q in quotes), D("0"))
    return {"quotations": summaries,
            "estimated_total_revenue_ex_vat_gbp": str(total_revenue),
            "estimated_total_profit_gbp": str(total_profit),
            "count": len(summaries),
            "truncated_at": 100,
            "basis": "Existing saved outstanding quotes only. Provisional cost inputs are not actual invoices."}


async def maximum_margin_discount(db: AsyncSession, reference: str, target_margin: Decimal = D("50")) -> dict:
    row = await saved_quotation(db, reference)
    if "error" in row:
        return row
    if not target_margin.is_finite() or not D("0") <= target_margin < D("95"):
        return {"error": "Margin target must be between 0 and 95%."}
    q = await db.scalar(select(Quotation).where(Quotation.reference == reference.strip().upper(), Quotation.is_test.is_(False)))
    if q.vat_charged:
        return {"error": "VAT-inclusive discount threshold needs manual tax review."}
    original = _money(row["original_gbp"])
    # Marketing is a percentage of the discounted customer revenue.
    if row["estimated_total_cost_gbp"] is None or row["marketing_gbp"] is None:
        return {"error": "Historical cost components are missing; discount affordability cannot be verified."}
    costs_ex_marketing = _money(row["estimated_total_cost_gbp"]) - _money(row["marketing_gbp"])
    if original <= 0:
        return {"error": "A positive original price is required."}
    denominator = D("1") - target_margin / 100 - _money(row["marketing_percent"]) / 100
    if denominator <= 0:
        return {"error": "Margin plus marketing exceeds revenue."}
    min_revenue = costs_ex_marketing / denominator
    raw_discount = (D("1") - min_revenue / original) * 100
    affordable = max(D("0"), min(D("25"), raw_discount))
    percent = affordable.quantize(D("0.01"), rounding=ROUND_FLOOR)
    return {"reference": reference, "maximum_percent_at_target": str(percent),
            "target_margin_percent": str(target_margin), "configured_discount_percent": row["discount_percent"],
            "current_customer_price_gbp": row["final_gbp"],
            "warning": "Read-only theoretical estimate using saved cost assumptions, not permission to alter the approved customer discount."}


async def preview_quote(db: AsyncSession, *, postcode: str, service_slug: str, area_sqm: Decimal) -> dict:
    from app.models.service import Service, SurfaceType
    from app.models.quotation import SurfaceCondition
    from app.schemas.quotation import QuotationSectionIn
    from app.services.quotation_workflow import price_quotation_inputs
    from app.services.volume_discounts import SERVICES
    if service_slug not in SERVICES or not isinstance(postcode, str) or not 5 <= len(postcode.strip()) <= 10:
        return {"error": "An exact UK postcode and tarmac or block paving service are required."}
    if not area_sqm.is_finite() or area_sqm <= 0 or area_sqm > 2500:
        return {"error": "A positive area no greater than 2500m² is required for one preview section."}
    service = await db.scalar(select(Service).where(Service.slug == service_slug, Service.is_active.is_(True)))
    if service is None:
        return {"error": "Restoration service not configured."}
    surface = SurfaceType.TARMAC if service_slug == "tarmac-driveway-restoration" else SurfaceType.BLOCK_PAVING
    result, _, supported, error, _ = await price_quotation_inputs(
        db, service=service, surface_type=surface, surface_condition=SurfaceCondition.FAIR,
        sections_raw=[QuotationSectionIn(label="Main area", area_sqm=area_sqm)],
        requires_washing=True, customer_washed_already=False,
        postcode=postcode, town=None,
    )
    if result is None or not supported:
        return {"error": error or "Unable to price this service and location."}
    discount = result.breakdown.get("volume_discount", {})
    costs = result.breakdown.get("costs", {})
    return {"postcode": postcode.strip().upper(), "service_slug": service_slug, "area_sqm": str(area_sqm),
            "original_gbp": str(discount.get("original_gbp")),
            "discount_percent": str(discount.get("percent")),
            "saving_gbp": str(discount.get("saving_gbp")),
            "final_gbp": str(result.total_inc_vat_gbp),
            "estimated_profit_gbp": str(result.estimated_contribution_gbp),
            "estimated_profit_margin_percent": str(costs.get("estimated_profit_margin_percent")),
            "estimated_working_days": result.breakdown.get("estimated_working_days"),
            "vat_applied": bool(result.vat_charged),
            "travel_cost_basis": costs.get("travel_cost_basis", "legacy_travel_allowance"),
            "travel_charge_gbp": costs.get("travel_charge_gbp"),
            "travel_miles": costs.get("travel_miles"),
            "fuel_mpg_uk": costs.get("fuel_mpg_uk"),
            "diesel_gbp_per_litre": costs.get("diesel_gbp_per_litre"),
            "fuel_assumption_source": costs.get("fuel_assumption_source"),
            "cost_breakdown": {key: str(costs[key]) if costs.get(key) is not None else None
                for key in ("materials_gbp", "labour_gbp", "travel_gbp", "equipment_gbp",
                            "consumables_gbp", "marketing_gbp", "total_cost_gbp")},
            "costs_provisional": costs.get("cost_inputs_provisional", True),
            "requires_owner_review": result.requires_approval,
            "warning": "Read-only estimate from the authoritative price engine. No quotation, booking, email or payment was created."}
