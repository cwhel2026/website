"""Owner-only configuration of automatic volume discounts and cost reserves."""
import json
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_admin, get_current_admin_writer
from app.database import get_db
from app.models.user import User
from app.models.volume_discount_policy import VolumeDiscountPolicy
from app.services.audit import record_audit
from app.services.volume_discounts import DEFAULT_RATES, SERVICES, TIERS

router = APIRouter(prefix="/volume-discounts", tags=["volume-discounts"])


class VolumePolicyInput(BaseModel):
    rates: list[Decimal] = Field(min_length=7, max_length=7)
    enabled: bool = True
    minimum_margin_percent: Decimal = Field(default=Decimal("50"), ge=0, lt=100, decimal_places=2)
    marketing_percent: Decimal = Field(default=Decimal("5"), ge=0, lt=100, decimal_places=2)
    max_automatic_percent: Decimal = Field(default=Decimal("25"), ge=0, le=25, decimal_places=2)
    equipment_cost_per_day_gbp: Decimal = Field(default=Decimal("0"), ge=0, le=100000, decimal_places=2)
    consumables_cost_per_sqm_gbp: Decimal = Field(default=Decimal("0"), ge=0, le=10000, decimal_places=4)

    @model_validator(mode="after")
    def check_discount_policy(self):
        if self.rates[0] != 0 or any(not p.is_finite() or p < 0 or p > 25 for p in self.rates):
            raise ValueError("Seven percentages required; first tier must be 0; maximum is 25%")
        if self.minimum_margin_percent + self.marketing_percent >= 100:
            raise ValueError("Margin and marketing percentages cannot total 100%")
        return self


def render_policy(service_slug: str, row: VolumeDiscountPolicy | None) -> dict:
    rates = json.loads(row.tiers_json) if row else [str(x) for x in DEFAULT_RATES]
    return {
        "service_slug": service_slug,
        "configured": row is not None,
        "enabled": row.is_enabled if row else True,
        "tiers": [
            {"from_sqm": str(threshold), "percent": str(percent)}
            for (threshold, _), percent in zip(TIERS, rates, strict=True)
        ],
        "minimum_margin_percent": str(row.minimum_margin_percent if row else Decimal("50")),
        "marketing_percent": str(row.marketing_percent if row else Decimal("5")),
        "max_automatic_percent": str(row.max_automatic_percent if row else Decimal("25")),
        "equipment_cost_per_day_gbp": str(row.equipment_cost_per_day_gbp if row else Decimal("0")),
        "consumables_cost_per_sqm_gbp": str(row.consumables_cost_per_sqm_gbp if row else Decimal("0")),
    }


@router.get("")
async def list_volume_discounts(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> dict:
    rows = (await db.execute(select(VolumeDiscountPolicy))).scalars().all()
    by_service = {r.service_slug: r for r in rows}
    return {"services": [render_policy(slug, by_service.get(slug)) for slug in sorted(SERVICES)],
            "note": "Approved rates are applied automatically unless an owner updates this service. A low estimated margin triggers internal review, not a smaller customer discount."}


@router.put("/{service_slug}")
async def update_volume_discounts(
    service_slug: str,
    body: VolumePolicyInput,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_admin_writer)],
) -> dict:
    if service_slug not in SERVICES:
        raise HTTPException(status_code=404, detail="Unsupported volume discount service")
    row = await db.get(VolumeDiscountPolicy, service_slug, with_for_update=True)
    before = render_policy(service_slug, row)
    if row is None:
        row = VolumeDiscountPolicy(service_slug=service_slug)
        db.add(row)
    row.tiers_json = json.dumps([str(x) for x in body.rates])
    row.is_enabled = body.enabled
    row.minimum_margin_percent = body.minimum_margin_percent
    row.marketing_percent = body.marketing_percent
    row.max_automatic_percent = body.max_automatic_percent
    row.equipment_cost_per_day_gbp = body.equipment_cost_per_day_gbp
    row.consumables_cost_per_sqm_gbp = body.consumables_cost_per_sqm_gbp
    await db.flush()
    after = render_policy(service_slug, row)
    await record_audit(db, actor_type="user", actor_id=str(user.id),
                       action="volume_discounts.configure", entity_type="volume_discount_policy",
                       entity_id=service_slug, detail={"before": before, "after": after})
    await db.commit()
    return after


def public_policy(service_slug: str, row: VolumeDiscountPolicy | None) -> dict:
    """Only publish customer discounts, never internal margins or cost reserves."""
    policy = render_policy(service_slug, row)
    cap = Decimal(policy["max_automatic_percent"])
    return {
        "service_slug": service_slug,
        "enabled": policy["enabled"],
        "tiers": [
            {"from_sqm": tier["from_sqm"],
             "percent": str(min(Decimal(tier["percent"]), cap) if policy["enabled"] else Decimal("0"))}
            for tier in policy["tiers"]
        ],
    }


@router.get("/public")
async def public_volume_discounts(db: Annotated[AsyncSession, Depends(get_db)]) -> dict:
    rows = (await db.execute(select(VolumeDiscountPolicy))).scalars().all()
    by_service = {row.service_slug: row for row in rows}
    return {"services": [public_policy(slug, by_service.get(slug)) for slug in sorted(SERVICES)]}
