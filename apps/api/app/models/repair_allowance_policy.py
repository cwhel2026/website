"""Owner-configurable provisional tarmac repair allowances."""
from decimal import Decimal
from sqlalchemy import CheckConstraint, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class RepairAllowancePolicy(Base):
    __tablename__ = "repair_allowance_policies"
    __table_args__ = (
        CheckConstraint("good_gbp >= 0 AND minor_gbp >= 0 AND moderate_gbp >= 0 AND significant_gbp >= 0"),
    )
    service_slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    good_gbp: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    minor_gbp: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("50"))
    moderate_gbp: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("100"))
    significant_gbp: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("200"))
