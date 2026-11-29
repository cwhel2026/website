"""Growth Engine strategy tests: genuine evidence labels, no spend or fake winners."""
from decimal import Decimal as D
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.marketing.attributed_performance import single_touch_credit
from app.services.marketing.growth_engine import (
    creative_tests, rank_territories, recommended_budget, build_growth_snapshot,
)
from app.services.marketing.meta_campaign_insights import _clean_row, _nonnegative_decimal, fetch_meta_campaign_insights


def test_creatives_use_five_distinct_broad_demand_angles():
    ads = creative_tests("Preston")
    assert len(ads) == 5
    assert len({a["id"] for a in ads}) == 5
    assert {a["framework"] for a in ads} == {
        "Before–After–Bridge", "PAS", "AIDA", "Hook–Story–Offer", "Social proof"
    }
    assert all(a["status"] == "hypothesis_only" for a in ads)
    assert all(a["needs_real_media_and_owner_approval"] for a in ads)
    assert all("Preston" in a["copy"] for a in ads)
    assert all(a["landing_path"] == "/quote" for a in ads)
    assert "1,000m²+" in next(x["copy"] for x in ads if x["id"] == "volume_offer")


def test_service_specific_creatives_do_not_claim_fake_winners():
    creatives = creative_tests("Chorley", service_slug="block-paving-cleaning-sealing")
    assert "block paving restoration" in creatives[0]["copy"]
    assert all("best performing" not in a["copy"].lower() for a in creatives)
    with pytest.raises(ValueError):
        creative_tests("Chorley", service_slug="roof-cleaning")
    with pytest.raises(ValueError):
        creative_tests("")


@pytest.mark.parametrize("spare,paused,expected", [
    (8, False, "21.42"),
    (0, False, "0.00"),
    (8, True, "0.00"),
])
def test_budget_is_only_scenario_and_never_authorises_spend(spare, paused, expected):
    result = recommended_budget(
        weekly_cap=D("150"), daily_cap=D("22"), meta_daily_cap=D("22"),
        capacity_daily_cap=D("35"), spare_slots=spare, emergency_pause=paused,
    )
    assert result["suggested_daily_gbp"] == expected
    assert result["requires_explicit_owner_campaign_approval"] is True
    assert result["status"] == "scenario_only"
    assert D(result["suggested_weekly_gbp"]) <= D("150")


def test_budget_zero_caps_are_not_treated_as_unlimited():
    result = recommended_budget(
        weekly_cap=D("150"), daily_cap=D("0"), meta_daily_cap=D("22"),
        capacity_daily_cap=D("35"), spare_slots=4, emergency_pause=False,
    )
    assert result["suggested_daily_gbp"] == "0.00"
    with pytest.raises(ValueError):
        recommended_budget(
            weekly_cap=D("NaN"), daily_cap=D("10"), meta_daily_cap=D("10"),
            capacity_daily_cap=D("10"), spare_slots=5, emergency_pause=False,
        )


def territory(name, *, code, visits, spare, eligible, demand=1):
    return SimpleNamespace(
        territory_code=code, territory_name=name,
        appointments_next_14_days=visits, enquiries_next_14_days=0,
        quotations_next_14_days=0, allocated_spare_slots=spare,
        recommend_advertising=eligible, demand_score=demand, recommendation="Test hypothesis",
    )


def test_region_ranking_prefers_real_existing_work_when_capacity_exists():
    rows = rank_territories([
        territory("Blackburn", code="B", visits=0, spare=2, eligible=True),
        territory("Preston", code="P", visits=2, spare=3, eligible=True),
        territory("Liverpool", code="L", visits=12, spare=0, eligible=False),
    ])
    assert rows[0]["territory_name"] == "Preston"
    assert rows[0]["cluster_with_existing_work"]
    assert rows[-1]["eligible_for_test"] is False


def test_ambiguous_multi_touch_quote_never_gets_campaign_credit():
    quote1, quote2 = uuid4(), uuid4()
    camp1, camp2 = uuid4(), uuid4()
    credit, ambiguous = single_touch_credit([
        (quote1, camp1), (quote1, camp1), (quote1, camp2), (quote2, camp2)
    ])
    assert quote1 in ambiguous
    assert quote1 not in credit
    assert credit[quote2] == camp2


def test_meta_sanitises_metrics_and_does_not_invent_conversions():
    row = _clean_row({
        "campaign_id": "11", "campaign_name": "Local test",
        "spend": "12.50", "clicks": "5", "impressions": "1000",
        "date_start": "2026-11-22", "date_stop": "2026-11-28",
    })
    assert row["spend_account_currency"] == "12.50"
    assert row["click_through_rate_percent"] == "0.50"
    assert row["cost_per_click_gbp"] == "2.50"
    assert "leads" not in row
    assert _nonnegative_decimal("-2") == 0
    assert _nonnegative_decimal("invalid") == 0


