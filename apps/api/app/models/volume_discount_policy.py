"""Optional owner-authorised service-specific volume discount and cost policy."""
from decimal import Decimal
from sqlalchemy import Boolean, CheckConstraint, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class VolumeDiscountPolicy(Base):
    __tablename__ = "volume_discount_policies"
    __table_args__ = (
        CheckConstraint("minimum_margin_percent >= 0 AND minimum_margin_percent < 100"),
        CheckConstraint("marketing_percent >= 0 AND marketing_percent < 100"),
        CheckConstraint("max_automatic_percent >= 0 AND max_automatic_percent <= 25"),
        CheckConstraint("equipment_cost_per_day_gbp >= 0"),
        CheckConstraint("consumables_cost_per_sqm_gbp >= 0"),
    )
    service_slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    # JSON decimal strings in fixed size-tier order, no floating point pricing.
    tiers_json: Mapped[str] = mapped_column(Text, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    minimum_margin_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("50"))
    marketing_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("5"))
    max_automatic_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("25"))
    equipment_cost_per_day_gbp: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    consumables_cost_per_sqm_gbp: Mapped[Decimal] = mapped_column(Numeric(12, 4), default=Decimal("0"))
