from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from jobs.ingestion.backfill_sources import backfill
from jobs.ingestion.pipeline import IngestionPipeline, _card_id_for_url, _insert_card_do_nothing, _normalized_name, _record, backfill_missing_chunks
from libs.schemas.models import SearchRequest
from services.kb.models import Card, CardChunk, CardSource, IngestionRun, KbBase
from services.kb.service import KnowledgeBase
from services.kb.vector_store import EmbeddedVectorStore


class FixtureEncoder:
    def embed(self, texts):
        return [np.array([1.0, 0.0, 0.0], dtype=np.float32) for _ in texts]

    def query_embed(self, texts):
        values = [texts] if isinstance(texts, str) else texts
        return [np.array([1.0, 0.0, 0.0], dtype=np.float32) for _ in values]


def fixture_system(tmp_path):
    db_path = tmp_path / "kb-test.sqlite3"
    vector_path = tmp_path / "vectors.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    KbBase.metadata.create_all(engine)
    store = EmbeddedVectorStore(vector_path, dimension=3)
    url = f"sqlite:///{db_path}"
    pipeline = IngestionPipeline(url, vector_path, "fixture", tmp_path, encoder=FixtureEncoder(), vector_store=store)
    kb = KnowledgeBase(url, vector_path, "fixture", tmp_path, encoder=FixtureEncoder(), vector_store=store)
    return engine, pipeline, kb


