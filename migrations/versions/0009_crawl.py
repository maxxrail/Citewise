"""crawl analytics: crawl_ingests, crawl_events

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIG = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "crawl_ingests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("brand_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("fmt", sa.String(length=16), nullable=False),
        sa.Column("lines", sa.Integer(), nullable=False),
        sa.Column("parsed", sa.Integer(), nullable=False),
        sa.Column("skipped", sa.Integer(), nullable=False),
        sa.Column("other_hits", sa.Integer(), nullable=False),
        sa.Column("bot_hits", sa.Integer(), nullable=False),
        sa.Column("referral_hits", sa.Integer(), nullable=False),
        sa.Column("first_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("seconds", sa.Float(), nullable=False),
        sa.Column("peak_mb", sa.Float(), nullable=True),
        sa.Column("stats", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("brand_id", "file_sha256", name="uq_crawl_ingest_file"),
    )
    op.create_index("ix_crawl_ingests_brand_id", "crawl_ingests", ["brand_id"])
    op.create_table(
        "crawl_events",
        sa.Column("id", BIG, nullable=False),
        sa.Column("ingest_id", sa.Integer(), nullable=False),
        sa.Column("brand_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("bot", sa.String(length=64), nullable=True),
        sa.Column("vendor", sa.String(length=32), nullable=True),
        sa.Column("category", sa.String(length=16), nullable=True),
        sa.Column("verification", sa.String(length=12), nullable=True),
        sa.Column("product", sa.String(length=32), nullable=True),
        sa.Column("ip", sa.String(length=45), nullable=False),
        sa.Column("method", sa.String(length=8), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("status", sa.Integer(), nullable=False),
        sa.Column("bytes", BIG, nullable=False),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ingest_id"], ["crawl_ingests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_crawl_events_ingest_id", "crawl_events", ["ingest_id"])
    op.create_index("ix_crawl_events_brand_kind_ts", "crawl_events", ["brand_id", "kind", "ts"])


def downgrade() -> None:
    op.drop_index("ix_crawl_events_brand_kind_ts", table_name="crawl_events")
    op.drop_index("ix_crawl_events_ingest_id", table_name="crawl_events")
    op.drop_table("crawl_events")
    op.drop_index("ix_crawl_ingests_brand_id", table_name="crawl_ingests")
    op.drop_table("crawl_ingests")
