"""Link M6 cards to the M7 niche records."""
from alembic import op
import sqlalchemy as sa

revision = "004_card_niche_link"
down_revision = "003_card_stage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cards", sa.Column("niche_id", sa.String(80), nullable=True))
    op.create_foreign_key("fk_cards_niche_id_niches", "cards", "niches", ["niche_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint("fk_cards_niche_id_niches", "cards", type_="foreignkey")
    op.drop_column("cards", "niche_id")
