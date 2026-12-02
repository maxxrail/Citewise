"""AI crawler analytics (Module 7): one row per ingested log file, one row per AI-bot hit or
AI-referred human visit. All other traffic (people, ordinary search crawlers, monitors) is
counted on the ingest row (`other_hits`), not stored: it is most of any log and none of
the metrics need it line by line."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from citewise.core.db import Base
from citewise.models.brand import utcnow


class CrawlIngest(Base):
    __tablename__ = "crawl_ingests"
    # Re-ingesting the same file for the same brand replaces its events (idempotent).
    __table_args__ = (UniqueConstraint("brand_id", "file_sha256", name="uq_crawl_ingest_file"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    source: Mapped[str] = mapped_column(Text, nullable=False)  # file name as given
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    fmt: Mapped[str] = mapped_column(String(16), nullable=False)  # combined | csv
    lines: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parsed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    other_hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bot_hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    referral_hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    first_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    peak_mb: Mapped[float | None] = mapped_column(Float, nullable=True)  # tracemalloc peak
    stats: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class CrawlEvent(Base):
    __tablename__ = "crawl_events"
    __table_args__ = (Index("ix_crawl_events_brand_kind_ts", "brand_id", "kind", "ts"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    ingest_id: Mapped[int] = mapped_column(
        ForeignKey("crawl_ingests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)  # bot | referral
    bot: Mapped[str | None] = mapped_column(String(64), nullable=True)  # UA token
    vendor: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category: Mapped[str | None] = mapped_column(String(16), nullable=True)
    verification: Mapped[str | None] = mapped_column(String(12), nullable=True)
    product: Mapped[str | None] = mapped_column(String(32), nullable=True)  # referral source
    ip: Mapped[str] = mapped_column(String(45), nullable=False)
    method: Mapped[str] = mapped_column(String(8), nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)  # normalised, no query
    status: Mapped[int] = mapped_column(Integer, nullable=False)
    bytes: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), nullable=False, default=0
    )
