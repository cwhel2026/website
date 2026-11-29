"""Owner's campaign plan write is an audited internal draft with zero platform actions."""
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.routers.marketing import save_growth_engine_plan


@pytest.mark.asyncio
async def test_saving_growth_plan_is_audited_and_cannot_spend(monkeypatch):
    created = []
    audits = []

    class Db:
        def add(self, obj):
            created.append(obj)

        async def flush(self):
            for item in created:
                if item.id is None:
                    item.id = uuid4()

        async def commit(self):
            self.committed = True

    async def plan(_db):
        return {
            "focus_area": "Preston",
            "generated_at": "2026-11-29T11:00:00+00:00",
            "creatives": [{"status": "hypothesis_only", "headline": "Same driveway."}],
            "areas": [{"territory_name": "Preston", "eligible_for_test": True}],
            "strategy": {"objective": "quotation leads"},
            "budget_scenario": {"suggested_daily_gbp": "21.42", "status": "scenario_only"},
            "global_capacity": {"spare_slots": 8},
            "funnel": {"marketing_roi": None},
            "guardrails": ["Owner approval before spend"],
        }

    async def audit(_db, **kwargs):
        audits.append(kwargs)

    monkeypatch.setattr("app.services.marketing.growth_engine.build_growth_snapshot", plan)
    monkeypatch.setattr("app.routers.marketing.record_audit", audit)

    session = Db()
    result = await save_growth_engine_plan(session, SimpleNamespace(id=uuid4()))
    assert result["saved"] is True
    assert result["spend_authorised"] is False
    assert result["external_actions"] is False
    assert result["published"] is False
    assert len(created) == 1
    assert created[0].run_type == "growth_engine"
    assert created[0].pre_launch_mode is True
    assert created[0].recommendations_json["creative_tests"][0]["status"] == "hypothesis_only"
    assert audits[0]["action"] == "marketing.growth_engine_plan_drafted"
    assert session.committed is True
