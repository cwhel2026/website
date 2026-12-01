from app.services.ai.telegram_context import reply_text, direct_cost_report


def test_reply_text_reads_original_caption():
    assert reply_text({"reply_to_message": {"caption": "Reference SC-20261201-5017"}}) == "Reference SC-20261201-5017"


def test_anonymous_report_does_not_invent_missing_costs():
    context = {"selected_notification": {"pricing_event": {
        "area_sqm": "31.5", "total_gbp": "410.00", "repair_allowance_gbp": "50",
        "estimated_cost_gbp": "150.96", "estimated_profit_gbp": "209.04",
    }}}
    report = direct_cost_report(context, "What is the cost breakdown?")
    assert "£410.00" in report
    assert "£209.04" in report
    assert "Individual historical cost components were not recorded" in report
    assert "AI cost: £0.00" in report
    assert direct_cost_report(context, "Change the cost breakdown") is None


def test_ambiguous_quotes_do_not_generate_direct_report():
    assert direct_cost_report({"matching_saved_quotations": [{}, {}]}, "cost breakdown") is None
