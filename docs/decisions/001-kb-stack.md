# Decision 001: M6 storage and embedding stack

Status: DRAFT, implementation branch `feat/kb`.

## Choice

- Store canonical cards, sources, chunks and ingestion runs in the existing Postgres application database, following Guide Figure 1. The new `002_kb_schema` migration adds the M6 tables.
- Use SQLite-Vec `0.1.9` as an embedded vector index in the single file `data/vector_store/kb.sqlite3` (configured by `VECTOR_DB_PATH`). It is persisted on the `kb-vector-data` Compose volume. FTS5 in the same SQLite file provides keyword retrieval.
- Use FastEmbed `0.9.1` with `BAAI/bge-small-en-v1.5` (384 dimensions). Its supported-model metadata reports `0.067 GB` (about 67.4 MB). Its local cache is `.cache/fastembed`, ignored by Git and bind-mounted into Compose.
- Combine vector and keyword ranks with reciprocal rank fusion, then apply date, source and niche filters and return evidence chunks retaining `card_id#cN` ids.

## Verification

- `python -c "import sqlite3,sqlite_vec; c=sqlite3.connect(':memory:'); c.enable_load_extension(True); sqlite_vec.load(c); c.enable_load_extension(False); print(c.execute('select vec_version()').fetchone()[0]); c.execute('create virtual table vectors using vec0(embedding float[3])'); c.execute('insert into vectors(embedding) values (?)', ('[0.1,0.2,0.3]',)); print(c.execute('select count(*) from vectors').fetchone()[0])` printed `v0.1.9` and `1`.
- Installed and pinned versions: FastEmbed `0.9.1`, SQLite-Vec `0.1.9`, SQLAlchemy `2.0.51`, Psycopg `3.3.6` (see `services/kb/requirements.txt`). The fixture suite exercises persistent vector insert/search using SQLite-Vec.
- The BGE model is listed by installed FastEmbed as 384-dimensional and 0.067 GB. A real embedding call was attempted with cache `.cache/fastembed`; it failed because this environment could not resolve `huggingface.co` (`NameResolutionError`). The weights are not present in this checkout's cache, so a production embedding run has not been verified here. No partial model weights are committed.

## Limits

The retrieval combination and storage choice are implementation decisions because Guide §3 and Project M6 do not specify a vector library, embedding model, ranking formula or filter parameter names. Search quality still needs the 20 hand-written queries required by Project M6.
