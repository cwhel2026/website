"""Transactional acknowledgements, committed with the customer's saved request."""
from decimal import Decimal

from sqlalchemy import select

from app.models.notifications import NotificationOutbox
from app.services.notifications.outbox import enqueue_notification


def acknowledgement_text(*, name, reference, postcode, service, area, total, breakdown, intention):
    introduction = {
        "ready_to_book": "We've received your booking request. Our team will contact you to agree the final details and arrange a suitable date.",
        "callback_requested": "We've received your request for a call. Our team will contact you to discuss your estimate and next steps.",
        "flexible_booking": "We've received your flexible booking request. We'll contact you to discuss dates when we're working in your area and agree any additional saving.",
        "repair_review_requested": "We've received your repair review request. Your quotation already includes a repair allowance. We'll review photographs and confirm whether any additional repair costs are necessary.",
        "estimate_requested": "Thank you for requesting your SurfaceCoat estimate. Here is a copy for your records.",
    }[intention]
    photo_guidance = []
    if intention in {"ready_to_book", "repair_review_requested", "flexible_booking"}:
        photo_guidance = ["", "Please send a photograph of the whole driveway and close-ups of any damage. Include your quotation reference. You can reply to this email with photographs, or use the messaging options shown after submitting your enquiry.", ""]
    discount = breakdown.get("volume_discount") or {}
    repair = breakdown.get("repair_allowance") or {}
    lines = [f"Hello {name},", "", introduction, "", f"Reference: {reference}",
             f"Service: {service}", f"Property postcode: {postcode}", f"Surface area: {area} m²"]
    if Decimal(str(discount.get("percent", 0))) > 0:
        lines += [f"Restoration before area discount: £{Decimal(str(discount['original_gbp'])):,.2f}",
                  f"Area discount: {discount['percent']}% (saving £{Decimal(str(discount.get('saving_gbp', 0))):,.2f})",
                  f"Discounted restoration: £{Decimal(str(discount['final_gbp'])):,.2f}"]
    if Decimal(str(repair.get("provisional_gbp", 0))) > 0:
        lines += [f"Included repair allowance (subject to review): £{Decimal(str(repair['provisional_gbp'])):,.2f}"]
    lines += [f"Total quotation: £{Decimal(str(total)):,.2f}", "",
              "This email acknowledges your request. It is not a confirmed appointment or a fixed repair quotation.",
              "Any additional repair costs will be discussed and agreed with you before booking. Coating dates depend on suitable weather and surface conditions.",
              "", "You can reply to this email with any questions.", "", "SurfaceCoat Ltd", "Restore. Protect. Transform."]
    lines[-3:-3] = photo_guidance
    return "\n".join(lines)


async def queue_acknowledgement(db, *, quotation, enquiry, customer, prop, service, breakdown):
    from app.services.quote_conversion import INTENTIONS
    if enquiry.intention not in INTENTIONS or quotation.is_test or enquiry.is_test or customer.is_test:
        return None
    key = f"customer-request:{enquiry.id}:{enquiry.intention}"
    existing = await db.scalar(select(NotificationOutbox).where(NotificationOutbox.dedupe_key == key))
    if existing:
        return existing  # Never revive an uncertain or delivered email on a repeated submission.
    body = acknowledgement_text(name=customer.full_name, reference=quotation.reference,
        postcode=prop.postcode, service=service.name, area=quotation.total_area_sqm,
        total=quotation.total_inc_vat_gbp, breakdown=breakdown, intention=enquiry.intention)
    subject = f"Your SurfaceCoat request — {quotation.reference}"
    row = await enqueue_notification(db, channel="workspace_email", category="quotation_acknowledgement",
        title=subject, body=body, dedupe_key=key, payload={"recipient": customer.email,
        "subject": subject, "body": body, "enquiry_id": str(enquiry.id),
        "quotation_id": str(quotation.id), "intention": enquiry.intention}, max_attempts=8)
    enquiry.email_delivery = "queued"
    return row
