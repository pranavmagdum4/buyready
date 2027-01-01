# BuyReady

**Catalog quality and guided buying for procurement: BuyReady finds what's wrong in a supplier catalog, proposes a reviewed fix, and steers buyers to compliant items.**

> **Status: in development.** F1 to F7 work end to end (API, UI and the eval script). The only measured figures here come from the eval script on a **synthetic eval set** ([results](docs/evals.md)); there are no real usage figures yet.

**Search and request.** The buyer searches all active catalogs. The contracted item ranks first, then the preferred supplier for the UNSPSC class, then the rest; each result can explain its rank. After switching to the preferred alternative, the request panel shows the server's approval decision before submission: 40 × 12.90 = 516.00 is exactly the class threshold, so it is within policy.

![Search and request](docs/screenshots/search.png)

More screenshots (review queue, upload and issues, metrics, the paid-run confirmation, live Haiku suggestions and policies): [docs/screenshots.md](docs/screenshots.md).

## Key results (synthetic eval set)

From the **held-out test set** in [`docs/evals.md`](docs/evals.md): 119 of 237 invented, hand-labelled items, run once after the rules and the keyword baseline were tuned on the other 118. **The data is synthetic, so these show how the product behaves on planted cases, not on a real catalog.** Every figure has its count.

**UNSPSC suggestions: baseline against Claude Haiku 5.5** (21 items whose code needs fixing)

| Measure | Keyword baseline | Claude Haiku 5.5 |
|---|---|---|
| Right 8-digit code, when a code on the accepted list fits | 69% (9/13) | 100% (13/13) |
| Right "no match", when no code fits | 75% (6/8) | 75% (6/8) |
| Overall correct | 71% (15/21) | 90% (19/21) |
| Wrong code when one fits | 0/13 | 0/13 |
| A code although none fits | 2/8 | 2/8 |
| Cost | $0 (offline) | $0.005124 for 21 calls, $0.000270 per correct answer |

**PRD target not met:** Haiku had to beat the baseline on *both* right codes and right "no match" answers. It beat it on codes (13/13 against 9/13) and tied on "no match" (6/8 against 6/8). 21 synthetic items is a small sample, and the test set is held out but not blind: the person who tuned the baseline wrote it. This was the first and only Haiku run on the set.

**Quality rules**

| Rules | Result | Launch target |
|---|---|---|
| 8 error rules (blank fields, bad prices and currencies, duplicates, units, UNSPSC codes) | 100% precision and recall, 35/35 planted errors, 0 false flags | P ≥ 0.95, R ≥ 0.90: met |
| `duplicate_manufacturer_part`, `uom_pack_conflict` (warnings) | precision 100% (2/2) and 100% (3/3); pack-conflict recall 75% (3/4) | P ≥ 0.80: met |
| `description_hard_to_read` (warning) | precision 80% (4/5), recall 80% (4/5) | P ≥ 0.80: met, exactly at the bar |
| `price_outlier` (warning) | precision 38% (5/13), recall 83% (5/6) | P ≥ 0.80: **missed** |

The error rules score 100% because the planted errors are clear-cut and few (2 to 14 per rule). That shows they do what they say, not that they would find every real problem. The metrics page shows the same results with a **Synthetic eval set** badge.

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

Interactive API docs are at `http://127.0.0.1:8000/docs`; every endpoint is listed in [docs/api.md](docs/api.md).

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

## Design principle: the model suggests, code decides

