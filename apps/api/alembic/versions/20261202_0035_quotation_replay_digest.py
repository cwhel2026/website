"""Bind quotation replay keys to their original request digest.

Legacy rows are nullable and fail closed on replay until independently verified.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261202_0035"
down_revision = "20261130_0034"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if "request_digest" not in {c["name"] for c in sa.inspect(bind).get_columns("quotation_submission_idempotency")}:
        op.add_column("quotation_submission_idempotency",
                      sa.Column("request_digest", sa.String(64), nullable=True))


def downgrade():
    bind = op.get_bind()
    if "request_digest" in {c["name"] for c in sa.inspect(bind).get_columns("quotation_submission_idempotency")}:
        op.drop_column("quotation_submission_idempotency", "request_digest")
