from decimal import Decimal as D
from app.services.finance.job_actuals import actuals_row


def test_missing_costs_are_not_zero():
    row = actuals_row("J1", "PR", D("500"), D("200"), D("500"), D("50"), {})
    assert row["estimated_cost_gbp"] == D("300")
    assert row["recorded_gross_costs_gbp"] is None
    assert row["partial_net_revenue_less_gross_costs_gbp"] is None
    assert row["realised_profit_gbp"] is None


def test_partial_costs_not_realised_profit():
    row = actuals_row("J1", "PR", D("500"), D("200"), D("500"), D("50"), {"materials": D("100")})
    assert row["partial_net_revenue_less_gross_costs_gbp"] == D("400")
    assert row["missing_cost_categories"] == ["fuel"]
    assert row["recorded_invoice_payments_gbp"] == D("50")
    assert not row["cost_completeness_verified"]
    assert row["realised_profit_gbp"] is None
