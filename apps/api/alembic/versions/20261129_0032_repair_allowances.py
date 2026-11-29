"""Configurable provisional repair allowances, separate from volume discounts."""
from alembic import op
import sqlalchemy as sa

revision = "20261129_0032"
down_revision = "20261129_0031"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "repair_allowance_policies",
        sa.Column("service_slug", sa.String(100), primary_key=True),
        sa.Column("good_gbp", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("minor_gbp", sa.Numeric(12, 2), nullable=False, server_default="50"),
        sa.Column("moderate_gbp", sa.Numeric(12, 2), nullable=False, server_default="100"),
        sa.Column("significant_gbp", sa.Numeric(12, 2), nullable=False, server_default="200"),
        sa.CheckConstraint("good_gbp >= 0 AND minor_gbp >= 0 AND moderate_gbp >= 0 AND significant_gbp >= 0"),
        if_not_exists=True,
    )


def downgrade():
    op.drop_table("repair_allowance_policies")
