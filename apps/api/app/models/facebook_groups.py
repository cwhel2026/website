import uuid
from datetime import date, datetime
from sqlalchemy import Boolean, Date, DateTime, Integer, String, Text, ForeignKey, func, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class FacebookGroup(Base):
    __tablename__ = "facebook_groups"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    facebook_group_id: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    facebook_url: Mapped[str] = mapped_column(String(500))
    area: Mapped[str | None] = mapped_column(String(120), index=True)
    town: Mapped[str | None] = mapped_column(String(120), index=True)
    village: Mapped[str | None] = mapped_column(String(120), index=True)
    county: Mapped[str | None] = mapped_column(String(120), index=True)
    postcode_area: Mapped[str | None] = mapped_column(String(20), index=True)
    member_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    category: Mapped[str] = mapped_column(String(50), default="community", index=True)
    privacy_status: Mapped[str] = mapped_column(String(30), default="unknown")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    business_advertising_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    service_advertising_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    page_posts_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    shared_page_posts_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    external_links_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    before_after_images_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    promotional_offers_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    admin_approval_required: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    advertising_thread_required: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    max_post_frequency_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    permitted_days: Mapped[str | None] = mapped_column(String(120), nullable=True)
    permitted_times: Mapped[str | None] = mapped_column(String(120), nullable=True)
    restrictions: Mapped[str | None] = mapped_column(Text, nullable=True)
    terms_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    rules_verified_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    rules_review_interval_days: Mapped[int] = mapped_column(Integer, default=30)
    last_activity_check: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="needs_verification", index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (Index("ix_facebook_groups_area_status", "area", "status"), Index("ix_facebook_groups_town_status", "town", "status"))

class FacebookGroupRuleHistory(Base):
    __tablename__ = "facebook_group_rule_history"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("facebook_groups.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(30))
    terms_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[date] = mapped_column(Date)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class FacebookGroupPost(Base):
    __tablename__ = "facebook_group_posts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("facebook_groups.id", ondelete="CASCADE"), index=True)
    post_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    posted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="posted")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