def test_dedupe_normalized_name_and_url(tmp_path):
    _, pipeline, _ = fixture_system(tmp_path)
    path = tmp_path / "raw.jsonl"
    rows = [
        {"url": "https://github.com/a/project", "text": "Cloud Note\nA searchable note tool", "fetched_at": "2026-01-01T00:00:00Z"},
        {"url": "https://github.com/b/other", "text": "cloud-note\nDifferent content", "fetched_at": "2026-01-01T00:00:00Z"},
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    assert pipeline.ingest_file(path, "github") == {"added": 1, "dropped": 1}


def test_ingestion_idempotent_and_records_runs(tmp_path):
    engine, pipeline, _ = fixture_system(tmp_path)
    path = tmp_path / "raw.jsonl"
    raw = {"url": "https://github.com/a/project", "text": "Cloud Note is a searchable note tool.",
           "fetched_at": "2026-01-01T00:00:00Z", "published_at": "2026-01-01"}
    path.write_text(json.dumps(raw) + "\n", encoding="utf-8")
    assert pipeline.ingest_file(path, "github") == {"added": 1, "dropped": 0}
    assert pipeline.ingest_file(path, "github") == {"added": 0, "dropped": 1}
    with Session(engine) as db:
        assert len(list(db.scalars(select(Card)))) == 1
        assert len(list(db.scalars(select(CardChunk)))) == 1
        assert len(list(db.scalars(select(IngestionRun)))) == 2


def test_ingestion_persists_source_link_for_each_inserted_card(tmp_path):
    engine, pipeline, _ = fixture_system(tmp_path)
    path = tmp_path / "source-link.jsonl"
    raw = {"url": "https://github.com/a/source-link", "source": "github",
           "text": "Source Link Project\nA project with provenance.",
           "fetched_at": "2026-12-04T00:00:00Z"}
    path.write_text(json.dumps(raw) + "\n", encoding="utf-8")

    assert pipeline.ingest_file(path, "github") == {"added": 1, "dropped": 0}
    with Session(engine) as db:
        card = db.get(Card, _card_id_for_url(raw["url"]))
        sources = list(db.scalars(select(CardSource).where(CardSource.card_id == card.id)))
        assert len(sources) == 1
        assert (sources[0].platform, sources[0].url) == ("github", raw["url"])


def test_cross_source_same_card_id_is_dropped_without_primary_key_conflict(tmp_path, caplog):
    caplog.set_level("INFO", logger="ingestion")
    engine, pipeline, _ = fixture_system(tmp_path)
    url = "https://github.com/example/shared-project"
    first = tmp_path / "github.jsonl"
    second = tmp_path / "hn.jsonl"
    first.write_text(json.dumps({"url": url, "text": "GitHub Project\nRepository description", "fetched_at": "2026-12-04T00:00:00Z"}) + "\n", encoding="utf-8")
    second.write_text(json.dumps({"url": url, "text": "Show HN Project\nDiscussion description", "fetched_at": "2026-12-04T00:00:00Z"}) + "\n", encoding="utf-8")

    assert pipeline.ingest_file(first, "github") == {"added": 1, "dropped": 0}
    assert pipeline.ingest_file(second, "hn") == {"added": 0, "dropped": 1}
    assert "reason=card_id_exists" in caplog.text
    with Session(engine) as db:
        assert len(list(db.scalars(select(Card)))) == 1
        assert len(list(db.scalars(select(CardSource)))) == 1


def test_duplicate_card_id_within_input_batch_is_dropped_with_reason(tmp_path, caplog):
    caplog.set_level("INFO", logger="ingestion")
    _, pipeline, _ = fixture_system(tmp_path)
    url = "https://github.com/example/in_batch"
    path = tmp_path / "duplicates.jsonl"
    rows = [
        {"url": url, "text": "GitHub Project\nRepository description", "fetched_at": "2026-12-04T00:00:00Z"},
        {"url": url, "text": "Alternate Project Name\nSecond source record", "fetched_at": "2026-12-04T00:00:00Z"},
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")

    assert pipeline.ingest_file(path, "github") == {"added": 1, "dropped": 1}
    assert "reason=card_id_duplicate_in_batch" in caplog.text


def test_card_insert_uses_on_conflict_do_nothing_for_primary_key(tmp_path):
    engine, _, _ = fixture_system(tmp_path)
    values = {
        "id": "card_safe_insert",
        "name": "Safe Insert",
        "normalized_name": "safe insert",
        "one_liner": "Safe insert test",
        "full_text": "Safe insert test",
        "published_at": None,
        "niche": None,
        "stage": "unknown",
    }
    with Session(engine) as db:
        assert _insert_card_do_nothing(db, values) is True
        db.commit()
    with Session(engine) as db:
        assert _insert_card_do_nothing(db, values) is False
        db.commit()


def test_search_returns_known_card_and_applies_filters(tmp_path):
    _, pipeline, kb = fixture_system(tmp_path)
    path = tmp_path / "raw.jsonl"
    raw = {"url": "https://github.com/a/project", "text": "Cloud Note helps teams search project notes.", "niche": "productivity",
           "fetched_at": "2026-01-01T00:00:00Z", "published_at": "2026-01-01"}
    path.write_text(json.dumps(raw) + "\n", encoding="utf-8")
    pipeline.ingest_file(path, "github")
    result = kb.search(SearchRequest(query="search project notes", source="github", date_from="2025-12-01", limit=5))
    assert result.evidence[0].evidence_id.startswith("card_") and result.evidence[0].evidence_id.endswith("#c1")
    assert result.evidence[0].url == raw["url"]
    assert kb.search(SearchRequest(query="search project notes", source="hackernews")).evidence == []
    assert kb.search(SearchRequest(query="search project notes", niche="productivity")).evidence
    assert kb.search(SearchRequest(query="search project notes", niche="healthcare")).evidence == []


def test_text_cleaner_and_schema_record():
    row = _record({"url": "https://example.com", "text": "Project <!-- hidden --> <script>no</script> launch"}, "github")
    assert row and "hidden" not in row["full_text"] and "no" not in row["full_text"]
    assert _normalized_name("My--PROJECT") == "my project"


def test_failed_embedding_does_not_create_partial_card(tmp_path):
    engine, pipeline, _ = fixture_system(tmp_path)

    class BrokenEncoder:
        def embed(self, texts):
            raise RuntimeError("model unavailable")

    pipeline.encoder = BrokenEncoder()
    path = tmp_path / "raw.jsonl"
    path.write_text(json.dumps({"url": "https://github.com/a/project", "text": "Cloud Note searchable tool"}), encoding="utf-8")
    try:
        pipeline.ingest_file(path, "github")
    except RuntimeError as exc:
        assert str(exc) == "model unavailable"
    else:
        raise AssertionError("expected embedding failure")
    with Session(engine) as db:
        assert list(db.scalars(select(Card))) == []
        assert list(db.scalars(select(CardChunk))) == []


def test_backfill_attaches_every_exact_raw_source_match_only(tmp_path):
    engine, _, _ = fixture_system(tmp_path)
    url = "https://github.com/example/multi-source"
    card_id = _card_id_for_url(url)
    with Session(engine) as db:
        db.add(Card(id=card_id, name="Existing", normalized_name="existing", one_liner="", full_text="Existing card",
                    published_at=None, niche=None, stage="unknown"))
        db.commit()
    for source in ("github", "hn"):
        directory = tmp_path / "raw" / source
        directory.mkdir(parents=True)
        raw = {"source": source, "url": url, "fetched_at": "2026-12-04T00:00:00Z", "text": "Public text"}
        (directory / "items.jsonl").write_text(json.dumps(raw) + "\n", encoding="utf-8")

    result = backfill(f"sqlite:///{tmp_path / 'kb-test.sqlite3'}", tmp_path / "raw", apply=True)

    assert result["matched_unique_cards"] == 1
    assert result["source_links_added_by_source"] == {"github": 1, "hn": 1}
    with Session(engine) as db:
        links = list(db.scalars(select(CardSource).where(CardSource.card_id == card_id)))
        assert {link.platform for link in links} == {"github", "hn"}


def test_backfill_missing_chunks_indexes_existing_cards_with_exact_sources(tmp_path):
    engine, pipeline, kb = fixture_system(tmp_path)
    url = "https://github.com/example/existing-card"
    card_id = _card_id_for_url(url)
    with Session(engine) as db:
        db.add(Card(id=card_id, name="Existing Project", normalized_name="existing project",
                    one_liner="Existing searchable project", full_text="Existing searchable project text.",
                    published_at=None, niche=None, stage="unknown"))
        db.add(CardSource(id="src_existing", card_id=card_id, platform="github", url=url,
                          fetched_at=datetime(2026, 12, 4, tzinfo=timezone.utc)))
        db.commit()

    result = backfill_missing_chunks(pipeline)

    assert result == {"cards_indexed": 1, "chunks_indexed": 1, "cards_without_source": 0}
    found = kb.search(SearchRequest(query="existing searchable project", limit=5))
    assert found.evidence[0].evidence_id == f"{card_id}#c1"
    assert found.evidence[0].url == url
    assert backfill_missing_chunks(pipeline) == {"cards_indexed": 0, "chunks_indexed": 0, "cards_without_source": 0}
