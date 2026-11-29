"""Persistent restoration product configuration."""
from alembic import op
import sqlalchemy as sa

revision = "20261129_0029"
down_revision = "20261128_0026"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "restoration_products",
        sa.Column("service_slug", sa.String(100), primary_key=True),
        sa.Column("component", sa.String(40), primary_key=True),
        sa.Column("product_name", sa.String(200), nullable=False),
        sa.Column("supplier", sa.String(200), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.Column("coverage_sqm_per_unit", sa.Numeric(12, 4), nullable=False),
        sa.Column("pack_size", sa.Numeric(12, 4), nullable=False),
        sa.Column("pack_price_gbp", sa.Numeric(12, 2), nullable=False),
        sa.Column("coats", sa.Integer(), nullable=False),
        sa.Column("waste_percent", sa.Numeric(6, 2), nullable=False),
        sa.CheckConstraint("coverage_sqm_per_unit > 0 AND pack_size > 0 AND pack_price_gbp >= 0"),
        sa.CheckConstraint("coverage_sqm_per_unit < 1000000 AND pack_size < 1000000"),
        sa.CheckConstraint("coats BETWEEN 1 AND 10 AND waste_percent BETWEEN 0 AND 100"),
        sa.CheckConstraint("unit IN ('litre', 'kg')"),
        if_not_exists=True,
    )


def downgrade():
    op.drop_table("restoration_products")
