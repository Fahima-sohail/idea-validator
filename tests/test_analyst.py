from __future__ import annotations

from datetime import date

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from services.analyst.analyst import NicheAnalyst, load_config
from services.kb.models import Card, CardSource, KbBase, Niche, NicheStat


def fixture_analyst(tmp_path):
    db_path = tmp_path / "analyst.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    KbBase.metadata.create_all(engine)
    cards = [
        Card(id="launch-1", name="Devtool One", normalized_name="devtool one", one_liner="", full_text="A developer tool.",
             niche="developer tools", stage="launched", published_at=date(2026, 1, 12)),
        Card(id="launch-2", name="Devtool Two", normalized_name="devtool two", one_liner="", full_text="Another developer tool.",
             niche="developer tools", stage="launched", published_at=date(2026, 2, 12)),
        Card(id="launch-3", name="Devtool Three", normalized_name="devtool three", one_liner="", full_text="A third developer tool.",
             niche="developer tools", stage="launched", published_at=date(2026, 2, 20)),
        Card(id="need-1", name="Need Alpha", normalized_name="need alpha", one_liner="", full_text="Teams need a better scheduling workflow.",
             niche="scheduling", stage="unknown", published_at=date(2026, 2, 5)),
        Card(id="need-2", name="Slow Beta", normalized_name="slow beta", one_liner="", full_text="The current scheduling process is slow.",
             niche="scheduling", stage="unknown", published_at=date(2026, 3, 5)),
        Card(id="undated", name="Unpublished", normalized_name="unpublished", one_liner="", full_text="An undated record.",
             niche=None, stage="unknown", published_at=None),
    ]
    with Session(engine) as db:
        db.add_all(cards)
        for card in cards:
            source = "github" if card.stage == "launched" else "hackernews"
            db.add(CardSource(id="src-" + card.id, card_id=card.id, platform=source, url="https://example.test/" + card.id,
                              fetched_at=__import__("datetime").datetime(2026, 4, 1)))
        db.commit()
    config = load_config("config/analyst.yaml")
    return engine, NicheAnalyst(f"sqlite:///{db_path}", config)


def test_niches_and_monthly_trends_use_card_labels_and_dates(tmp_path):
    engine, analyst = fixture_analyst(tmp_path)
    result = analyst.refresh()
    by_name = {item.name: item for item in result["niches"]}
    assert set(by_name) == {"developer tools", "scheduling"}
    assert by_name["developer tools"].trend == "rising"
    assert by_name["scheduling"].trend == "flat"
    assert analyst._trend([5, 5])[0] == "saturated"
    trend = next(item for item in result["trends"] if item.name == "developer tools")
    assert trend.monthly == [
        {"month": "2026-01", "launches": 1, "mentions": 1},
        {"month": "2026-02", "launches": 2, "mentions": 2},
    ]
    with Session(engine) as db:
        assert len(list(db.scalars(select(Niche)))) == 2
        assert len(list(db.scalars(select(NicheStat)))) == 4
        assert db.get(Card, "launch-1").niche_id is not None
        assert db.get(Card, "undated").niche_id is None


def test_gap_rule_requires_demand_evidence_and_few_products(tmp_path):
    _, analyst = fixture_analyst(tmp_path)
    result = analyst.refresh()
    gap = result["gaps"][0]
    assert gap.name == "scheduling"
    assert gap.complaint_cards == 2 and gap.product_count == 0
    assert gap.evidence_card_ids == ["need-1", "need-2"]


def test_missing_date_share_is_reported(tmp_path):
    _, analyst = fixture_analyst(tmp_path)
    result = analyst.refresh()
    assert result["coverage"] == {"cards": 6, "missing_published_at": 1, "missing_published_at_share": 1 / 6}


def test_niche_refresh_includes_cards_without_source_link(tmp_path):
    engine, analyst = fixture_analyst(tmp_path)
    with Session(engine) as db:
        db.add(Card(id="unlinked", name="Unlinked", normalized_name="unlinked", one_liner="", full_text="A tagged card.",
                    niche="source unknown", stage="unknown", published_at=date(2026, 4, 1)))
        db.commit()

    result = analyst.refresh()

    assert next(item for item in result["niches"] if item.name == "source unknown").size == 1
