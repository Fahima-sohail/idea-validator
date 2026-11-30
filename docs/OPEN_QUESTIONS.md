# Open Questions

## Guide §3: Internal endpoint field shapes

The guide names endpoint purposes and broad inputs/outputs but does not define JSON field names or shapes for several payloads. The following minimal fields are marked `ADDED:` in `libs/schemas/endpoints.py` and are the simplest representations of the stated capabilities:

- M5 `/fetch`: `FetchRequest.url` identifies the page; `FetchResponse.text` carries sanitized fetched text.
- M6 `/search`: `SearchRequest.query` and `SearchRequest.filters` represent the described query and filters; their field names and the filter shape are not specified; `SearchResponse.evidence_items` carries the ranked evidence items.
- M10 `/score`: the rubric is represented as a JSON object because its structure is not specified.
- M11 `/verdict` and `/whatif`: `config` is represented as a JSON object because its structure is not specified.
- M12 `/check`: `ClaimCheck.claim` and the per-claim response collection/key are not defined; `evidence_ids` and `supported` are named in the guide.
- M13 `/runs/{id}/trace`: `TraceReadRequest.run_id` maps the path identifier; `TraceReadResponse.records` is the collection wrapper.

## Guide §2.3: Verdict example scores placeholder

The verdict example uses a comment placeholder for its six scores, so it is not itself valid JSON. For validation, the test builds one score for each required dimension from the concrete Guide §2.2 dimension-score example. The values are test fixtures, not project evidence.
