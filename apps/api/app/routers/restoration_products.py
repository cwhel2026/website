"""Owner-only supplier configuration for restoration quotations.

Prices and coverage are intentionally never seeded with guessed values.
"""
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_admin, get_current_admin_writer
from app.database import get_db
from app.models.restoration_product import RestorationProduct
from app.models.restoration_labour import RestorationLabourProfile
from app.models.user import User
from app.services.audit import record_audit
from app.services.restoration_materials import REQUIRED_COMPONENTS, MaterialSpec, estimate_materials

router = APIRouter(prefix="/restoration-products", tags=["restoration-products"])

PRODUCT_NAMES = {
    "tarmac-driveway-restoration": {"recolouring": "Marl Coatings tarmac recolouring"},
    "block-paving-cleaning-sealing": {
        "joint_sand": "Kiln-dried jointing sand",
        "clear_sealer": "Marl Coatings clear wet-look sealer",
    },
    "imprinted-concrete-restoration": {"clear_sealer": "Creteprint clear sealer"},
    "imprinted-concrete-colour-restoration": {"coloured_sealer": "Creteprint coloured sealer"},
}


class ProductInput(BaseModel):
    product_name: str = Field(min_length=2, max_length=200)
    supplier: str = Field(min_length=2, max_length=200)
    unit: str
    coverage_sqm_per_unit: Decimal = Field(gt=0, max_digits=12, decimal_places=4)
    pack_size: Decimal = Field(gt=0, max_digits=12, decimal_places=4)
    pack_price_gbp: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    coats: int = Field(default=1, ge=1, le=10)
    waste_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100, decimal_places=2)

    @model_validator(mode="after")
    def validate_units(self):
        if self.unit not in ("kg", "litre"):
            raise ValueError("Unit must be kg or litre")
        return self


def serialize(row: RestorationProduct) -> dict:
    return {
        "service_slug": row.service_slug, "component": row.component,
        "product_name": row.product_name, "supplier": row.supplier, "unit": row.unit,
        "coverage_sqm_per_unit": str(row.coverage_sqm_per_unit),
        "pack_size": str(row.pack_size), "pack_price_gbp": str(row.pack_price_gbp),
        "coats": row.coats, "waste_percent": str(row.waste_percent),
    }




class LabourInput(BaseModel):
    # Person-hours, multiplied by the configured crew size.
    hours_per_sqm: Decimal = Field(gt=0, le=10, max_digits=10, decimal_places=4)
    fixed_hours: Decimal = Field(ge=0, le=100, max_digits=10, decimal_places=2)
    hourly_cost_gbp: Decimal = Field(ge=0, le=10000, max_digits=10, decimal_places=2)
    crew_size: int = Field(ge=1, le=50)


def labour_dict(row: RestorationLabourProfile) -> dict:
    return {
        "service_slug": row.service_slug,
        "hours_per_sqm": str(row.hours_per_sqm),
        "fixed_hours": str(row.fixed_hours),
        "hourly_cost_gbp": str(row.hourly_cost_gbp),
        "crew_size": row.crew_size,
        "hours_basis": "person_hours",
    }


@router.get("/labour")
async def list_labour(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> dict:
    rows = (await db.execute(select(RestorationLabourProfile))).scalars().all()
    configured = {r.service_slug: r for r in rows}
    return {
        "services": [
            {"service_slug": slug, "configured": slug in configured,
             "labour": labour_dict(configured[slug]) if slug in configured else None}
            for slug in REQUIRED_COMPONENTS
        ],
        "note": "Unconfigured labour uses provisional estimates. Settings change internal cost calculations only, never approved selling rates.",
    }


@router.put("/labour/{service_slug}")
async def save_labour(
    service_slug: str,
    body: LabourInput,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_admin_writer)],
) -> dict:
    if service_slug not in REQUIRED_COMPONENTS:
        raise HTTPException(404, "Unsupported restoration service")
    row = await db.get(RestorationLabourProfile, service_slug, with_for_update=True)
    before = labour_dict(row) if row else None
    if row is None:
        row = RestorationLabourProfile(service_slug=service_slug)
        db.add(row)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    await db.flush()
    after = labour_dict(row)
    await record_audit(
        db, actor_type="user", actor_id=str(user.id), action="restoration_labour.upsert",
        entity_type="restoration_labour", entity_id=service_slug,
        detail={"before": before, "after": after},
    )
    await db.commit()
    return after

@router.get("")
async def list_products(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> dict:
    rows = (await db.execute(select(RestorationProduct))).scalars().all()
    existing = {(r.service_slug, r.component): r for r in rows}
    return {
        "services": [
            {
                "service_slug": service,
                "configured": all((service, component) in existing for component in names),
                "components": [
                    {"component": component, "suggested_product_name": label,
                     "configured": (service, component) in existing,
                     "product": serialize(existing[(service, component)]) if (service, component) in existing else None}
                    for component, label in names.items()
                ],
            }
            for service, names in PRODUCT_NAMES.items()
        ],
        "note": "Suggested names are not verified supplier specifications. Unconfigured services retain provisional material allowances.",
    }


@router.put("/{service_slug}/{component}")
async def put_product(
    service_slug: str,
    component: str,
    body: ProductInput,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_admin_writer)],
) -> dict:
    if component not in REQUIRED_COMPONENTS.get(service_slug, set()):
        raise HTTPException(404, "Unknown restoration service/component")
    row = await db.get(RestorationProduct, (service_slug, component), with_for_update=True)
    before = serialize(row) if row else None
    if row is None:
        row = RestorationProduct(service_slug=service_slug, component=component)
        db.add(row)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    await db.flush()
    after = serialize(row)
    await record_audit(
        db, actor_type="user", actor_id=str(user.id),
        action="restoration_products.upsert", entity_type="restoration_product",
        entity_id=f"{service_slug}:{component}", detail={"before": before, "after": after},
    )
    await db.commit()
    return after


@router.get("/{service_slug}/estimate")
async def estimate(
    service_slug: str,
    area_sqm: Decimal,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
) -> dict:
    if service_slug not in REQUIRED_COMPONENTS:
        raise HTTPException(404, "Unknown restoration service")
    if not area_sqm.is_finite() or area_sqm <= 0 or area_sqm > 100000:
        raise HTTPException(422, "Invalid area")
    rows = (await db.execute(select(RestorationProduct).where(
        RestorationProduct.service_slug == service_slug
    ))).scalars().all()
    try:
        return estimate_materials(service_slug, area_sqm, [
            MaterialSpec(r.component, r.unit, r.coverage_sqm_per_unit,
                         r.pack_size, r.pack_price_gbp, r.coats, r.waste_percent)
            for r in rows
        ])
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
