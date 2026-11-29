"""Optional per-service *internal cost* assumptions; never changes a selling rate.

No labour timings are seeded as actual facts. Missing settings use the
existing provisional RESTORATION hours and rate so published totals remain stable.
"""
from decimal import Decimal

from sqlalchemy import CheckConstraint, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class RestorationLabourProfile(Base):
    __tablename__ = "restoration_labour_profiles"
    __table_args__ = (
        CheckConstraint("hours_per_sqm > 0 AND hours_per_sqm <= 10"),
        CheckConstraint("fixed_hours >= 0 AND fixed_hours <= 100"),
        CheckConstraint("hourly_cost_gbp >= 0 AND hourly_cost_gbp <= 10000"),
        CheckConstraint("crew_size BETWEEN 1 AND 50"),
    )

    service_slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    hours_per_sqm: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    fixed_hours: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    hourly_cost_gbp: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    crew_size: Mapped[int] = mapped_column(Integer, default=1)
