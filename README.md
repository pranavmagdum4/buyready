# BuyReady

**An AI catalog quality and guided buying assistant for procurement catalogs.**

A supplier uploads a catalog. BuyReady checks its data quality with deterministic rules, suggests UNSPSC categories and cleaner descriptions, applies buying policies (preferred suppliers, spend-threshold approvals), and lets employees search with contracted and preferred items ranked first.

> **Status: in development.** The product documentation is written; the MVP is being built feature by feature. Anything not yet built is marked **Planned**. This README reports no metrics until they come from the eval script or from real usability sessions.

## The problem

Guided buying steers employees to compliant purchases, but only if the catalog behind it is clean. Procurement suites already validate catalogs well, reporting each error with its field and line. But they leave the fix to the supplier, and they check whether a value is *allowed*, not whether it is *good*: a cryptic description or a per-box price on an each-priced item can pass validation.

BuyReady goes from **"here is the error"** to **"here is a proposed fix, reviewed by a human, with measured accuracy"**, and checks quality (readability, price outliers) as well as validity. See the [problem statement](docs/problem-statement.md).

## Design principle: the model suggests, code decides

- **Deterministic rules** do all the checking: missing fields, duplicates, price outliers, unit-of-measure mismatches, and UNSPSC codes that are missing or not on the buyer's accepted list.
- **The LLM only proposes** a UNSPSC code or a cleaner description, each with a confidence score and a rationale.
- **Code checks every proposal** (the code must exist; a description must keep every number and part number) and **a human accepts or rejects it**. Nothing is auto-applied.
- **Every decision is logged.**

## Features

| # | Feature | Status |
|---|---|---|
| F1 | Catalog CSV ingestion, schema validation, and re-upload as a new version | API done; UI planned |
| F2 | Quality rules with severities, and dismissal of judgment-based flags | API done; UI planned |
| F3 | AI enrichment (UNSPSC and description) and a review queue | Planned |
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

## Architecture (planned)

```mermaid
flowchart LR
    S[Supplier catalog manager] -->|CSV| UI[React UI]
    B[Employee buyer] --> UI
    P[Policy owner] --> UI
    UI --> API[FastAPI]
    API --> ING[Ingestion and schema validation]
    ING --> RULES[Deterministic quality rules]
    RULES --> DB[(SQLite)]
    API --> ENR[Enrichment service]
    ENR --> LLM{{LLM provider interface<br/>baseline, Claude, Gemini}}
    ENR -->|validated suggestions| DB
    API --> POL[Guided buying rules]
    API --> SRCH[Search and ranking]
    POL --> DB
    SRCH --> DB
    API --> EV[Event log]
    EV --> DB
```

## Run it locally

Requires Python 3.11 or later.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env   # optional; the default offline provider needs no key
uvicorn app.main:app --reload
# http://127.0.0.1:8000/api/health
```

Try it with the template (from `backend/`, with the server running):

```bash
curl -s http://127.0.0.1:8000/api/template.csv -o template.csv
curl -s -F "name=My catalog" -F "file=@template.csv" http://127.0.0.1:8000/api/catalogs
curl -s http://127.0.0.1:8000/api/catalogs/1/issues
```

Interactive API docs are at `http://127.0.0.1:8000/docs`.

| Endpoint | Purpose |
|---|---|
| `POST /api/catalogs` | Upload a CSV as a new catalog (form fields `file`, `name`) |
| `POST /api/catalogs/{id}/versions` | Re-upload a corrected CSV; returns issues resolved, remaining and new |
| `GET /api/catalogs/{id}/issues` | Issues for the active version; filter by `issue_type`, `severity`, `status`, `version_id` |
| `GET /api/catalogs/{id}/items` | Items with their buy-ready status |
| `POST /api/issues/{id}/dismiss` | Dismiss a judgment-based flag, with `{"reason": "..."}` |
| `POST /api/versions/{id}/recheck` | Re-run the rules, for example after the accepted lists change |
| `GET /api/template.csv` | CSV template |
| `GET /api/events` | Event log |

Run the tests:

```bash
cd backend && pytest
```

The frontend (React and Vite) is planned.

## Data

All catalog data in this repository is **synthetic**: generated for demonstration and evaluation, not taken from any real supplier or buyer. UNSPSC codes come from a small curated subset of the public UNSPSC code set; see [unspsc.org](https://www.unspsc.org) for the full set and its terms of use.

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
