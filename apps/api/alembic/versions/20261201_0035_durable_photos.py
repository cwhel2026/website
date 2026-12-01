"""Store compressed private photos transactionally with their metadata."""
from alembic import op
import sqlalchemy as sa
revision = "20261201_0035"
down_revision = "20261130_0034"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agent_tasks", sa.Column("outcome_json", sa.Text(), nullable=True))
    op.add_column("quote_photos", sa.Column("image_bytes", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("agent_tasks", "outcome_json")
    op.drop_column("quote_photos", "image_bytes")
