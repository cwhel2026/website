from typing import Annotated
from datetime import UTC, datetime

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_admin
from app.database import get_db
from app.models.crm import Customer, Enquiry, OwnerFollowUp, PipelineStage
from app.models.user import User
from app.schemas.crm import CallbackOutcomeIn, CustomerOut, EnquiryCreate, EnquiryOut
from app.services.customer_records import ensure_property, upsert_customer
from app.services.territory_lookup import resolve_territory_for_postcode

router = APIRouter(prefix="/crm", tags=["crm"])


@router.get("/customers", response_model=list[CustomerOut])
async def list_customers(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    search: str = Query(default="", max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=200),
) -> list[Customer]:
    query = select(Customer)
    if search.strip():
        term = search.strip()
        query = query.where(or_(Customer.full_name.icontains(term, autoescape=True),
                               Customer.email.icontains(term, autoescape=True),
                               Customer.phone.icontains(term, autoescape=True)))
    result = await db.execute(query.order_by(Customer.created_at.desc(), Customer.id).offset(offset).limit(limit))
    return list(result.scalars().all())


@router.get("/enquiries", response_model=list[EnquiryOut])
async def list_enquiries(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=200),
) -> list[Enquiry]:
    result = await db.execute(select(Enquiry).order_by(Enquiry.created_at.desc(), Enquiry.id).offset(offset).limit(limit))
    return list(result.scalars().all())


