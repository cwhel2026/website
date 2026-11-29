"""Optional per-service volume discount configuration. Existing quotes untouched."""
from alembic import op
import sqlalchemy as sa

revision = "20261129_0031"
down_revision = "20261129_0030"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "volume_discount_policies",
        sa.Column("service_slug", sa.String(100), primary_key=True),
        sa.Column("tiers_json", sa.Text(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("minimum_margin_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("marketing_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("max_automatic_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("equipment_cost_per_day_gbp", sa.Numeric(12, 2), nullable=False),
        sa.Column("consumables_cost_per_sqm_gbp", sa.Numeric(12, 4), nullable=False),
        sa.CheckConstraint("minimum_margin_percent >= 0 AND minimum_margin_percent < 100"),
        sa.CheckConstraint("marketing_percent >= 0 AND marketing_percent < 100"),
        sa.CheckConstraint("max_automatic_percent >= 0 AND max_automatic_percent <= 25"),
        sa.CheckConstraint("equipment_cost_per_day_gbp >= 0"),
        sa.CheckConstraint("consumables_cost_per_sqm_gbp >= 0"),
        if_not_exists=True,
    )


def downgrade():
    op.drop_table("volume_discount_policies")
