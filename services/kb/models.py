from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class KbBase(DeclarativeBase):
    pass


class Card(KbBase):
    __tablename__ = "cards"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    one_liner: Mapped[str] = mapped_column(Text, nullable=False)
    problem: Mapped[str | None] = mapped_column(Text)
    customer: Mapped[str | None] = mapped_column(Text)
    niche: Mapped[str | None] = mapped_column(Text)
    niche_id: Mapped[str | None] = mapped_column(ForeignKey("niches.id", ondelete="SET NULL"))
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    published_at: Mapped[object | None] = mapped_column(Date)
    full_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CardSource(KbBase):
    __tablename__ = "card_sources"
    __table_args__ = (UniqueConstraint("platform", "url", name="uq_card_sources_platform_url"),)
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    fetched_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)


class CardChunk(KbBase):
    __tablename__ = "kb_chunks"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_no: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[object | None] = mapped_column(Date)


class IngestionRun(KbBase):
    __tablename__ = "ingestion_runs"
    run_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    added: Mapped[int] = mapped_column(Integer, nullable=False)
    dropped: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)


class Niche(KbBase):
    __tablename__ = "niches"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trend_slope: Mapped[float] = mapped_column(Float, nullable=False, default=0)


class NicheStat(KbBase):
    __tablename__ = "niche_stats"
    niche_id: Mapped[str] = mapped_column(ForeignKey("niches.id", ondelete="CASCADE"), primary_key=True)
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    launches: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mentions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
