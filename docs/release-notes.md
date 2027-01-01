# Release notes

BuyReady uses [semantic versioning](https://semver.org). Versions before 1.0 may change behaviour between minor releases.

## Unreleased

### Added
- Product documentation: [problem statement](problem-statement.md), [personas](personas.md), [PRD](prd.md), [roadmap](roadmap.md) and [competitive review](competitive-review.md)
- Repository scaffold: FastAPI backend skeleton with a health endpoint and test, environment template, README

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
