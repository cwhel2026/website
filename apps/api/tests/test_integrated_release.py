from app.routers.regional_ops import router
from app.services.telegram.command_centre import command_keyboard, readable_report
from app.services.marketing.optimisation import review_campaigns
from app.services.ai.employee_experience import experience_row
from app.services.finance.job_actuals import actuals_row
from app.services.job_clustering import nearby_pairs


def test_all_regional_reports_registered_together():
    paths = {route.path for route in router.routes}
    assert {"/regional/outcomes", "/regional/job-clustering",
        "/regional/employee-experience/{department}", "/regional/job-actuals"} <= paths


def test_empty_business_data_does_not_invent_results():
    assert nearby_pairs([]) == []
    assert not review_campaigns({"ok": False}, {})["ready"]
    assert actuals_row("J", None, None, None, None, None, {})["realised_profit_gbp"] is None
    assert "None recorded" in readable_report("TEST", {"jobs": []})
    assert command_keyboard()["keyboard"]
