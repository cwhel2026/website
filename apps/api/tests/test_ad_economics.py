from app.services.marketing.ad_economics import acquisition_limits


def test_target_costs():
    result = acquisition_limits(250, 175, ".25")
    assert result["target_max_booking_cost_gbp"] == "75.00"
    assert result["target_max_enquiry_cost_gbp"] == "18.75"


def test_no_margin_for_ads():
    assert acquisition_limits(100, 150, ".25")["target_max_booking_cost_gbp"] == "0.00"


def test_invalid_assumptions():
    for rate in ("NaN", 0, 25, -1):
        assert not acquisition_limits(250, 175, rate)["ready"]
