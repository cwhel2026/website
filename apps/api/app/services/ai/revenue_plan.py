"""Explicit revenue scenarios, not forecasts or spending authority."""
from decimal import Decimal, InvalidOperation, ROUND_CEILING

def revenue_plan(args):
    try:
        target, booked, value, conversion, days, days_per_job, margin = (
            Decimal(str(args[k])) for k in ("target_gbp", "booked_gbp", "average_job_gbp", "quote_conversion_percent", "available_days", "days_per_job", "contribution_percent"))
        if not all(x.is_finite() for x in (target, booked, value, conversion, days, days_per_job, margin)):
            raise ValueError()
        if target <= 0 or booked < 0 or value <= 0 or not 0 < conversion <= 100 or days < 0 or days_per_job <= 0 or not 0 <= margin <= 100:
            raise ValueError()
    except (KeyError, InvalidOperation, ValueError, TypeError):
        return {"error": "Provide valid explicit planning assumptions; do not invent missing inputs."}
    gap = max(Decimal(0), target-booked)
    jobs = int((gap/value).to_integral_value(rounding=ROUND_CEILING))
    quotes = int((Decimal(jobs)*100/conversion).to_integral_value(rounding=ROUND_CEILING))
    required_days = jobs*days_per_job
    return {"target_gbp": str(target), "booked_gbp": str(booked), "remaining_revenue_gbp": str(gap),
        "additional_jobs": jobs, "additional_quotes": quotes, "required_working_days": str(required_days),
        "capacity_feasible_under_assumptions": required_days <= days,
        "additional_estimated_contribution_gbp": str((jobs*value*margin/100).quantize(Decimal("0.01"))),
        "authorised_spend_gbp": "0", "basis": "Scenario using explicit inputs, not verified bookings, net profit or forecast.",
        "assignments": {"Olivia": f"Prepare acquisition plan for {quotes} additional qualified quotations.",
            "Arthur": "Validate job value, contribution assumptions and affordability before proposing spend.",
            "Alex": "Validate remaining diary capacity including both visits, travel and weather buffers."}}
