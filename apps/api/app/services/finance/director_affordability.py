"""Explicit scenario planning, not payroll calculation or payment authority."""
from decimal import Decimal

def affordability(cash, commitments, reserves, buffer, gross, employer_cost):
    values = [Decimal(str(x)) for x in (cash, commitments, reserves, buffer, gross, employer_cost)]
    if any(not x.is_finite() or x < 0 or x > 10000000 for x in values):
        raise ValueError("Invalid scenario amount")
    cash, commitments, reserves, buffer, gross, employer_cost = values
    available = cash - commitments - reserves - buffer
    cost = gross + employer_cost
    return {"available_before_salary_gbp": str(available), "employer_total_gbp": str(cost),
        "remaining_after_salary_gbp": str(available-cost), "scenario_fits": available >= cost,
        "payment_authorised": False, "verified_affordability": False,
        "basis": "Owner-supplied scenario. Cash must include reserved funds, commitments must exclude reserves and proposed payroll, and employer costs must come from payroll software. No net pay or tax calculated."}
