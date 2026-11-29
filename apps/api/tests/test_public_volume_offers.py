"""Public promotions match executable discounts without exposing costs."""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.database import get_db
from app.routers.volume_discounts import public_policy, router
from app.services.volume_discounts import volume_discount


def row(enabled=True):
    return SimpleNamespace(tiers_json='[0,3,5,10,15,20,25]', is_enabled=enabled,
                           max_automatic_percent=Decimal('10'), minimum_margin_percent=50,
                           marketing_percent=5, equipment_cost_per_day_gbp=25,
                           consumables_cost_per_sqm_gbp=1)


def test_public_rates_match_capped_quote_and_exclude_costs():
    offer = public_policy('tarmac-driveway-restoration', row())
    assert set(offer) == {'service_slug', 'enabled', 'tiers'}
    for tier in offer['tiers']:
        quote = volume_discount(max(Decimal(tier['from_sqm']), Decimal('1')), Decimal('1000'),
                                service_slug=offer['service_slug'], max_automatic_percent=Decimal('10'))
        assert Decimal(tier['percent']) == quote['applied_percent']
    assert all(t['percent'] == '0' for t in public_policy('tarmac-driveway-restoration', row(False))['tiers'])


def test_offers_endpoint_is_public_but_settings_still_require_login():
    app = FastAPI()
    app.include_router(router)
    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: []))
    async def session():
        yield db
    app.dependency_overrides[get_db] = session
    with TestClient(app) as client:
        response = client.get('/volume-discounts/public')
        assert response.status_code == 200
        services = response.json()['services']
        assert len(services) == 2
        assert all(Decimal(s['tiers'][-1]['percent']) == 25 for s in services)
        assert client.get('/volume-discounts').status_code == 401
