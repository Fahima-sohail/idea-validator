"""M2 application and profile schema with the M13 trace index contract."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "001_profile_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("hash", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=False)

    op.create_table(
        "profiles",
        sa.Column("user_id", sa.String(80), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("skills", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("hours", sa.Float(), nullable=False),
        sa.Column("weeks_available", sa.Integer(), nullable=False),
        sa.Column("team", sa.Integer(), nullable=False),
        sa.Column("compute", sa.String(40), nullable=False),
        sa.Column("goal", sa.String(80), nullable=False),
        sa.Column("interests", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        # ADDED: incremented on profile updates and used to separate cached outputs.
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "ideas",
        sa.Column("id", sa.String(120), primary_key=True),
        sa.Column("user_id", sa.String(80), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("source", sa.String(24), nullable=False),
    )
    op.create_table(
        "idea_versions",
        sa.Column("idea_id", sa.String(120), sa.ForeignKey("ideas.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "verdicts",
        sa.Column("id", sa.String(120), primary_key=True),
        sa.Column("version_id", sa.String(140), nullable=False),
        sa.Column("verdict", sa.String(32), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
    )
    op.create_index("ix_verdicts_version_id", "verdicts", ["version_id"], unique=False)
    op.create_table(
        "dimension_scores",
        sa.Column("verdict_id", sa.String(120), sa.ForeignKey("verdicts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("dimension", sa.String(32), primary_key=True),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("conf", sa.Float(), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.create_table(
        "approvals",
        sa.Column("run_id", sa.String(120), primary_key=True),
        sa.Column("action", sa.String(100), primary_key=True),
        sa.Column("decision", sa.String(24), nullable=False),
    )
    op.create_table(
        "conversations",
        sa.Column("idea_id", sa.String(120), sa.ForeignKey("ideas.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("turns", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )

    # M13 creates this index on demand today. Make the migration safe if that ran first.
    op.execute("""
        CREATE TABLE IF NOT EXISTS traces_index (
            run_id TEXT NOT NULL,
            step_id INTEGER NOT NULL,
            parent_step INTEGER NULL,
            agent TEXT NOT NULL,
            kind TEXT NOT NULL,
            tool TEXT NULL,
            ts TIMESTAMPTZ NOT NULL,
            path TEXT NOT NULL,
            record_json JSONB NOT NULL,
            cost NUMERIC NULL,
            latency NUMERIC NULL,
            status TEXT NULL,
            PRIMARY KEY (run_id, step_id)
        )
    """)
    op.execute("ALTER TABLE traces_index ADD COLUMN IF NOT EXISTS cost NUMERIC NULL")
    op.execute("ALTER TABLE traces_index ADD COLUMN IF NOT EXISTS latency NUMERIC NULL")
    op.execute("ALTER TABLE traces_index ADD COLUMN IF NOT EXISTS status TEXT NULL")


def downgrade() -> None:
    op.drop_table("traces_index")
    op.drop_table("conversations")
    op.drop_table("approvals")
    op.drop_table("dimension_scores")
    op.drop_index("ix_verdicts_version_id", table_name="verdicts")
    op.drop_table("verdicts")
    op.drop_table("idea_versions")
    op.drop_table("ideas")
    op.drop_table("profiles")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
