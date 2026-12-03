"""Owner-only status view; intentionally no retry or outbound actions."""
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import get_current_admin
from app.database import get_db
from app.models.user import User
from app.services.customer_communications_health import customer_communications_health

router = APIRouter(prefix="/communications-health", tags=["communications"])

@router.get("")
async def get_customer_communications_health(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(get_current_admin)],
    limit: int = Query(default=30, ge=1, le=100),
) -> dict:
    return await customer_communications_health(db, limit=limit)
