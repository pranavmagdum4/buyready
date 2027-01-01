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
- F2 `description_hard_to_read` warning (fewer than 4 words, all capitals, known abbreviations; changed while tuning, see below); dismissible
- UI (React + Vite): Upload and issues, and Review queue, with loading, empty and error states; simulated roles, no login
- Synthetic `data/sample_catalog.csv` (55 rows)
- 189 automated tests, all with fake providers

- Cost guard for paid providers: Claude defaults to `claude-haiku-5-5` at low effort, with no server-side fallbacks (Haiku 5.5 has none), `max_retries=0` and 1,000 output tokens; hitting the limit or a refusal is an error for that item, not retried
- Cost guard: model prices in config with the date checked; a model with no price is refused (Gemini until a price is added); a paid run asks about 10 items by default and needs confirmation of the item count, model and estimated maximum cost; the server refuses if its estimate is higher than what was confirmed
- Cost guard: every paid call recorded with tokens, estimated cost and the amount charged to the budget, including failed calls that return usage; `LLM_BUDGET_USD` (default 0.50) kept across restarts; a run stops before a call whose worst case exceeds what's left; timeouts charged at worst case
- F4 Buying policy: preferred supplier per UNSPSC class, global threshold with per-class overrides, changes limited to the policy owner and logged as `policy_changed` with before and after
- F4 Approval routing in decimal arithmetic, shown before submission and recalculated on the server at submission; exactly at the threshold is within policy; any price, total or status sent by the browser is ignored; 409 with a clear message for a superseded, changed or no-longer-buy-ready item
- F4 Preferred-alternative prompt with a Switch button, same commodity code first
- F5 Search across the active version of every catalog, buy-ready items only, with accepted fixes; ranked by tier (contracted, preferred, other), relevance and price, with badges and a "why this rank" explanation; every search logged with its result count
- F6 Metrics page: north star, input and guardrail metrics, each with definition, numerator, denominator, window and source; "no data yet" for zero denominators; AI spend and budget left; labelled "Demo data, not real usage" for sample data and the developer's own clicks
- UI: Search and request, Policies and Metrics screens; paid-run confirmation in the review queue
- Two more synthetic catalogs, `data/sample_catalog_harborline.csv` (24 rows) and `data/sample_catalog_summit.csv` (21 rows), overlapping with the first
- 270 automated tests, all with fake providers or the baseline
- Targeted runs: `targets` on preview and generate limits a run to named (line, kind) pairs, each of which must be flagged
- A run stops on an error that would repeat (authentication, rejected request, unknown model, rate limit)
- `python -m app.spend <db>` carries recorded spend from a temporary database into the main one, counting each call once
- One live smoke test of Claude Haiku 5.5 on 5 items ([results](live-smoke-test.md)): 5 calls, $0.000977, all suggestions left for review. Not an accuracy result

- F7 Synthetic eval set in `data/eval/`: 237 invented items with hand-written labels (true UNSPSC code or none, rules that should fire, planted near misses), split into a tuning set (118) and a held-out test set (119) before tuning
- F7 `python -m app.evals --split tuning|test`: precision and recall per rule code and issue type, near misses flagged, UNSPSC top-1 accuracy at 8 and 6 digits with no-match counted separately, accuracy by confidence bucket, provider, model, date and commit; writes [evals.md](evals.md) and `evals.json`. A second held-out run for the same setup needs `--rerun-reason`; paid providers stop at the estimate until confirmed and are charged to the main budget
- F7 results on the held-out set (synthetic, baseline): every error rule at 100% precision and recall (35/35); `price_outlier` precision 38% (5/13), **launch target missed**; UNSPSC right code 9/13, right "no match" 6/8
- Metrics page: UNSPSC suggestion accuracy and the offline false-flag rate now come from the held-out eval run, with a "Synthetic eval set" badge
- One eval run of Claude Haiku 5.5 on the held-out set (synthetic, 21 calls, $0.005124, no failed calls): right code 13/13 against the baseline's 9/13, right "no match" 6/8 against 6/8. PRD target (beat the baseline on both) **not met**. Shown beside the baseline in [evals.md](evals.md), on the metrics page and in the README
- README reorganised: results and the search screenshot first; a "Product decisions and what I learned" section; endpoints moved to [api.md](api.md) and the other screenshots to [screenshots.md](screenshots.md)
- 331 automated tests

### Fixed
- The baseline's "Match score 0.00" no longer shows on no-match cards
- Upload and issues: the "Resolved" stat card and the re-upload comparison no longer look contradictory; the card is now "Fixed in BuyReady" (accepted suggestions in this version) and the comparison reads "fixed by this upload / still open / new in this version"

### Changed
- Tuned on the tuning set only ([log](../data/eval/tuning_log.md)): `description_hard_to_read` flags fewer than 3 words (was 4) and vowel-less mixed-case abbreviations such as "Ntbk"; `uom_pack_conflict` treats "dozen" as a pack; baseline `keyword-baseline-v2` (`keywords-v2`) adds a few synonyms and ignores accessory phrases such as "mouse pad" and "desk lamp". `price_outlier` unchanged: no variant tried reached its target
- PRD v0.5: F7 as built (US-7.3 tuning and held-out sets), rule changes from tuning, the UNSPSC target set from the first baseline run
- PRD v0.4: US-3.7 cost guard; F4, F5 and F6 specified as built (threshold boundary, server-side recalculation, 409s, ranking tie-break, result explanations, metric sources, AI spend, demo label)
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
