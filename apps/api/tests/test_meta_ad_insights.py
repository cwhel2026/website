from app.services.marketing.meta_campaign_insights import clean_ad_row


def test_link_metrics_distinct_from_all_clicks():
    row = clean_ad_row({"ad_id": "123", "spend": "20", "impressions": "1000", "clicks": "100", "inline_link_clicks": "25"})
    assert row["link_clicks"] == 25
    assert row["link_ctr_percent"] == "2.50"
    assert row["link_cpc_account_currency"] == "0.80"


def test_missing_link_metrics_are_unknown():
    row = clean_ad_row({"impressions": "1000", "clicks": "100"})
    assert row["link_clicks"] is None
    assert row["link_ctr_percent"] is None
    assert row["link_cpc_account_currency"] is None