- **Deterministic rules** do all the checking: missing fields, duplicates, price outliers, unit-of-measure mismatches, and UNSPSC codes that are missing or not on the buyer's accepted list.
- **The LLM only proposes** a UNSPSC code or a cleaner description, each with a confidence and a rationale, or says **no match**. It is never forced to pick a code.
- **Code checks every proposal** (the code must be on the buyer's accepted list; a description must keep every number and part number) and **a human accepts or rejects it**. Nothing is auto-applied; a test checks that every change traces back to an accept.
- **Catalog text is untrusted.** It reaches the model only as escaped JSON inside delimited tags, and the output is validated in code whatever the model says.
- **Money and policy are code too.** Approval routing is computed on the server in decimal arithmetic and recalculated at submission; the browser never supplies a price, total or status.
- **Every decision is logged**, with the provider, the model that answered and the prompt version.

## Product decisions and what I learned

**`price_outlier` stays a dismissible warning, although it missed its target.** On the held-out set it found 5 of 6 planted price errors (typos, decimal slips, pack and case prices on single-unit lines; the miss was in a peer group too small to compare) but only 5 of its 13 flags were right. The other 8 were items priced right for what they are, mostly premium models such as a workstation laptop or an ultrawide monitor, judged against a whole UNSPSC class. None of five variants tried on the tuning set (log-scale prices, other thresholds, commodity-level peers) reached the target, so the rule was left unchanged rather than fitted to seven examples. As a warning it never blocks an item from being buy-ready, and a policy owner can dismiss it with a reason. That trade is acceptable for a check meant to catch the occasional costly typo, and the online false-flag rate measures what reviewers actually dismiss. It would not be acceptable as an error.

**Baseline against Haiku: better at recognising products, no better at saying "nothing fits".** Haiku fixed all four baseline misses caused by unfamiliar wording ("biro", "wireless AP", "spanner", "washroom bowl cleaner"), for about half a cent over 21 items. But it gave a code when none fits exactly as often as the keyword matcher: 2 of 8, both times at a confidence of 0.80. It coded a keyboard tray as a keyboard and a USB flash drive as a portable hard drive. For the product this means three things:
- Human review stays mandatory. The model's mistakes are confident ones: 0.80, the same confidence as one of its right answers. Two errors are far too few to set a safe confidence threshold, so the planned bulk accept stays human-triggered.
- By the PRD's own rule, Haiku has not earned a place as the default yet. The free baseline stays the default, and Haiku is an opt-in provider behind the cost guard.
- The next prompt or model has to win on "no match", not on codes.

**What we'd test next with real users** (the [usability test plan](docs/usability-tests.md); no sessions have been run yet):
- Whether policy owners catch a confident wrong code, such as the keyboard tray, in the review queue, or accept it because the confidence is high (H2).
- Whether proposed fixes shorten the time to buy-ready compared with an error list alone (H1).
- How often reviewers dismiss `price_outlier` flags on a real catalog. This is the online false-flag rate that the synthetic set can only estimate.

## The problem

Guided buying steers employees to compliant purchases, but only if the catalog behind it is clean. Procurement suites already validate catalogs well, reporting each error with its field and line. But they leave the fix to the supplier, and they check whether a value is *allowed*, not whether it is *good*: a cryptic description or a per-box price on an each-priced item can pass validation.

BuyReady goes from **"here is the error"** to **"here is a proposed fix, reviewed by a human, with measured accuracy"**, and checks quality (readability, price outliers) as well as validity. See the [problem statement](docs/problem-statement.md).

## Features

| # | Feature | Status |
|---|---|---|
| F1 | Catalog CSV ingestion, schema validation, re-upload as a new version, corrected CSV download | Done |
| F2 | Quality rules with severities, and dismissal of judgment-based flags | Done |
| F3 | AI suggestions (UNSPSC and description) and a review queue | Done; UNSPSC accuracy measured for the baseline and Claude Haiku 5.5 on the synthetic eval set; description rewrites not scored yet (planned) |
| F4 | Guided buying rules: preferred supplier per UNSPSC class, global and per-class thresholds, approval routing, preferred-alternative prompt | Done |
| F5 | Buyer search across catalogs, contracted and preferred first, with badges, explanations and a request form | Done |
| F6 | Telemetry, a metrics page and AI spend | Done |
| F7 | Labelled synthetic eval set, tuning / held-out split and eval script | Done: baseline, and one Claude Haiku 5.5 run on the held-out set |

Roles are **simulated**: the selector in the header sets the role sent with each request. There is no login.

## Metrics

Full definitions are in the [PRD, section 8](docs/prd.md#8-success-metrics).

- **North Star, buy-ready item rate:** items with no open blocking issues ÷ all items
- **Inputs:** suggestion acceptance rate, issues by type, preferred or contracted selection rate (and each separately), issues resolved per re-upload, UNSPSC suggestion accuracy
- **Guardrails:** false-flag rate (offline and online), unreviewed AI changes (must be 0), zero-result search rate

*Usage results: none yet.* The metrics page computes the event-based metrics, but the only events so far are from the sample catalogs and the developer's own test clicks, so no number from them is reported here.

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

## Suggestion providers and the cost guard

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

## Known limitations

- **A valid but wrong UNSPSC code is not detected yet.** A code on the accepted list that describes a different product passes every rule. "Possible misclassification" warnings are planned for Next ([roadmap](docs/roadmap.md)).
- **Price-outlier peer groups are at UNSPSC class level**, so different products in one class are compared. In the sample run, fixing a scanner's UOM put it in the same group as keyboards and mice, and it was flagged. On the synthetic eval set its precision is 38% (5/13), below the 0.80 target; five variants tried while tuning did no better. Such flags are dismissible.
- **LLM confidence is self-reported and uncalibrated**; the baseline's is a keyword match score. Neither is a probability. The queue uses them for sorting only.
- **Claude Haiku 5.5 has been measured on 21 synthetic items only**: one held-out eval run ($0.005124), plus a 5-item [smoke test](docs/live-smoke-test.md) ($0.000977) that is not an accuracy result. Gemini has been tested only against a fake client, and is refused until it has a price.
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
| [Evals](docs/evals.md) | Rules, the baseline and Claude Haiku 5.5 measured on the synthetic eval set, with every failure |
| [API](docs/api.md) | Every endpoint |
| [Screenshots](docs/screenshots.md) | The other screens |
| [Usability tests](docs/usability-tests.md) | Template for real sessions (none run yet) |
