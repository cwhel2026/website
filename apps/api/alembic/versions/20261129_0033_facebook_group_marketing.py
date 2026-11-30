from alembic import op
import sqlalchemy as sa

revision = "20261129_0033"
down_revision = "20261129_0032"
branch_labels = None
depends_on = None


def _table_exists(bind, name: str) -> bool:
    return sa.inspect(bind).has_table(name)


def _index_exists(bind, table: str, name: str) -> bool:
    return any(index["name"] == name for index in sa.inspect(bind).get_indexes(table))


def upgrade():
    bind = op.get_bind()

    if not _table_exists(bind, "facebook_groups"):
        op.create_table(
            "facebook_groups",
            sa.Column("id", sa.UUID(), primary_key=True),
            sa.Column("facebook_group_id", sa.String(120), unique=True),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("facebook_url", sa.String(500), nullable=False),
            sa.Column("area", sa.String(120)),
            sa.Column("town", sa.String(120)),
            sa.Column("village", sa.String(120)),
            sa.Column("county", sa.String(120)),
            sa.Column("postcode_area", sa.String(20)),
            sa.Column("member_count", sa.Integer()),
            sa.Column("category", sa.String(50), nullable=False, server_default="community"),
            sa.Column("privacy_status", sa.String(30), nullable=False, server_default="unknown"),
            sa.Column("description", sa.Text()),
            sa.Column("business_advertising_allowed", sa.Boolean()),
            sa.Column("service_advertising_allowed", sa.Boolean()),
            sa.Column("page_posts_allowed", sa.Boolean()),
            sa.Column("shared_page_posts_allowed", sa.Boolean()),
            sa.Column("external_links_allowed", sa.Boolean()),
            sa.Column("before_after_images_allowed", sa.Boolean()),
            sa.Column("promotional_offers_allowed", sa.Boolean()),
            sa.Column("admin_approval_required", sa.Boolean()),
            sa.Column("advertising_thread_required", sa.Boolean()),
            sa.Column("max_post_frequency_days", sa.Integer()),
            sa.Column("permitted_days", sa.String(120)),
            sa.Column("permitted_times", sa.String(120)),
            sa.Column("restrictions", sa.Text()),
            sa.Column("terms_summary", sa.Text()),
            sa.Column("source_evidence", sa.Text()),
            sa.Column("rules_verified_at", sa.Date()),
            sa.Column("rules_review_interval_days", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("last_activity_check", sa.Date()),
            sa.Column("status", sa.String(30), nullable=False, server_default="needs_verification"),
            sa.Column("notes", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )

    group_indexes = {
        "ix_facebook_groups_area_status": ["area", "status"],
        "ix_facebook_groups_town_status": ["town", "status"],
        "ix_facebook_groups_name": ["name"],
        "ix_facebook_groups_area": ["area"],
        "ix_facebook_groups_town": ["town"],
        "ix_facebook_groups_village": ["village"],
        "ix_facebook_groups_county": ["county"],
        "ix_facebook_groups_postcode_area": ["postcode_area"],
        "ix_facebook_groups_category": ["category"],
        "ix_facebook_groups_status": ["status"],
    }
    for name, cols in group_indexes.items():
        if not _index_exists(bind, "facebook_groups", name):
            op.create_index(name, "facebook_groups", cols)

    if not _table_exists(bind, "facebook_group_rule_history"):
        op.create_table(
            "facebook_group_rule_history",
            sa.Column("id", sa.UUID(), primary_key=True),
            sa.Column(
                "group_id",
                sa.UUID(),
                sa.ForeignKey("facebook_groups.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("status", sa.String(30), nullable=False),
            sa.Column("terms_summary", sa.Text()),
            sa.Column("evidence", sa.Text()),
            sa.Column("verified_at", sa.Date(), nullable=False),
            sa.Column("verified_by", sa.UUID()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )

    if not _index_exists(bind, "facebook_group_rule_history", "ix_facebook_group_rule_history_group_id"):
        op.create_index(
            "ix_facebook_group_rule_history_group_id",
            "facebook_group_rule_history",
            ["group_id"],
        )

    if not _table_exists(bind, "facebook_group_posts"):
        op.create_table(
            "facebook_group_posts",
            sa.Column("id", sa.UUID(), primary_key=True),
            sa.Column(
                "group_id",
                sa.UUID(),
                sa.ForeignKey("facebook_groups.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("post_reference", sa.String(500)),
            sa.Column("posted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("posted_by", sa.UUID()),
            sa.Column("status", sa.String(30), nullable=False, server_default="posted"),
            sa.Column("notes", sa.Text()),
            sa.Column("result_notes", sa.Text()),
        )

    if not _index_exists(bind, "facebook_group_posts", "ix_facebook_group_posts_group_id"):
        op.create_index("ix_facebook_group_posts_group_id", "facebook_group_posts", ["group_id"])
    if not _index_exists(bind, "facebook_group_posts", "ix_facebook_group_posts_posted_at"):
        op.create_index("ix_facebook_group_posts_posted_at", "facebook_group_posts", ["posted_at"])


def downgrade():
    op.drop_table("facebook_group_posts")
    op.drop_table("facebook_group_rule_history")
    op.drop_table("facebook_groups")
