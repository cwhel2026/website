from app.services.marketing.optimisation import review_campaigns


def platform(**extra):
    return {"ok": True, "account_currency": "GBP", "campaigns": [
        {"campaign_id": "123", "clicks": 150, "spend_account_currency": "40"}], **extra}


def test_missing_tracking_never_authorises_spend():
    result = review_campaigns(platform(), {"campaigns": []})
    assert result["campaigns"][0]["review_action"] == "verify_tracking"
    assert not result["spend_changes_authorised"]


def test_duplicate_campaign_mapping_is_not_credited():
    c = {"external_campaign_id": "123", "verified_linked_enquiries": 5}
    assert review_campaigns(platform(), {"campaigns": [c, c]})["campaigns"][0]["crm_linked_enquiries"] is None


def test_truncated_platform_rejected():
    assert not review_campaigns(platform(possibly_truncated=True), {})["ready"]


def test_no_leads_triggers_review_not_budget_change():
    c = {"external_campaign_id": "123", "verified_linked_enquiries": 0}
    row = review_campaigns(platform(), {"campaigns": [c]})["campaigns"][0]
    assert row["review_action"] == "review_tracking_offer_and_landing_page"
    assert row["budget_change_gbp"] is None
