from app.services.marketing.google_ads.keyword_strategy import SEED_GROUPS, target_cpc


def test_cpc():
    assert target_cpc(250, 175, ".1", ".3") == "2.25"
    assert target_cpc(100, 150, ".1", ".3") == "0.00"
    assert target_cpc(250, 175, 10, ".3") is None
    assert target_cpc("NaN", 175, ".1", ".3") is None


def test_paint_seed():
    assert "tarmac paint" in SEED_GROUPS["paint_alternative"]
