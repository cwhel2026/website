"""Planning economics only: no spend authorisation or inferred actual profit."""
from decimal import Decimal, InvalidOperation


def acquisition_limits(contribution_gbp, retained_contribution_gbp, booking_rate):
    """Booking rate is a fraction, not a percentage; inputs must be owner-approved estimates."""
    try:
        contribution, retained, rate = map(lambda x: Decimal(str(x)), (
            contribution_gbp, retained_contribution_gbp, booking_rate))
        if not all(x.is_finite() for x in (contribution, retained, rate)):
            raise ValueError
        if contribution < 0 or retained < 0 or not 0 < rate <= 1:
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        return {"ready": False, "reason": "Valid contribution, retention target and booking rate required"}
    allowable = max(Decimal("0"), contribution - retained)
    return {
        "ready": True,
        "break_even_booking_cost_gbp": str(contribution.quantize(Decimal(".01"))),
        "target_max_booking_cost_gbp": str(allowable.quantize(Decimal(".01"))),
        "target_max_enquiry_cost_gbp": str((allowable * rate).quantize(Decimal(".01"))),
        "basis": "Planning assumptions, not measured campaign profit; no spending authorised.",
    }
