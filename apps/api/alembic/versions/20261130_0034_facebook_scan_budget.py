"""Persist Facebook search attempts.
Revision ID: 20261130_0034
Revises: 20261129_0033
"""
from alembic import op
import sqlalchemy as sa

revision = "20261130_0034"
down_revision = "20261129_0033"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("facebook_scan_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("area", sa.String(120), nullable=False),
        sa.Column("town", sa.String(120), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=True))
    op.create_index("ix_facebook_scan_attempts_started", "facebook_scan_attempts", ["started_at"])

def downgrade():
    op.drop_table("facebook_scan_attempts")
