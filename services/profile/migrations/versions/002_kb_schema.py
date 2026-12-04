"""Add M6 knowledge base tables."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "002_kb_schema"
down_revision = "001_profile_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cards",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("normalized_name", sa.Text(), nullable=False, unique=True),
        sa.Column("one_liner", sa.Text(), nullable=False),
        sa.Column("problem", sa.Text()), sa.Column("customer", sa.Text()), sa.Column("niche", sa.Text()),
        sa.Column("published_at", sa.Date()), sa.Column("full_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "card_sources",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("card_id", sa.String(80), sa.ForeignKey("cards.id", ondelete="CASCADE"), nullable=False),
        sa.Column("platform", sa.String(40), nullable=False), sa.Column("url", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("platform", "url", name="uq_card_sources_platform_url"),
    )
    op.create_index("ix_card_sources_card_id", "card_sources", ["card_id"])
    op.create_table(
        "kb_chunks",
        sa.Column("id", sa.String(120), primary_key=True),
        sa.Column("card_id", sa.String(80), sa.ForeignKey("cards.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_no", sa.Integer(), nullable=False), sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source", sa.String(40), nullable=False), sa.Column("url", sa.Text(), nullable=False),
        sa.Column("published_at", sa.Date()),
    )
    op.create_index("ix_kb_chunks_card_id", "kb_chunks", ["card_id"])
    op.create_table(
        "ingestion_runs", sa.Column("run_id", sa.String(80), primary_key=True),
        sa.Column("source", sa.String(40), nullable=False), sa.Column("added", sa.Integer(), nullable=False),
        sa.Column("dropped", sa.Integer(), nullable=False), sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "niches", sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True), sa.Column("size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("trend_slope", sa.Float(), nullable=False, server_default="0"),
    )
    op.create_table(
        "niche_stats", sa.Column("niche_id", sa.String(80), sa.ForeignKey("niches.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("month", sa.String(7), primary_key=True), sa.Column("launches", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("mentions", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("niche_stats")
    op.drop_table("niches")
    op.drop_table("ingestion_runs")
    op.drop_index("ix_kb_chunks_card_id", table_name="kb_chunks")
    op.drop_table("kb_chunks")
    op.drop_index("ix_card_sources_card_id", table_name="card_sources")
    op.drop_table("card_sources")
    op.drop_table("cards")
