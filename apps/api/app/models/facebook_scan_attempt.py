"""Persistent public search discovery attempts and monthly API quota accounting."""
from datetime import datetime
from sqlalchemy import DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class FacebookScanAttempt(Base):
    __tablename__ = "facebook_scan_attempts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    area: Mapped[str] = mapped_column(String(120), nullable=False)
    town: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    result_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (Index("ix_facebook_scan_attempts_started", "started_at"),)