@router.post("/enquiries", response_model=EnquiryOut)
async def create_enquiry(
    body: EnquiryCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> Enquiry:
    customer = await upsert_customer(
        db,
        email=body.customer.email,
        phone=body.customer.phone,
        full_name=body.customer.full_name,
        consent_marketing=body.customer.consent_marketing,
        consent_service_messages=body.customer.consent_service_messages,
        source=body.customer.source,
        campaign=body.campaign or body.customer.campaign,
    )
    territory = await resolve_territory_for_postcode(
        db, body.property.postcode, body.property.town
    )
    prop = await ensure_property(
        db,
        customer=customer,
        address_line1=body.property.address_line1,
        address_line2=body.property.address_line2,
        town=body.property.town,
        postcode=body.property.postcode,
        territory_id=territory.id if territory else None,
    )
    enquiry = Enquiry(
        customer_id=customer.id,
        property_id=prop.id if prop else None,
        surface_type=body.surface_type,
        message=body.message,
        stage=PipelineStage.NEW_ENQUIRY,
        utm_campaign=body.campaign or body.customer.campaign,
        utm_source=body.customer.source,
    )
    db.add(enquiry)
    await db.commit()
    await db.refresh(enquiry)
    return enquiry


@router.patch("/enquiries/{enquiry_id}/callback", response_model=EnquiryOut)
async def record_callback_outcome(
    enquiry_id: UUID,
    body: CallbackOutcomeIn,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> Enquiry:
    enquiry = await db.get(Enquiry, enquiry_id, with_for_update=True)
    if enquiry is None or enquiry.intention != "callback_requested":
        raise HTTPException(status_code=404, detail="Callback request not found")
    enquiry.callback_status = "completed" if body.completed else "open"
    enquiry.callback_outcome = body.outcome.strip()
    tasks = (await db.execute(select(OwnerFollowUp).where(OwnerFollowUp.enquiry_id == enquiry.id, OwnerFollowUp.kind == "callback_requested").with_for_update())).scalars().all()
    for task in tasks:
        task.status = "completed" if body.completed else "open"
        task.completed_at = datetime.now(UTC) if body.completed else None
    await db.commit()
    await db.refresh(enquiry)
    return enquiry

@router.get("/follow-ups")
async def list_due_followups(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> list[dict]:
    result = await db.execute(
        select(OwnerFollowUp, Enquiry, Customer)
        .join(Enquiry, Enquiry.id == OwnerFollowUp.enquiry_id)
        .join(Customer, Customer.id == Enquiry.customer_id)
        .where(OwnerFollowUp.status == "open", Enquiry.is_test.is_(False), Customer.is_test.is_(False))
        .order_by(OwnerFollowUp.due_at.asc().nulls_last())
        .limit(100)
    )
    return [{
        "id": str(task.id), "kind": task.kind, "title": task.title,
        "due_at": task.due_at.isoformat() if task.due_at else None,
        "customer_name": customer.full_name,
        "draft": followup_draft(task.kind) if customer.consent_service_messages else None,
        "service_messages_allowed": customer.consent_service_messages,
        "requires_owner_review": True,
    } for task, enquiry, customer in result.all()]


def followup_draft(kind: str) -> str:
    if kind == "ready_to_book":
        return "Thanks for your interest in SurfaceCoat. We'd like to discuss a suitable appointment for your property. No appointment has been reserved yet."
    if kind == "callback_requested":
        return "Thanks for requesting a callback from SurfaceCoat. Please let us know a convenient time to speak."
    return "Thanks for your enquiry with SurfaceCoat. Please let us know if you have any questions about your estimate."


from pydantic import BaseModel, EmailStr, Field
from fastapi import Request
from sqlalchemy import text
from app.rate_limit import limiter
from app.models.service import SurfaceType
from app.services.notifications.outbox import enqueue_notification


class MeasuringVisitRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str = Field(min_length=8, max_length=40)
    address_line1: str = Field(min_length=3, max_length=255)
    town: str = Field(default="", max_length=120)
    postcode: str = Field(min_length=3, max_length=12)
    surface_type: SurfaceType


@router.post("/measuring-visits")
@limiter.limit("5/minute")
async def request_measuring_visit(
    request: Request, body: MeasuringVisitRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    if sum(ch.isdigit() for ch in body.phone) < 8:
        raise HTTPException(status_code=422, detail="Please enter a valid telephone number")
    territory = await resolve_territory_for_postcode(db, body.postcode, body.town)
    if territory is None:
        raise HTTPException(status_code=422, detail="Please contact us to check coverage")
    # Serialize repeat submissions for this mailbox; no customer data returned.
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": str(body.email).lower()})
    customer = await db.scalar(select(Customer).where(func.lower(Customer.email) == str(body.email).lower()))
    if customer is None:
        customer = await upsert_customer(db, email=str(body.email), phone=body.phone,
            full_name=body.full_name, source="website")
    prop = await ensure_property(db, customer=customer, address_line1=body.address_line1,
        address_line2=None, town=body.town, postcode=body.postcode, territory_id=territory.id)
    existing = await db.scalar(select(Enquiry.id).where(Enquiry.customer_id == customer.id,
        Enquiry.property_id == prop.id, Enquiry.intention == "measuring_visit_requested",
        Enquiry.stage == PipelineStage.NEW_ENQUIRY).limit(1))
    if existing:
        await db.commit()
        return {"received": True}
    enquiry = Enquiry(customer_id=customer.id, property_id=prop.id, surface_type=body.surface_type,
        intention="measuring_visit_requested", stage=PipelineStage.NEW_ENQUIRY,
        callback_phone=body.phone, message="Customer needs a measuring visit before quotation.",
        utm_source="website", email_delivery="queued")
    db.add(enquiry)
    await db.flush()
    db.add(OwnerFollowUp(enquiry_id=enquiry.id, customer_id=customer.id,
        kind="measuring_visit_requested", title="Contact customer to arrange measuring visit",
        due_at=datetime.now(UTC)))
    subject = "Your SurfaceCoat measuring visit request"
    message = "Thank you for requesting a measuring visit. Our team will contact you to agree a suitable date. No visit is booked yet."
    await enqueue_notification(db, channel="workspace_email", category="measuring_visit_acknowledgement",
        title=subject, body=message, dedupe_key=f"measuring-email:{enquiry.id}",
        payload={"recipient": str(body.email), "subject": subject, "body": message, "enquiry_id": str(enquiry.id)})
    alert = await enqueue_notification(db, channel="telegram", category="measuring_visit",
        title="New measuring visit request", body="\n".join([body.full_name, body.phone, str(body.email),
        body.address_line1, body.town, body.postcode, body.surface_type.value,
        "Contact customer to arrange a visit. No quotation or booking yet."]),
        dedupe_key=f"measuring-telegram:{enquiry.id}")
    enquiry.telegram_outbox_id = alert.id
    await db.commit()
    return {"received": True}
