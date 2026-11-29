"""Manual overrides must use the frozen original price, not repeatedly discount it."""
import json
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models.quotation import QuotationStatus, QuotationCalculation
from app.routers.quotations import (
    ManualVolumeDiscountIn,
    manually_override_quotation_volume_discount,
)

D = Decimal


class FakeSession:
    def __init__(self, status=QuotationStatus.PROVISIONAL):
        self.quotation = SimpleNamespace(
            id=uuid4(), is_test=False, status=status, vat_charged=False,
            total_inc_vat_gbp=D("4056"), subtotal_ex_vat_gbp=D("4056"),
            vat_gbp=D("0"), estimated_contribution_gbp=D("2353.20"),
            requires_approval=False, meets_minimum_margin=True,
        )
        self.calc = SimpleNamespace(
            version=1, breakdown_json=json.dumps({
                "volume_discount": {"original_gbp": 5070, "percent": 20,
                                    "saving_gbp": 1014, "marketing_percent": 5},
                "costs": {"total_cost_gbp": 1702.8, "marketing_gbp": 202.8},
                "min_margin_required": .5, "estimated_working_days": 2,
            }),
        )
        self.scalar_count = 0
        self.written = []
        self.commits = 0

    async def get(self, model, key, **kwargs):
        return self.quotation

    async def scalar(self, statement):
        self.scalar_count += 1
        return None if self.scalar_count == 1 else self.calc

    def add(self, obj):
        self.written.append(obj)

    async def commit(self):
        self.commits += 1


@pytest.mark.asyncio
async def test_manual_override_never_double_discounts(monkeypatch):
    async def no_external_effect(*args, **kwargs):
        return None
    monkeypatch.setattr("app.routers.quotations.ensure_quotation_approval", no_external_effect)
    monkeypatch.setattr("app.routers.quotations.record_audit", no_external_effect)
    fake = FakeSession()
    out = await manually_override_quotation_volume_discount(
        fake.quotation.id,
        ManualVolumeDiscountIn(discount_percent=D("15"), reason="Owner-approved adjustment"),
        fake, SimpleNamespace(id=uuid4()),
    )
    assert out["original_gbp"] == "5070"
    assert out["saving_gbp"] == "760.50"
    assert out["final_gbp"] == "4309.50"
    assert fake.quotation.total_inc_vat_gbp == D("4309.50")
    assert fake.quotation.requires_approval
    assert fake.quotation.status == QuotationStatus.PENDING_APPROVAL
    assert fake.commits == 1
    rows = [x for x in fake.written if isinstance(x, QuotationCalculation)]
    assert len(rows) == 1
    assert rows[0].version == 2
    stored = json.loads(rows[0].breakdown_json)
    assert stored["volume_discount"]["original_gbp"] == 5070
    assert stored["volume_discount"]["final_gbp"] == 4309.5
    assert stored["estimated_profit_per_working_day_gbp"] == 1297.01


@pytest.mark.asyncio
async def test_accepted_quotation_cannot_be_repriced():
    fake = FakeSession(status=QuotationStatus.ACCEPTED)
    with pytest.raises(HTTPException) as err:
        await manually_override_quotation_volume_discount(
            fake.quotation.id, ManualVolumeDiscountIn(discount_percent=D("10"), reason="A test reason"),
            fake, SimpleNamespace(id=uuid4()),
        )
    assert err.value.status_code == 409
    assert fake.commits == 0
