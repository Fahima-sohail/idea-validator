# Decision 003: Niche, trend and gap rules

Status: DRAFT, implementation branch `feat/analyst`.

Niche labels are copied from source-provided niche fields/tags; casefolded and whitespace-normalized keys group equivalent labels, while the original label is returned. Cards without a label are not assigned an invented niche.

Trend and gap rules are defined in [M7 API notes](../api/m7.md). Their numeric thresholds and keyword lists are operational project choices in `config/analyst.yaml`, not values provided by Project M7 or Guide Figure 1. The gap rule returns matched card IDs so a user can inspect its complaint/demand evidence.

Real top niches, gaps and missing-date share remain unreported until M6 has cards. Fixture output is not represented as project data.
