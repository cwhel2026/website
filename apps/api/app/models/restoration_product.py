from decimal import Decimal

from sqlalchemy import CheckConstraint, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class RestorationProduct(Base):
    __tablename__ = "restoration_products"
    __table_args__ = (
        CheckConstraint("coverage_sqm_per_unit > 0 AND pack_size > 0 AND pack_price_gbp >= 0"),
        CheckConstraint("coverage_sqm_per_unit < 1000000 AND pack_size < 1000000"),
        CheckConstraint("coats BETWEEN 1 AND 10 AND waste_percent BETWEEN 0 AND 100"),
        CheckConstraint("unit IN ('litre', 'kg')"),
    )

    service_slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    component: Mapped[str] = mapped_column(String(40), primary_key=True)
    product_name: Mapped[str] = mapped_column(String(200))
    supplier: Mapped[str] = mapped_column(String(200))
    unit: Mapped[str] = mapped_column(String(10))
    coverage_sqm_per_unit: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    pack_size: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    pack_price_gbp: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    coats: Mapped[int] = mapped_column(Integer, default=1)
    waste_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0"))
