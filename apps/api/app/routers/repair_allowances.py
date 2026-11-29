"""Authenticated owner settings for provisional repair price allowances."""
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_admin, get_current_admin_writer
from app.database import get_db
from app.models.repair_allowance_policy import RepairAllowancePolicy
from app.models.user import User
from app.services.audit import record_audit
from app.services.repair_allowances import DEFAULTS, SERVICE
from app.models.quotation import SurfaceCondition

router = APIRouter(prefix="/repair-allowances", tags=["repair-allowances"])


class RepairPolicyIn(BaseModel):
    good_gbp: Decimal = Field(ge=0, le=100000, decimal_places=2)
    minor_gbp: Decimal = Field(ge=0, le=100000, decimal_places=2)
    moderate_gbp: Decimal = Field(ge=0, le=100000, decimal_places=2)
    significant_gbp: Decimal = Field(ge=0, le=100000, decimal_places=2)


def render(row: RepairAllowancePolicy | None) -> dict:
    def amount(attr: str, condition: SurfaceCondition) -> str:
        return str(getattr(row, attr) if row is not None else DEFAULTS[condition])
    return {
        "service_slug": SERVICE,
        "good_gbp": amount("good_gbp", SurfaceCondition.GOOD),
        "minor_gbp": amount("minor_gbp", SurfaceCondition.FAIR),
        "moderate_gbp": amount("moderate_gbp", SurfaceCondition.POOR),
        "significant_gbp": amount("significant_gbp", SurfaceCondition.HEAVILY_DEGRADED),
        "note": "Allowances are indicative only. The owner confirms the fixed repair price after discussing photographs with the customer.",
    }


@router.get("")
async def get_repair_policy(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> dict:
    return render(await db.get(RepairAllowancePolicy, SERVICE))


@router.put("")
async def set_repair_policy(
    body: RepairPolicyIn,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_admin_writer)],
) -> dict:
    if not all(Decimal(str(v)).is_finite() for v in (body.good_gbp, body.minor_gbp, body.moderate_gbp, body.significant_gbp)):
        raise HTTPException(422, "Allowances must be finite amounts")
    row = await db.get(RepairAllowancePolicy, SERVICE, with_for_update=True)
    before = render(row)
    if row is None:
        row = RepairAllowancePolicy(service_slug=SERVICE)
        db.add(row)
    row.good_gbp = body.good_gbp
    row.minor_gbp = body.minor_gbp
    row.moderate_gbp = body.moderate_gbp
    row.significant_gbp = body.significant_gbp
    after = render(row)
    await record_audit(db, actor_type="user", actor_id=str(user.id),
                       action="repair_allowances.configure", entity_type="repair_allowance_policy",
                       entity_id=SERVICE, detail={"before": before, "after": after})
    await db.commit()
    return after
