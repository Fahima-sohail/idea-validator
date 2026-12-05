"""Track source-provided launch stage for M7 product counts."""
from alembic import op
import sqlalchemy as sa

revision = "003_card_stage"
down_revision = "002_kb_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cards", sa.Column("stage", sa.String(32), nullable=False, server_default="unknown"))


def downgrade() -> None:
    op.drop_column("cards", "stage")
