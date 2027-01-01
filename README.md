# BuyReady

**An AI catalog quality and guided buying assistant for procurement catalogs.**

A supplier uploads a catalog. BuyReady checks its data quality with deterministic rules, suggests UNSPSC categories and cleaner descriptions, applies buying policies (preferred suppliers, spend-threshold approvals), and lets employees search with contracted and preferred items ranked first.

> **Status: in development.** F1 to F7 work end to end (API, UI and the eval script). The only measured figures in this README come from the eval script on a **synthetic eval set** ([results](docs/evals.md)); there are no real usage figures yet. The metrics page runs, but on the sample catalogs and the developer's own clicks, and says so.

## The problem

Guided buying steers employees to compliant purchases, but only if the catalog behind it is clean. Procurement suites already validate catalogs well, reporting each error with its field and line. But they leave the fix to the supplier, and they check whether a value is *allowed*, not whether it is *good*: a cryptic description or a per-box price on an each-priced item can pass validation.

BuyReady goes from **"here is the error"** to **"here is a proposed fix, reviewed by a human, with measured accuracy"**, and checks quality (readability, price outliers) as well as validity. See the [problem statement](docs/problem-statement.md).

## Design principle: the model suggests, code decides

- **Deterministic rules** do all the checking: missing fields, duplicates, price outliers, unit-of-measure mismatches, and UNSPSC codes that are missing or not on the buyer's accepted list.
- **The LLM only proposes** a UNSPSC code or a cleaner description, each with a confidence and a rationale, or says **no match**. It is never forced to pick a code.
- **Code checks every proposal** (the code must be on the buyer's accepted list; a description must keep every number and part number) and **a human accepts or rejects it**. Nothing is auto-applied; a test checks that every change traces back to an accept.
- **Catalog text is untrusted.** It reaches the model only as escaped JSON inside delimited tags, and the output is validated in code whatever the model says.
- **Money and policy are code too.** Approval routing is computed on the server in decimal arithmetic and recalculated at submission; the browser never supplies a price, total or status.
- **Every decision is logged**, with the provider, the model that answered and the prompt version.

## Screenshots

All from real runs of the app on the synthetic catalogs in [`data/`](data/). All but one use the offline baseline provider; the live Haiku screenshot is labelled as such.

**Search and request.** The buyer searches all active catalogs. The contracted item ranks first, then the preferred supplier for the UNSPSC class, then the rest; each result can explain its rank. After switching to the preferred alternative, the request panel shows the server's approval decision before submission: 40 × 12.90 = 516.00 is exactly the class threshold, so it is within policy.

![Search and request](docs/screenshots/search.png)

**Metrics.** Each metric with its definition, numerator, denominator, window and source, and AI spend with the budget left. The page is labelled **Demo data, not real usage** because the catalogs are the bundled samples and the events are the developer's own clicks. The two eval-based metrics carry a **Synthetic eval set** badge: they come from the held-out eval run, not from these clicks.

![Metrics](docs/screenshots/metrics.png)

**Review queue.** Original, current and suggested values with a word diff, the confidence labelled by kind (the baseline's is a *match score*, not a probability), the rationale and the provenance. No-match answers are shown as such, without a score.

![Review queue](docs/screenshots/review-queue.png)

**Upload and issues** after accepting four suggestions, downloading the corrected CSV, fixing two more rows and re-uploading it as version 2.

![Upload and issues](docs/screenshots/upload-issues.png)

**Paid-run confirmation.** What a paid provider asks before running: the item count, the model, the estimated maximum cost and the budget left. This screenshot used the real Claude provider code with an offline stub client, so the estimate is the one the app would confirm, but no API call was made.

![Paid-run confirmation](docs/screenshots/paid-run-confirm.png)

**Live Claude Haiku 5.5 suggestions** from the one [smoke test](docs/live-smoke-test.md) on 5 named items: 4 suggestions and 1 correct no-match, all left for review. A smoke test, not an accuracy result.

![Review queue with live Haiku suggestions](docs/screenshots/review-queue-haiku-live.png)

[Policies](docs/screenshots/policies.png): preferred suppliers and thresholds, editable only as the policy owner.

Roles are **simulated**: the selector in the header sets the role sent with each request. There is no login.

## Features

| # | Feature | Status |
|---|---|---|
| F1 | Catalog CSV ingestion, schema validation, re-upload as a new version, corrected CSV download | Done |
| F2 | Quality rules with severities, and dismissal of judgment-based flags | Done |
| F3 | AI suggestions (UNSPSC and description) and a review queue | Done; baseline UNSPSC accuracy measured on the synthetic eval set; description rewrites not scored yet (planned) |
| F4 | Guided buying rules: preferred supplier per UNSPSC class, global and per-class thresholds, approval routing, preferred-alternative prompt | Done |
| F5 | Buyer search across catalogs, contracted and preferred first, with badges, explanations and a request form | Done |
| F6 | Telemetry, a metrics page and AI spend | Done |
| F7 | Labelled synthetic eval set, tuning / held-out split and eval script | Done (baseline only; an LLM eval run is planned) |

## Metrics

Full definitions are in the [PRD, section 8](docs/prd.md#8-success-metrics).

- **North Star, buy-ready item rate:** items with no open blocking issues ÷ all items
- **Inputs:** suggestion acceptance rate, issues by type, preferred or contracted selection rate (and each separately), issues resolved per re-upload, UNSPSC suggestion accuracy
- **Guardrails:** false-flag rate (offline and online), unreviewed AI changes (must be 0), zero-result search rate

*Usage results: none yet.* The metrics page computes the event-based metrics, but the only events so far are from the sample catalogs and the developer's own test clicks, so no number from them is reported here.

### Eval results (synthetic eval set)

From [`docs/evals.md`](docs/evals.md): the **held-out test set** (119 of 237 invented, hand-labelled items), run once after tuning on the other 118, with the offline keyword baseline (`keyword-baseline-v2`) at commit `ff8a487`. The data is synthetic and small, so each figure shows its count; it shows how the rules behave on planted cases, not on a real catalog.

| Measure | Result | Launch target |
|---|---|---|
| Error rules (8 rules, 35 planted errors) | 100% precision and recall for each rule (35/35 found, 0 false flags) | P ≥ 0.95, R ≥ 0.90: met |
| `duplicate_manufacturer_part` precision | 100% (2/2) | P ≥ 0.80: met |
| `uom_pack_conflict` precision / recall | 100% (3/3) / 75% (3/4) | P ≥ 0.80: met |
| `description_hard_to_read` precision / recall | 80% (4/5) / 80% (4/5) | P ≥ 0.80: met, exactly at the bar |
| `price_outlier` precision / recall | 38% (5/13) / 83% (5/6) | P ≥ 0.80: **missed** |
| False-flag rate (offline), all warning rules | 39% (9/23) | none set |
| UNSPSC right 8-digit code, baseline (items with a fitting code) | 69% (9/13); same at 6 digits | none set before this run |
| UNSPSC right "no match", baseline (items with no fitting code) | 75% (6/8); gave a code for 2 of 8 | none set before this run |

On the tuning set after tuning, the baseline got every UNSPSC item right (12/12 and 8/8). On the test set it got 9/13 and 6/8: the keywords added while tuning didn't cover new wording such as "biro" or "spanner". `price_outlier` flags correctly priced premium items (a workstation laptop, an ultrawide monitor) because it compares prices within a whole UNSPSC class. No LLM has been evaluated on this set yet.

## Architecture

```mermaid
flowchart LR
    S[Supplier catalog manager] -->|CSV| UI[React UI]
    B[Employee buyer] --> UI
    P[Policy owner] --> UI
    UI --> API[FastAPI]
    API --> ING[Ingestion and schema validation]
    ING --> RULES[Deterministic quality rules]
    RULES --> DB[(SQLite)]
    API -->|explicit action only| ENR[Suggestion service]
    ENR --> LLM{{Provider interface<br/>baseline, Claude, Gemini}}
    LLM -->|raw, untrusted output| VAL[Validation in code]
    VAL -->|pending, no match or invalid| DB
    API -->|human accept| RULES
    API --> EXP[Corrected CSV export]
    API --> POL[Guided buying rules]
    API --> SRCH[Search and ranking]
    POL --> DB
    SRCH --> DB
    API --> EV[Event log]
    EV --> DB
    LLM -.->|paid providers only| COST[Cost guard<br/>limit, confirm, budget]
    COST --> DB
    API --> MET[Metrics page]
    MET --> DB
    EVAL[Eval script<br/>synthetic labelled set] -->|temporary database| RULES
    EVAL --> ENR
```

Accepting a suggestion stores a correction next to the supplier's original value and re-runs the rules on the whole version, because a new UNSPSC code can change another item's price-outlier peer group.

## Run it locally

Requires Python 3.11 or later and Node 20 or later.

```bash
# API, on port 8000
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env   # optional; the default offline provider needs no key
uvicorn app.main:app --reload

# UI, on port 5173 (in a second terminal); it forwards /api to port 8000
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` and try the full loop:

1. As the **supplier catalog manager**, upload `data/sample_catalog.csv`, then `sample_catalog_harborline.csv` and `sample_catalog_summit.csv` as new catalogs (catalog picker → **+ New catalog**). Open the review queue and press **Generate suggestions**; accept or reject.
2. As the **procurement policy owner**, open **Policies**: set Harborline (`HOT`) as preferred for class 432117 and Summit (`SFS`) for 441217, and add a 516.00 threshold for class 432117.
3. As the **employee buyer**, open **Search & buy** and search "wireless mouse". Select the Summit mouse, switch to the preferred one, and try quantities 40 and 41.
4. Open **Metrics**.

**Suggestion providers.** `LLM_PROVIDER=baseline` (the default) is an offline keyword matcher: no key, no network, deterministic. To use an LLM, set it in `.env`:

- `LLM_PROVIDER=claude`, with `ANTHROPIC_MODEL` (default `claude-haiku-5-5`, run at low effort). Credentials: `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`. Haiku 5.5 has no server-side refusal fallback, so none is requested and a refusal is reported as an error for that item. For models that support fallbacks (Sonnet 5.6, Opus 5.6) they are on unless `ANTHROPIC_FALLBACKS=off`. The model that actually answered is stored with each suggestion.
- `LLM_PROVIDER=gemini`, with `GEMINI_API_KEY` and `GEMINI_MODEL`. **Refused until a Gemini price is added** to `backend/app/costs.py`, because the cost guard won't run an unpriced model.

**Cost guard (paid providers).** So a mistake can't run up a bill:

- No retries, 1,000 output tokens a call; hitting that limit is an error, not a retry.
- 10 items a run by default. Before running, the review queue shows the item count, the model, the **estimated maximum cost** (every call using its full output allowance) and the budget left, and waits for a yes. The server refuses if its own estimate is higher than what was confirmed.
- Every call is recorded with input and output tokens and estimated cost, including failed calls that report usage. The totals are on the metrics page.
- `LLM_BUDGET_USD` (default 0.50) is a running total stored in the database, so it survives restarts. A run stops before any call whose worst case would exceed what's left. A timeout counts at its worst case, because it may still be billed.
- An authentication failure, a rejected request, an unknown model or a rate limit stops the run after that call, since every later call would fail the same way.
- A run in another database (a smoke test, an eval) is carried into the main budget with `python -m app.spend <other.db>`; each call is counted once.
- Prices are in `backend/app/costs.py` with the date they were checked (2027-01-01, from the [Claude pricing page](https://platform.claude.com/docs/en/about-claude/pricing)). A model with no price is refused.

A missing key never breaks an upload: **Generate suggestions** returns a clear error and nothing changes.

Interactive API docs are at `http://127.0.0.1:8000/docs`.

| Endpoint | Purpose |
|---|---|
| `POST /api/catalogs` | Upload a CSV as a new catalog (form fields `file`, `name`) |
| `POST /api/catalogs/{id}/versions` | Re-upload a corrected CSV; returns issues resolved, remaining and new |
| `GET /api/catalogs/{id}/issues` | Issues for the active version; filter by `issue_type`, `severity`, `status`, `version_id` |
| `GET /api/catalogs/{id}/items` | Items with current values, the supplier's original values for corrected fields, and buy-ready status |
| `GET /api/catalogs/{id}/export.csv` | Corrected CSV for the active version (accepted fixes applied, formula cells neutralised) |
| `POST /api/catalogs/{id}/suggestions/preview` | What a run would do: item count, model, estimated maximum cost, budget left. Calls nothing. Optional `targets: [{"line_number", "kind"}]` limits a run to named lines |
| `POST /api/catalogs/{id}/suggestions/generate` | Ask the provider for suggestions for flagged items; never repeats a request for unchanged input. Paid providers need `{"confirm_max_cost_usd": "..."}` (428 otherwise) |
| `GET /api/catalogs/{id}/suggestions` | Review queue; filter by `status` and `kind`, sort by `confidence_desc` or `confidence_asc` |
| `POST /api/suggestions/{id}/accept` | Apply a suggestion and re-run the rules; 409 if superseded, changed or already decided |
| `POST /api/suggestions/{id}/reject` | Reject, with an optional `{"reason": "..."}` |
| `POST /api/suggestions/shown` | Log `suggestion_shown` the first time the queue displays a suggestion |
| `POST /api/issues/{id}/dismiss` | Dismiss a judgment-based flag, with `{"reason": "..."}` |
| `POST /api/versions/{id}/recheck` | Re-run the rules, for example after the accepted lists change |
| `GET /api/policies` | Preferred suppliers, thresholds, and the suppliers and classes to choose from |
| `PUT` / `DELETE /api/policies/preferred/{class}` | Set or remove the preferred supplier for a 6-digit UNSPSC class (policy owner only) |
| `PUT` / `DELETE /api/policies/thresholds/{global or class}` | Set a threshold, `{"amount": "1000.00"}`, or remove a class override (policy owner only) |
| `GET /api/search?q=` | Ranked buy-ready items from all active catalogs, with badges and the reasons for each rank |
| `POST /api/items/{id}/select` | Log `item_selected`; returns the item and any preferred alternatives |
| `POST /api/requests/preview` | The approval decision for `{"item_id", "quantity"}`, before submission |
| `POST /api/requests` | Submit `{"item_id", "quantity", "item_token"}`; recalculated on the server; 409 if the item is superseded, changed or not buy-ready |
| `GET /api/metrics?window=all\|30d\|7d` | Metrics with definitions, numerators, denominators and sources; AI spend; the demo-data label |
| `GET /api/template.csv` | CSV template |
| `GET /api/events` | Event log |

Run the tests:

```bash
cd backend && pytest
```

Run the evals (free with the baseline; see [data/eval/](data/eval/README.md)):

```bash
cd backend
LLM_PROVIDER=baseline python -m app.evals --split tuning   # tune against this one
LLM_PROVIDER=baseline python -m app.evals --split test     # the held-out set: refused a second time without --rerun-reason
```

Each run writes `docs/evals.json` and `docs/evals.md`. With a paid provider the script prints the estimated maximum cost and stops; `--confirm-max-cost-usd` runs it, charged to the main database's budget.

Tests use fake providers or the offline baseline, and drop any API key from the environment, so no test can reach a paid API.

## Known limitations

- **A valid but wrong UNSPSC code is not detected yet.** A code on the accepted list that describes a different product passes every rule. "Possible misclassification" warnings are planned for Next ([roadmap](docs/roadmap.md)).
- **Price-outlier peer groups are at UNSPSC class level**, so different products in one class are compared. In the sample run, fixing a scanner's UOM put it in the same group as keyboards and mice, and it was flagged. On the synthetic eval set its precision is 38% (5/13), below the 0.80 target; five variants tried while tuning did no better. Such flags are dismissible.
- **LLM confidence is self-reported and uncalibrated**; the baseline's is a keyword match score. Neither is a probability. The queue uses them for sorting only.
- **Claude Haiku 5.5 was checked live on 5 items only** ([smoke test](docs/live-smoke-test.md), $0.000977). That shows the integration works; it is **not an accuracy result**. Gemini has been tested only against a fake client, and is refused until it has a price.
- **Cost estimates are deliberately pessimistic** (about 2.5 characters per token, and the full output allowance on every call). Actual cost is recorded per call from reported usage.
- **Search is word matching**: every word must match, with plural forms, but no synonyms or typo tolerance.
- **Thresholds apply per request line**, and a request has one line. Nobody approves a `needs_approval` request; the MVP records the status.
- Roles are simulated, and the accepted lists are config files.

## Data

All catalog data in this repository is **synthetic**: generated for demonstration and evaluation, not taken from any real supplier or buyer. [`data/sample_catalog.csv`](data/sample_catalog.csv) is a 55-row demo catalog (office supplies, IT and MRO) from a fictional distributor, with clean and messy rows. Two more fictional suppliers, [`sample_catalog_harborline.csv`](data/sample_catalog_harborline.csv) and [`sample_catalog_summit.csv`](data/sample_catalog_summit.csv), overlap with it so search shows contracted, preferred and other results together. None of them is the eval set, which is a separate set of 237 invented items in [`data/eval/`](data/eval/README.md). UNSPSC codes come from a small curated subset of the public UNSPSC code set; see [unspsc.org](https://www.unspsc.org) for the full set and its terms of use.

## Product documentation

| Document | Purpose |
|---|---|
| [Problem statement](docs/problem-statement.md) | The problem, public evidence and hypotheses |
| [Personas](docs/personas.md) | Supplier catalog manager, employee buyer, policy owner |
| [PRD](docs/prd.md) | User stories, acceptance criteria, metrics, scope |
| [Roadmap](docs/roadmap.md) | RICE scoring and Now / Next / Later |
| [Competitive review](docs/competitive-review.md) | SAP Ariba, Coupa and Zycus, from public docs |
| [Release notes](docs/release-notes.md) | What has shipped |
| [Evals](docs/evals.md) | Rules and baseline measured on the synthetic eval set, with every failure |
| [Usability tests](docs/usability-tests.md) | Template for real sessions (none run yet) |
