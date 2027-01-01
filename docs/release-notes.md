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

- F3 Suggestions, generated only by an explicit action: UNSPSC codes for items with `unspsc_not_accepted` issues and cleaner descriptions for items flagged `description_hard_to_read`. Providers: offline keyword baseline (default), Claude and Gemini behind one interface
- F3 No-match answers are stored and shown ("No suitable code on the accepted list"); a code is never forced
- F3 Validation in code: code on the accepted list, confidence between 0 and 1, rationale trimmed, description preservation check; failures stored as `invalid` and logged as `suggestion_invalid`
- F3 Catalog text passed to models as escaped JSON data in delimited tags; tested with a provider that obeys injected instructions
- F3 Input fingerprint (provider, model, prompt version, item fields, accepted list): the same suggestion is never requested twice; an unchanged pending or no-match answer is reused on a new version
- F3 Provenance on every suggestion (provider, the model that answered, prompt version) and labelled confidence (match score or model-reported confidence)
- F3 Review: accept re-runs the rules on the whole version; 409 with no change if the version is superseded, the value changed or the suggestion was already decided; supplier's original value kept next to the current value; `suggestion_shown` logged once per suggestion
- F1 US-1.3 accepted fixes carry over to a re-upload when the supplier's value is unchanged
- F1 US-1.4 corrected CSV download, with spreadsheet formula cells neutralised and restored on re-upload
- F2 `description_hard_to_read` warning (fewer than 4 words, all capitals, known abbreviations); dismissible
- UI (React + Vite): Upload and issues, and Review queue, with loading, empty and error states; simulated roles, no login
- Synthetic `data/sample_catalog.csv` (55 rows)
- 189 automated tests, all with fake providers

### Changed
- PRD v0.3: F3 rewritten (separate generate action, no-match, untrusted text, provenance, 409 refusals, whole-version re-run), US-1.4 added, known limitations
- PRD v0.2: repositioned from validation to proposed fixes and quality checks; re-upload versioning; accepted code and UOM lists; price outlier and dismissal rules specified in full; selection metrics split into preferred, contracted and either

### Planned for v0.1.0 (MVP)
- F1 Catalog CSV ingestion with schema validation, and re-upload as a new version
- F2 Deterministic quality rules: missing fields, duplicates, price outliers, UOM mismatches, UNSPSC codes missing or not on the buyer's accepted list
- F3 AI enrichment (UNSPSC and description suggestions with confidence) and a review queue
- F4 Guided buying rules: preferred supplier per UNSPSC class, spend-threshold routing
- F5 Buyer search with contracted and preferred items ranked first
- F6 Event telemetry and a metrics page
- F7 Labelled synthetic eval catalog and an eval script writing `docs/evals.md`