@pytest.mark.asyncio
async def test_growth_snapshot_uses_verified_diary_and_saved_policy(monkeypatch):
    async def capacity(_db):
        return (
            SimpleNamespace(spare_slots=8, booked_slots=3, horizon_days=14,
                            note="Capacity available", advertising_daily_budget_cap_gbp=D("35")),
            [territory("Preston", code="P", visits=2, spare=3, eligible=True)],
        )

    async def policy(_db):
        return SimpleNamespace(
            weekly_limit_gbp=D("150"), daily_limit_gbp=D("22"),
            meta_daily_limit_gbp=D("22"), emergency_pause_all=False,
            live_paid_spend_approved=False,
        )

    async def profitability(_db, *, days):
        return {"collected_revenue_paid_jobs_gbp": 0,
                "advertising_spend_gbp": None, "advertising_spend_unknown": True}

    class Db:
        async def scalars(self, stmt):
            class Result:
                def all(self): return []
            return Result()

    monkeypatch.setattr("app.services.marketing.growth_engine.territory_demand_insights", capacity)
    monkeypatch.setattr("app.services.marketing.growth_engine.get_or_create_budget_policy", policy)
    async def organic(_db):
        return {"posts_analysed": 0, "angle_counts": {}, "top_boost_candidates": []}

    async def competitors(_db, limit):
        return []

    monkeypatch.setattr("app.services.marketing.growth_engine.marketing_profitability_full", profitability)
    monkeypatch.setattr("app.services.marketing.growth_engine.build_weekly_creative_brief", organic)
    monkeypatch.setattr("app.services.marketing.growth_engine.list_competitor_findings", competitors)
    snapshot = await build_growth_snapshot(Db())
    assert snapshot["focus_area"] == "Preston"
    assert snapshot["mode"] == "owner_approval_only"
    assert snapshot["budget_scenario"]["suggested_weekly_gbp"] == "150.00"
    assert len(snapshot["creatives"]) == 5
    assert snapshot["funnel"]["marketing_roi"] is None
    assert snapshot["organic_learning"]["posts_analysed"] == 0
    assert snapshot["competitor_research"]["findings"] == []
    assert all(c["status"] == "hypothesis_only" for c in snapshot["creatives"])


@pytest.mark.asyncio
async def test_meta_missing_credentials_is_not_fake_success(monkeypatch):
    monkeypatch.setattr(
        "app.services.marketing.meta_campaign_insights.get_settings",
        lambda: SimpleNamespace(meta_access_token=None, meta_ad_account_id=None),
    )
    result = await fetch_meta_campaign_insights()
    assert result["ok"] is False
    assert result["campaigns"] == []
    assert result["source"] == "meta_not_connected"


@pytest.mark.asyncio
async def test_meta_insight_reads_only_ad_account_and_stops_safely(monkeypatch):
    import httpx
    import app.services.marketing.meta_campaign_insights as target

    monkeypatch.setattr(target, "get_settings",
                        lambda: SimpleNamespace(meta_access_token="test-token", meta_ad_account_id="123456"))
    requests = []

    def handle(request):
        requests.append(request)
        assert request.url.host == "graph.facebook.com"
        assert "/v25.0/act_123456" in str(request.url)
        assert request.method == "GET"
        assert request.headers["authorization"] == "Bearer test-token"
        if str(request.url).endswith("/act_123456?fields=currency"):
            return httpx.Response(200, json={"currency": "GBP"})
        return httpx.Response(200, json={"data": [
            {"campaign_id": "42", "campaign_name": "Local tarmac", "spend": "12.50",
             "impressions": "1000", "clicks": "5"}
        ]})

    original = httpx.AsyncClient
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(target.httpx, "AsyncClient",
                        lambda **kwargs: original(transport=transport, **kwargs))
    result = await target.fetch_meta_campaign_insights(days=7)
    assert result["ok"]
    assert result["source"] == "live_meta_marketing_api"
    assert result["campaigns"][0]["campaign_name"] == "Local tarmac"
    assert result["total_spend_gbp"] == "12.50"
    assert result["account_currency"] == "GBP"
    assert len(requests) == 2

@pytest.mark.asyncio
async def test_meta_non_gbp_account_never_reports_spend_as_pounds(monkeypatch):
    import httpx
    import app.services.marketing.meta_campaign_insights as target

    monkeypatch.setattr(target, "get_settings",
                        lambda: SimpleNamespace(meta_access_token="test-token", meta_ad_account_id="123456"))
    def handle(request):
        if "/insights" not in str(request.url):
            return httpx.Response(200, json={"currency": "USD"})
        return httpx.Response(200, json={"data": [
            {"campaign_id": "99", "spend": "100.00", "impressions": "100", "clicks": "4"}
        ]})
    original = httpx.AsyncClient
    monkeypatch.setattr(target.httpx, "AsyncClient",
                        lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))
    result = await target.fetch_meta_campaign_insights(days=7)
    assert result["ok"] is True
    assert result["account_currency"] == "USD"
    assert result["total_spend_account_currency"] == "100.00"
    assert result["total_spend_gbp"] is None
