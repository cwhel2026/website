from app.services.finance.telegram_finance import format_arthur_briefing


def test_unknown_finance_is_not_zero():
    report = {"records": [], "transactions_truncated": False, "invoices_truncated": False}
    result = format_arthur_briefing(report, {}, [])
    assert "Unavailable" in result
    assert "£0" not in result
    assert "does not confirm statutory compliance" in result


def test_briefing_reports_candidates_and_actions():
    report = {"records": [{"status": "reference_candidate"}], "transactions_truncated": True, "invoices_truncated": False}
    result = format_arthur_briefing(report, {"recommended_reserve_gbp": 120}, [{"title": "Verify accounts", "when": "Today", "how": "Check official records"}])
    assert "Reference candidates: 1" in result
    assert "Limited sample" in result
    assert "£120.00" in result
    assert "Check official records" in result
