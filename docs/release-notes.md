# Release notes

BuyReady uses [semantic versioning](https://semver.org). Versions before 1.0 may change behaviour between minor releases.

## Unreleased

### Added
- Product documentation: [problem statement](problem-statement.md), [personas](personas.md), [PRD](prd.md), [roadmap](roadmap.md) and [competitive review](competitive-review.md)
- Repository scaffold: FastAPI backend skeleton with a health endpoint and test, environment template, README

- F1 Catalog ingestion API: CSV upload with file-level schema validation (required columns, UTF-8, size and row limits, one currency per catalog); every row stored with its own internal ID; CSV template endpoint
- F1 Re-upload: a corrected CSV creates a new active version; old versions are kept; the response lists issues resolved, remaining and new
- F2 Quality rules API: `missing_required_field`, `duplicate_item`, `price_outlier` (scaled MAD within UNSPSC class, UOM and currency, with a defined MAD = 0 fallback), `uom_mismatch`, `unspsc_not_accepted` (checked against the buyer's accepted code list)
- F2 Dismissals for judgment-based flags only, with a required reason; dismissals survive re-runs and carry over to re-uploads with unchanged data
- Event log: `upload`, `issue_flagged` (once per issue fingerprint per catalog) and `issue_dismissed`
- Buyer's accepted lists: 44 UNSPSC codes, checked against a public UNSPSC lookup, and 14 units of measure
- 86 automated tests

### Changed
- PRD v0.2: repositioned from validation to proposed fixes and quality checks; re-upload versioning; accepted code and UOM lists; price outlier and dismissal rules specified in full; selection metrics split into preferred, contracted and either

### Planned for v0.1.0 (MVP)
- F1 Catalog CSV ingestion with schema validation, and re-upload as a new version
- F2 Deterministic quality rules: missing fields, duplicates, price outliers, UOM mismatches, UNSPSC codes missing or not on the buyer's accepted list
- F3 AI enrichment (UNSPSC and description suggestions with confidence) and a review queue
- F4 Guided buying rules: preferred supplier per UNSPSC class, spend-threshold routing
- F5 Buyer search with contracted and preferred items ranked first
- F6 Event telemetry and a metrics page
- F7 Labelled synthetic eval catalog and an eval script writing `docs/evals.md`
