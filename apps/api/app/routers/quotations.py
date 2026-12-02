import json
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth import get_current_admin, get_current_admin_writer
from app.database import get_db
from app.models.crm import Enquiry, PipelineStage
from app.models.quotation import Quotation, QuotationCalculation, QuotationStatus
from app.models.jobs import Job
from app.services.audit import record_audit
from app.services.approval_service import ensure_quotation_approval
from app.models.quotation_photo import QuotePhoto, QuotePhotoSet
from app.models.user import User
from app.rate_limit import limiter
from pydantic import BaseModel
from decimal import Decimal
from app.schemas.quotation import (
    InstantQuotationRequest,
    ProvisionalQuotationOut,
    ProvisionalQuotationRequest,
    PublicQuotationOut,
    QuotationSectionOut,
    QuotationOut,
    QuotationSubmitRequest,
)
from app.services.quotation_persist import load_active_service, persist_submitted_quotation
from app.services.quotation_travel import routing_configuration_status
from app.services.quote_conversion import (
    CUSTOMER_HEADING,
    confirmation_steps,
    customer_next_steps,
    follow_up_customer_request,
    validate_conversion_request,
)
from app.services.quotation_workflow import (
    CUSTOMER_NOTE,
    REPAIRS_NOTE,
    customer_package,
    priced_at_now,
    price_quotation_inputs,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/quotations", tags=["quotations"])


@router.get("/routing-status")
async def quotation_routing_status(
    _: Annotated[User, Depends(get_current_admin)],
) -> dict:
    """Owner-only configuration diagnostic, never customer-visible."""
    return routing_configuration_status()


@router.post("/provisional", response_model=ProvisionalQuotationOut)
@limiter.limit("20/minute")
async def calculate_provisional_quotation(
    request: Request,
    body: ProvisionalQuotationRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ProvisionalQuotationOut:
    """Anonymous pricing only — does not create customers, properties or quotations."""
    service = await load_active_service(db, body.service_slug)
    try:
        pricing, fingerprint, supported, unsupported_reason, territory = await price_quotation_inputs(
            db,
            service=service,
            surface_type=body.surface_type,
            surface_condition=body.surface_condition,
            sections_raw=body.sections,
            requires_washing=body.requires_washing,
            customer_washed_already=body.customer_washed_already,
            postcode=body.postcode,
            town=body.town,
            pricing_tier=body.pricing_tier,
        )
    except ValueError as exc:
        message = str(exc)
        status = 422 if "not configured" in message else 503
        raise HTTPException(status_code=status, detail=message) from exc
    package = customer_package(
        requires_washing=body.requires_washing,
        customer_washed_already=body.customer_washed_already,
        requires_coating=bool(service.requires_coating),
        service_slug=service.slug,
    )
    out = ProvisionalQuotationOut(
        input_fingerprint=fingerprint,
        priced_at=priced_at_now(),
        covered=territory is not None and pricing is not None,
        territory_name=territory.name if territory else None,
        surface_supported=supported,
        unsupported_reason=unsupported_reason,
        customer_note=package["customer_note"],
        repairs_note=package["repairs_note"],
        included=package["included"],
        visits=package["visits"],
    )
    if pricing is None:
        return out
    discount = pricing.breakdown.get("volume_discount", {})
    out.original_total_gbp = Decimal(str(discount.get("original_gbp", pricing.total_inc_vat_gbp)))
    out.discount_percent = Decimal(str(discount.get("percent", 0)))
    out.discount_saving_gbp = Decimal(str(discount.get("saving_gbp", 0)))
    out.requires_review = pricing.requires_approval
    out.travel_estimated = bool(pricing.breakdown.get("travel_estimated"))
    out.total_area_sqm = pricing.total_area_sqm
    out.restoration_discounted_gbp = Decimal(str(discount.get("final_gbp", pricing.total_inc_vat_gbp)))
    repair = pricing.breakdown.get("repair_allowance", {})
    out.repair_allowance_gbp = Decimal(str(repair.get("provisional_gbp", 0)))
    out.repair_condition_label = repair.get("condition_label") if body.surface_type.value == "tarmac" else None
    out.total_gbp = pricing.total_inc_vat_gbp
    out.vat_applied = pricing.vat_charged
    try:
        from app.services.anonymous_pricing import record_pricing_event
        async with db.begin_nested():
            await record_pricing_event(db, body, out, pricing)
        await db.commit()
    except Exception:
        logger.exception("Anonymous pricing event could not be recorded")
        await db.rollback()
    try:
        from app.services.quote_journey import issue_journey
        async with db.begin_nested():
            token = await issue_journey(db, fingerprint, body.postcode.upper().replace(" ", "")[:-3], service.slug)
        await db.commit()
        out.journey_token = token
    except Exception:
        logger.exception("Quote journey tracking unavailable")
        await db.rollback()
    return out


@router.post("/submit", response_model=PublicQuotationOut)
@limiter.limit("12/minute")
async def submit_quotation(
    request: Request,
    body: QuotationSubmitRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicQuotationOut:
    validate_conversion_request(body)
    # A quotation request is itself permission to reply about this job.
    # Marketing consent stays optional and is never required.
    body.consent_service_messages = True
    saved, enquiry, created, photo_token = await persist_submitted_quotation(
        db,
        body,
        input_fingerprint=body.input_fingerprint,
        idempotency_key=body.idempotency_key,
    )
    service = await load_active_service(db, body.service_slug)
    package = customer_package(
        requires_washing=body.requires_washing,
        customer_washed_already=body.customer_washed_already,
        requires_coating=bool(service.requires_coating),
        service_slug=service.slug,
    )
    if enquiry is not None and created:
        try:
            await follow_up_customer_request(
                db,
                quotation_id=saved.id,
                enquiry=enquiry,
                body=body,
                included=[item["title"] for item in package["included"]],
                two_stage=len(package["visits"]) > 1,
                photo_token=photo_token,
            )
            enquiry = await db.get(Enquiry, enquiry.id)
        except Exception:
            logger.exception("Follow-up after quotation %s failed; enquiry is still saved", saved.reference)
            await db.rollback()
            enquiry = await db.get(Enquiry, enquiry.id)
    email_status = enquiry.email_delivery if enquiry is not None else "not_requested"
    photo_set = await db.scalar(select(QuotePhotoSet).where(QuotePhotoSet.token == photo_token))
    photos_attached = False
    repair_review = False
    if photo_set is not None:
        photo_count = await db.scalar(
            select(func.count()).select_from(QuotePhoto).where(QuotePhoto.set_id == photo_set.id)
        )
        photos_attached = bool(photo_count)
        repair_review = bool(photo_set.review_required)
    return PublicQuotationOut(
        id=saved.id,
        reference=saved.reference,
        status=saved.status,
        surface_type=saved.surface_type,
        surface_condition=saved.surface_condition,
        total_area_sqm=saved.total_area_sqm,
        total_gbp=saved.total_inc_vat_gbp,
        original_total_gbp=Decimal(str((saved.breakdown or {}).get("volume_discount", {}).get("original_gbp", saved.total_inc_vat_gbp))),
        discount_percent=Decimal(str((saved.breakdown or {}).get("volume_discount", {}).get("percent", 0))),
        discount_saving_gbp=Decimal(str((saved.breakdown or {}).get("volume_discount", {}).get("saving_gbp", 0))),
        restoration_discounted_gbp=Decimal(str((saved.breakdown or {}).get("volume_discount", {}).get("final_gbp", saved.total_inc_vat_gbp))),
        repair_allowance_gbp=Decimal(str((saved.breakdown or {}).get("repair_allowance", {}).get("provisional_gbp", 0))),
        repair_condition_label=(saved.breakdown or {}).get("repair_allowance", {}).get("condition_label") if body.surface_type.value == "tarmac" else None,
        vat_applied=saved.vat_charged,
        travel_estimated=bool(saved.breakdown and saved.breakdown.get("travel_estimated")),
        customer_note=CUSTOMER_NOTE,
        repairs_note=REPAIRS_NOTE,
        included=package["included"],
        visits=package["visits"],
        created_at=saved.created_at,
        sections=[QuotationSectionOut.model_validate(section) for section in saved.sections],
        intention=enquiry.intention if enquiry and enquiry.intention else body.intention,
        appointment_confirmed=False,
        email_sent=email_status == "sent",
        email_status=email_status,
        telegram_notified=bool(enquiry.telegram_notified) if enquiry is not None else False,
        confirmation_heading=CUSTOMER_HEADING,
        next_steps=customer_next_steps(
            enquiry,
            [],
            email=body.email,
            photos_attached=photos_attached,
            repair_review=repair_review,
        )
        if enquiry is not None
        else "",
        next_step_items=confirmation_steps(enquiry) if enquiry is not None else [],
        suggested_windows=[],
        photos_attached=photos_attached,
        photo_later_path=f"/quote/photos/{photo_token}",
    )


@router.post("/instant", response_model=PublicQuotationOut)
@limiter.limit("4/minute")
async def create_instant_quotation(
    request: Request,
    body: InstantQuotationRequest,
    _: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicQuotationOut:
    """Deprecated for public use — owner-only escape hatch; website must use /provisional then /submit."""
    raise HTTPException(
        status_code=410,
        detail="This endpoint is retired for public clients. Use /quotations/provisional then /quotations/submit.",
    )


@router.get("", response_model=list[QuotationOut])
async def list_quotations(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> list[QuotationOut]:
    result = await db.execute(
        select(Quotation)
        .options(selectinload(Quotation.sections), selectinload(Quotation.calculations))
        .order_by(Quotation.created_at.desc())
        .limit(200)
    )
    rows: list[QuotationOut] = []
    for q in result.scalars().all():
        out = QuotationOut.model_validate(q)
        if q.calculations:
            latest = max(q.calculations, key=lambda calc: calc.version)
            out.breakdown = json.loads(latest.breakdown_json)
        rows.append(out)
    return rows


@router.get("/anonymous-pricing")
async def anonymous_pricing_activity(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> dict:
    from app.models.notifications import NotificationOutbox
    rows = (await db.scalars(select(NotificationOutbox).where(
        NotificationOutbox.category == "anonymous_pricing"
    ).order_by(NotificationOutbox.created_at.desc()).limit(200))).all()
    return {"events": [{"created_at": row.created_at.isoformat(),
                        **json.loads(row.payload_json).get("pricing_event", {})}
                       for row in rows], "limit": 200,
            "basis": "Deduplicated anonymous calculations, not unique visitors or enquiries"}


@router.get("/{quotation_id}", response_model=QuotationOut)
async def get_quotation(
    quotation_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> QuotationOut:
    result = await db.execute(
        select(Quotation)
        .options(selectinload(Quotation.sections))
        .where(Quotation.id == quotation_id)
    )
    q = result.scalar_one_or_none()
    if q is None:
        raise HTTPException(status_code=404, detail="Quotation not found")
    calc = await db.execute(
        select(QuotationCalculation)
        .where(QuotationCalculation.quotation_id == quotation_id)
        .order_by(QuotationCalculation.version.desc())
        .limit(1)
    )
    calc_row = calc.scalar_one_or_none()
    out = QuotationOut.model_validate(q)
    if calc_row:
        out.breakdown = json.loads(calc_row.breakdown_json)
    return out

class ManualVolumeDiscountIn(BaseModel):
    discount_percent: Decimal
    reason: str

    @staticmethod
    def _money(value: Decimal) -> Decimal:
        from decimal import ROUND_HALF_UP
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@router.patch("/{quotation_id}/volume-discount")
async def manually_override_quotation_volume_discount(
    quotation_id: UUID,
    body: ManualVolumeDiscountIn,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_admin_writer)],
) -> dict:
    """Owner-only override of unaccepted prices; never adjusts paid jobs.

    Uses the original price snapshot, so retrying or changing the percentage
    cannot accidentally apply two discounts.
    """
    percent = body.discount_percent
    if not percent.is_finite() or not Decimal("0") <= percent <= Decimal("25") or (
        percent != percent.quantize(Decimal("0.01"))
    ):
        raise HTTPException(422, "Discount percentage must be 0–25 with at most 2 decimal places")
    if not 5 <= len(body.reason.strip()) <= 500:
        raise HTTPException(422, "Please provide a reason between 5 and 500 characters")
    quotation = await db.get(Quotation, quotation_id, with_for_update=True)
    if quotation is None:
        raise HTTPException(404, "Quotation not found")
    if quotation.is_test or quotation.status not in (QuotationStatus.PROVISIONAL, QuotationStatus.PENDING_APPROVAL):
        raise HTTPException(409, "Only genuine unaccepted quotations can be changed")
    if quotation.vat_charged:
        raise HTTPException(409, "VAT-registered quotations require an accounting-reviewed amendment")
    if await db.scalar(select(Job.id).where(Job.quotation_id == quotation.id)):
        raise HTTPException(409, "Quotation already linked to a job; cannot change customer price")
    calc = await db.scalar(select(QuotationCalculation)
                           .where(QuotationCalculation.quotation_id == quotation.id)
                           .order_by(QuotationCalculation.version.desc()).limit(1)
                           .with_for_update())
    if calc is None:
        raise HTTPException(409, "Quotation has no saved pricing calculation")
    breakdown = json.loads(calc.breakdown_json)
    old_discount = breakdown.get("volume_discount") or {}
    original = Decimal(str(old_discount.get("original_gbp", quotation.total_inc_vat_gbp)))
    saving = ManualVolumeDiscountIn._money(original * percent / Decimal("100"))
    # Discounts apply to restoration only. Preserve the separate repair line.
    repair = breakdown.get("repair_allowance") or {}
    repair_amount = Decimal(str(repair.get("revised_gbp", repair.get("provisional_gbp", 0))))
    new_restoration = original - saving
    new_total = new_restoration + repair_amount
    old_total = quotation.total_inc_vat_gbp
    if new_total == old_total and Decimal(str(old_discount.get("percent", 0))) == percent:
        return {"quotation_id": str(quotation.id), "original_gbp": str(original),
                "discount_percent": str(percent), "saving_gbp": str(saving),
                "final_gbp": str(new_total), "unchanged": True}
    costs = breakdown.get("costs") or {}
    previous_marketing = Decimal(str(costs.get("marketing_gbp", 0)))
    previous_total_costs = Decimal(str(costs.get("total_cost_gbp", 0)))
    marketing_percent = Decimal(str(old_discount.get("marketing_percent", 5)))
    new_marketing = ManualVolumeDiscountIn._money(new_total * marketing_percent / Decimal("100"))
    total_cost = previous_total_costs - previous_marketing + new_marketing
    new_profit = new_total - total_cost
    margin = new_profit / new_total if new_total else Decimal("0")
    target_margin = Decimal(str(breakdown.get("min_margin_required", "0.50")))
    if target_margin > 1:
        target_margin /= 100
    quotation.total_inc_vat_gbp = new_total
    quotation.subtotal_ex_vat_gbp = new_total
    quotation.vat_gbp = Decimal("0")
    quotation.estimated_contribution_gbp = ManualVolumeDiscountIn._money(new_profit)
    quotation.meets_minimum_margin = margin >= target_margin
    quotation.requires_approval = True
    quotation.status = QuotationStatus.PENDING_APPROVAL
    costs.update(marketing_gbp=float(new_marketing), total_cost_gbp=float(total_cost),
                 estimated_profit_gbp=float(new_profit),
                 estimated_profit_margin_percent=float(margin * 100))
    breakdown["costs"] = costs
    breakdown["margin_ratio"] = float(margin)
    if breakdown.get("estimated_working_days"):
        days = Decimal(str(breakdown["estimated_working_days"]))
        breakdown["estimated_profit_per_working_day_gbp"] = float(ManualVolumeDiscountIn._money(new_profit / days))
    breakdown["customer_total_gbp"] = float(new_total)
    breakdown["volume_discount"] = {
        **old_discount, "original_gbp": float(original),
        "percent": float(percent), "saving_gbp": float(saving),
        "final_gbp": float(new_restoration),
        "below_target_margin": margin < target_margin,
        "manual_override": True, "marketing_percent": float(marketing_percent),
    }
    previous_version = calc.version
    db.add(QuotationCalculation(quotation_id=quotation.id, version=previous_version + 1,
                                breakdown_json=json.dumps(breakdown)))
    await ensure_quotation_approval(db, quotation)
    await record_audit(db, actor_type="user", actor_id=str(user.id),
                       action="quotation.volume_discount_override",
                       entity_type="quotation", entity_id=str(quotation.id),
                       detail={"old_total_gbp": str(old_total), "original_gbp": str(original),
                               "discount_percent": str(percent), "final_gbp": str(new_total),
                               "reason": body.reason.strip(), "calculation_version": previous_version + 1})
    await db.commit()
    return {"quotation_id": str(quotation.id), "original_gbp": str(original),
            "discount_percent": str(percent), "saving_gbp": str(saving),
            "final_gbp": str(new_total), "requires_approval": True, "unchanged": False}


class RepairPriceRevisionIn(BaseModel):
    repair_price_gbp: Decimal
    reason: str
    fixed_price: bool = False


@router.patch("/{quotation_id}/repair-price")
async def revise_repair_price(
    quotation_id: UUID,
    body: RepairPriceRevisionIn,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_admin_writer)],
) -> dict:
    """Owner-only repair revision. Never sends a customer message or creates a job."""
    if not body.repair_price_gbp.is_finite() or not Decimal("0") <= body.repair_price_gbp <= Decimal("100000"):
        raise HTTPException(422, "Enter a valid repair amount in pounds and pence")
    amount = ManualVolumeDiscountIn._money(body.repair_price_gbp)
    if (not body.repair_price_gbp.is_finite() or body.repair_price_gbp < 0
            or body.repair_price_gbp > Decimal("100000")
            or body.repair_price_gbp != amount):
        raise HTTPException(422, "Enter a valid repair amount in pounds and pence")
    if not 5 <= len(body.reason.strip()) <= 500:
        raise HTTPException(422, "Please add a reason between 5 and 500 characters")
    quotation = await db.get(Quotation, quotation_id, with_for_update=True)
    if quotation is None:
        raise HTTPException(404, "Quotation not found")
    if (quotation.is_test or quotation.status not in
            (QuotationStatus.PROVISIONAL, QuotationStatus.PENDING_APPROVAL)):
        raise HTTPException(409, "Only unaccepted, genuine quotations may be amended")
    if await db.scalar(select(Job.id).where(Job.quotation_id == quotation.id)):
        raise HTTPException(409, "A job already exists for this quotation")
    calc = await db.scalar(
        select(QuotationCalculation)
        .where(QuotationCalculation.quotation_id == quotation.id)
        .order_by(QuotationCalculation.version.desc())
        .limit(1).with_for_update()
    )
    if calc is None:
        raise HTTPException(409, "No saved pricing calculation")
    breakdown = json.loads(calc.breakdown_json)
    repair = breakdown.get("repair_allowance") or {}
    if not repair:
        raise HTTPException(409, "Quotation has no provisional tarmac repair line")
    restoration = Decimal(str((breakdown.get("volume_discount") or {}).get(
        "final_gbp", quotation.total_inc_vat_gbp
    )))
    old_total = quotation.total_inc_vat_gbp
    new_total = ManualVolumeDiscountIn._money(restoration + amount)
    if quotation.vat_charged:
        rate = quotation.vat_rate_percent / Decimal("100")
        quotation.vat_gbp = ManualVolumeDiscountIn._money(
            new_total * rate / (Decimal("1") + rate)
        )
        quotation.subtotal_ex_vat_gbp = new_total - quotation.vat_gbp
    else:
        quotation.vat_gbp = Decimal("0")
        quotation.subtotal_ex_vat_gbp = new_total
    quotation.total_inc_vat_gbp = new_total
    quotation.requires_approval = True
    quotation.status = QuotationStatus.PENDING_APPROVAL
    repair.update({
        "revised_gbp": float(amount),
        "fixed_price_prepared": bool(body.fixed_price),
        "owner_revision_note": body.reason.strip(),
        "profit_estimates_exclude_repairs": True,
    })
    breakdown["repair_allowance"] = repair
    breakdown["customer_total_gbp"] = float(new_total)
    breakdown.setdefault("costs", {})["cost_inputs_provisional"] = True
    db.add(QuotationCalculation(
        quotation_id=quotation.id, version=calc.version + 1,
        breakdown_json=json.dumps(breakdown),
    ))
    await ensure_quotation_approval(db, quotation)
    await record_audit(
        db, actor_type="user", actor_id=str(user.id),
        action="quotation.repair_price_revised",
        entity_type="quotation", entity_id=str(quotation.id),
        detail={"previous_total_gbp": str(old_total), "new_total_gbp": str(new_total),
                "repair_price_gbp": str(amount), "fixed_price_prepared": body.fixed_price,
                "reason": body.reason.strip(), "version": calc.version + 1},
    )
    await db.commit()
    return {"quotation_id": str(quotation.id), "repair_price_gbp": str(amount),
            "total_gbp": str(new_total), "fixed_price_prepared": body.fixed_price,
            "requires_approval": True, "customer_contacted": False}


class AcceptQuotationIn(BaseModel):
    agreed_total_gbp: Decimal
    customer_confirmed: bool


@router.post("/{quotation_id}/accept")
async def accept_quotation(
    quotation_id: UUID,
    body: AcceptQuotationIn,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_admin_writer)],
) -> dict:
    q = await db.get(Quotation, quotation_id, with_for_update=True)
    if q is None:
        raise HTTPException(404, "Quotation not found")
    if q.is_test or q.status in (QuotationStatus.REJECTED, QuotationStatus.EXPIRED):
        raise HTTPException(409, "Quotation cannot be accepted")
    if not body.customer_confirmed or body.agreed_total_gbp != q.total_inc_vat_gbp:
        raise HTTPException(422, "Confirm customer agreement to the exact quotation total")
    if q.requires_approval:
        raise HTTPException(409, "Resolve internal pricing approval first")
    if q.status != QuotationStatus.ACCEPTED:
        calc = await db.scalar(select(QuotationCalculation).where(
            QuotationCalculation.quotation_id == q.id
        ).order_by(QuotationCalculation.version.desc()).limit(1))
        repair = (json.loads(calc.breakdown_json).get("repair_allowance") or {}) if calc else {}
        if Decimal(str(repair.get("revised_gbp", repair.get("provisional_gbp", 0)))) > 0 and not repair.get("fixed_price_prepared"):
            raise HTTPException(409, "Confirm the fixed repair price before accepting")
        await record_audit(db, actor_type="user", actor_id=str(user.id),
            action="quotation.customer_agreement_confirmed", entity_type="quotation",
            entity_id=q.id, detail={"agreed_total_gbp": str(q.total_inc_vat_gbp),
                                    "calculation_version": calc.version if calc else None})
        q.status = QuotationStatus.ACCEPTED
        if q.enquiry_id:
            enquiry = await db.get(Enquiry, q.enquiry_id)
            if enquiry:
                enquiry.stage = PipelineStage.QUOTE_ACCEPTED
    await db.commit()
    return {"id": str(q.id), "status": q.status.value}
