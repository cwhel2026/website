from app.services.ai.revenue_plan import revenue_plan

def test_revenue_gap_and_capacity():
    args = dict(target_gbp=10000, booked_gbp=2000, average_job_gbp=800, quote_conversion_percent=25, available_days=15, days_per_job=2, contribution_percent=40)
    result = revenue_plan(args)
    assert result["additional_jobs"] == 10
    assert result["additional_quotes"] == 40
    assert not result["capacity_feasible_under_assumptions"]
    assert result["authorised_spend_gbp"] == "0"

def test_missing_and_invalid_assumptions():
    assert "error" in revenue_plan({})
    assert "error" in revenue_plan(dict(target_gbp=10000, booked_gbp=0, average_job_gbp=0, quote_conversion_percent=25, available_days=15, days_per_job=2, contribution_percent=40))
