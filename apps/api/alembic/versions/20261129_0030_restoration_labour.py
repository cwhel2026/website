"""Internal restoration labour assumptions (no seeded guesses)."""
from alembic import op
import sqlalchemy as sa

revision = "20261129_0030"
down_revision = "20261129_0029"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "restoration_labour_profiles",
        sa.Column("service_slug", sa.String(100), primary_key=True),
        sa.Column("hours_per_sqm", sa.Numeric(10, 4), nullable=False),
        sa.Column("fixed_hours", sa.Numeric(10, 2), nullable=False),
        sa.Column("hourly_cost_gbp", sa.Numeric(10, 2), nullable=False),
        sa.Column("crew_size", sa.Integer(), nullable=False),
        sa.CheckConstraint("hours_per_sqm > 0 AND hours_per_sqm <= 10"),
        sa.CheckConstraint("fixed_hours >= 0 AND fixed_hours <= 100"),
        sa.CheckConstraint("hourly_cost_gbp >= 0 AND hourly_cost_gbp <= 10000"),
        sa.CheckConstraint("crew_size BETWEEN 1 AND 50"),
        if_not_exists=True,
    )


def downgrade():
    op.drop_table("restoration_labour_profiles")
