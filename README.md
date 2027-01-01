# BuyReady

**An AI catalog quality and guided buying assistant for procurement catalogs.**

A supplier uploads a catalog. BuyReady checks its data quality with deterministic rules, suggests UNSPSC categories and cleaner descriptions, applies buying policies (preferred suppliers, spend-threshold approvals), and lets employees search with contracted and preferred items ranked first.

> **Status: in development.** F1 to F3 work end to end (API and UI); F4 to F7 are **Planned**. This README reports no metrics and no accuracy figures until they come from the eval script or from real usability sessions.

## The problem

Guided buying steers employees to compliant purchases, but only if the catalog behind it is clean. Procurement suites already validate catalogs well, reporting each error with its field and line. But they leave the fix to the supplier, and they check whether a value is *allowed*, not whether it is *good*: a cryptic description or a per-box price on an each-priced item can pass validation.

BuyReady goes from **"here is the error"** to **"here is a proposed fix, reviewed by a human, with measured accuracy"**, and checks quality (readability, price outliers) as well as validity. See the [problem statement](docs/problem-statement.md).

## Design principle: the model suggests, code decides

- **Deterministic rules** do all the checking: missing fields, duplicates, price outliers, unit-of-measure mismatches, and UNSPSC codes that are missing or not on the buyer's accepted list.
- **The LLM only proposes** a UNSPSC code or a cleaner description, each with a confidence and a rationale, or says **no match**. It is never forced to pick a code.
- **Code checks every proposal** (the code must be on the buyer's accepted list; a description must keep every number and part number) and **a human accepts or rejects it**. Nothing is auto-applied; a test checks that every change traces back to an accept.
- **Catalog text is untrusted.** It reaches the model only as escaped JSON inside delimited tags, and the output is validated in code whatever the model says.
- **Every decision is logged**, with the provider, the model that answered and the prompt version.

## Screenshots

Both from a real run of the app on [`data/sample_catalog.csv`](data/sample_catalog.csv) (synthetic) with the offline baseline provider.

**Review queue.** Original, current and suggested values with a word diff, the confidence labelled by kind (the baseline's is a *match score*, not a probability), the rationale and the provenance. No-match answers are shown as such.

![Review queue](docs/screenshots/review-queue.png)

**Upload and issues** after accepting four suggestions, downloading the corrected CSV, fixing two more rows and re-uploading it as version 2.

![Upload and issues](docs/screenshots/upload-issues.png)

Roles are **simulated**: the selector in the header sets the role sent with each request. There is no login.

## Features

| # | Feature | Status |
|---|---|---|
| F1 | Catalog CSV ingestion, schema validation, re-upload as a new version, corrected CSV download | Done |
| F2 | Quality rules with severities, and dismissal of judgment-based flags | Done |
| F3 | AI suggestions (UNSPSC and description) and a review queue | Done; accuracy not yet measured (F7) |
| F4 | Guided buying rules: preferred suppliers, spend-threshold approval routing | Planned |
| F5 | Buyer search with contracted and preferred items first | Planned |
| F6 | Telemetry and a metrics page | Planned |
| F7 | Labelled eval set and eval script | Planned |

## Metrics

Full definitions are in the [PRD, section 8](docs/prd.md#8-success-metrics).

- **North Star, buy-ready item rate:** items with no open blocking issues ÷ all items
- **Inputs:** suggestion acceptance rate, issues by type, preferred or contracted selection rate (and each separately), issues resolved per re-upload, UNSPSC suggestion accuracy
- **Guardrails:** false-flag rate (offline and online), unreviewed AI changes (must be 0), zero-result search rate

*Results: none yet. Eval results will be published in `docs/evals.md` (planned).*

## Architecture

Dashed boxes are planned.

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
    classDef planned stroke-dasharray: 5 5,fill:#f6f7f9
    class B,POL,SRCH planned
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

Open `http://localhost:5173`, upload `data/sample_catalog.csv`, then open the review queue and press **Generate suggestions**.

**Suggestion providers.** `LLM_PROVIDER=baseline` (the default) is an offline keyword matcher: no key, no network, deterministic. To use an LLM, set it in `.env`:

- `LLM_PROVIDER=claude`, with `ANTHROPIC_MODEL` (default `claude-opus-5-6`). Credentials: `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`. Claude Opus 5.6 needs an organization with 30-day data retention. Server-side refusal fallbacks are on by default (`ANTHROPIC_FALLBACKS=off` turns them off); the model that actually answered is stored with each suggestion.
- `LLM_PROVIDER=gemini`, with `GEMINI_API_KEY` and `GEMINI_MODEL`.

A missing key never breaks an upload: **Generate suggestions** returns a clear error and nothing changes.

Interactive API docs are at `http://127.0.0.1:8000/docs`.

| Endpoint | Purpose |
|---|---|
| `POST /api/catalogs` | Upload a CSV as a new catalog (form fields `file`, `name`) |
| `POST /api/catalogs/{id}/versions` | Re-upload a corrected CSV; returns issues resolved, remaining and new |
| `GET /api/catalogs/{id}/issues` | Issues for the active version; filter by `issue_type`, `severity`, `status`, `version_id` |
| `GET /api/catalogs/{id}/items` | Items with current values, the supplier's original values for corrected fields, and buy-ready status |
| `GET /api/catalogs/{id}/export.csv` | Corrected CSV for the active version (accepted fixes applied, formula cells neutralised) |
| `POST /api/catalogs/{id}/suggestions/generate` | Ask the provider for suggestions for flagged items; never repeats a request for unchanged input |
| `GET /api/catalogs/{id}/suggestions` | Review queue; filter by `status` and `kind`, sort by `confidence_desc` or `confidence_asc` |
| `POST /api/suggestions/{id}/accept` | Apply a suggestion and re-run the rules; 409 if superseded, changed or already decided |
| `POST /api/suggestions/{id}/reject` | Reject, with an optional `{"reason": "..."}` |
| `POST /api/suggestions/shown` | Log `suggestion_shown` the first time the queue displays a suggestion |
| `POST /api/issues/{id}/dismiss` | Dismiss a judgment-based flag, with `{"reason": "..."}` |
| `POST /api/versions/{id}/recheck` | Re-run the rules, for example after the accepted lists change |
| `GET /api/template.csv` | CSV template |
| `GET /api/events` | Event log |

Run the tests:

```bash
cd backend && pytest
```

Tests use fake providers, so no API key or network is needed.

## Known limitations

- **A valid but wrong UNSPSC code is not detected yet.** A code on the accepted list that describes a different product passes every rule. "Possible misclassification" warnings are planned for Next ([roadmap](docs/roadmap.md)).
- **Price-outlier peer groups are at UNSPSC class level**, so different products in one class are compared. In the sample run, fixing a scanner's UOM put it in the same group as keyboards and mice, and it was flagged. Such flags are dismissible; the false-flag rate will be measured by the evals.
- **LLM confidence is self-reported and uncalibrated**; the baseline's is a keyword match score. Neither is a probability. The queue uses them for sorting only.
- **The Gemini provider is tested only against a fake client**; it has not been run against the live API.
- Roles are simulated, and the accepted lists are config files.

## Data

All catalog data in this repository is **synthetic**: generated for demonstration and evaluation, not taken from any real supplier or buyer. [`data/sample_catalog.csv`](data/sample_catalog.csv) is a 55-row demo catalog (office supplies, IT and MRO) from a fictional distributor, with clean and messy rows; it is separate from the eval set (planned). UNSPSC codes come from a small curated subset of the public UNSPSC code set; see [unspsc.org](https://www.unspsc.org) for the full set and its terms of use.

## Product documentation

| Document | Purpose |
|---|---|
| [Problem statement](docs/problem-statement.md) | The problem, public evidence and hypotheses |
| [Personas](docs/personas.md) | Supplier catalog manager, employee buyer, policy owner |
| [PRD](docs/prd.md) | User stories, acceptance criteria, metrics, scope |
| [Roadmap](docs/roadmap.md) | RICE scoring and Now / Next / Later |
| [Competitive review](docs/competitive-review.md) | SAP Ariba, Coupa and Zycus, from public docs |
| [Release notes](docs/release-notes.md) | What has shipped |
| [Usability tests](docs/usability-tests.md) | Template for real sessions (none run yet) |
