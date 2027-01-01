# BuyReady: Product Requirements Document

| | |
|---|---|
| **Status** | Draft v0.1, in review |
| **Owner** | Pranav Magdum (PM) |
| **Last updated** | 2027-01-01 |
| **Related** | [Problem statement](problem-statement.md) · [Personas](personas.md) · [Roadmap](roadmap.md) · [Competitive review](competitive-review.md) |

## 1. Summary

BuyReady is a catalog quality and guided buying assistant for procurement catalogs. A supplier uploads a catalog as CSV. BuyReady runs deterministic quality checks, proposes UNSPSC categories and cleaner descriptions with an LLM, applies the buying organization's policies (preferred suppliers, spend-threshold approvals), and gives employee buyers a search in which contracted and preferred items rank first.

The product has one outcome: **more catalog items that an employee can find, trust and buy within policy.** We call such an item *buy-ready*.

## 2. Problem

Guided buying only works if the catalog behind it is clean. When a catalog item has a missing or outdated UNSPSC code, a wrong unit of measure or a cryptic description, one of three things happens: the upload fails late, the item is misrouted by category-based policy, or buyers can't find it and buy off-catalog. See [problem-statement.md](problem-statement.md) for the full problem and evidence.

## 3. Goals and non-goals

**Goals (MVP)**
1. A supplier catalog manager sees every quality issue in one pass, with a severity and a reason, rather than one failure at a time.
2. A reviewer can fix classification and description problems by accepting or rejecting AI suggestions, without trusting the AI blindly.
3. A buyer searching the catalog sees contracted and preferred items first and knows before submitting whether a request needs approval.
4. A policy owner can see how buy-ready the catalog is and whether the AI and the rules can be trusted, using numbers from real events and a labelled eval set.

**Non-goals (MVP)**
- Replacing a procurement suite. BuyReady is a quality and guidance layer, not a system of record for POs, invoices or contracts.
- Autonomous AI changes. No AI output changes catalog data without a human decision.

## 4. Personas

Three proto-personas; details and assumptions to validate are in [personas.md](personas.md).

| Persona | Primary job | Main screen |
|---|---|---|
| **Sam**, supplier catalog manager | Get the catalog accepted and kept accurate with the least rework | Upload and issues |
| **Riya**, employee buyer | Find the right item fast and not get in trouble for buying it | Search |
| **Dana**, procurement policy owner | Steer spend to contracted and preferred suppliers, with controls | Policies, review queue and metrics |

In the MVP, review of AI suggestions is done by the policy owner or a catalog admin on the buying side. Supplier-side review is planned (see [roadmap](roadmap.md)).

## 5. Design principle: the model suggests, code decides

| Concern | Who decides | How |
|---|---|---|
| Is a field missing, a price an outlier, a UOM valid, a UNSPSC code real? | **Code** | Deterministic rules with fixed thresholds, unit-tested |
| What UNSPSC code fits this item? What is a clearer description? | **Model proposes** | LLM returns a suggestion, a confidence score (0 to 1) and a short rationale |
| Is the suggestion well-formed and safe to show? | **Code** | Suggested code must exist in the supported UNSPSC list; a cleaned description must keep every number, unit and part number in the original and add none |
| Is the suggestion applied? | **Human** | Accept or reject in the review queue. No auto-apply at any confidence in the MVP |
| Is the item buy-ready after a change? | **Code** | Rules re-run on the updated item |
| Does a request need approval? Which items rank first? | **Code** | Policy table and ranking function, no model involvement |

Every decision (rule flag, suggestion shown, accepted, rejected, dismissed) is written to the event log with the actor, the item and the inputs.

The LLM sits behind one interface with three implementations: Claude, Gemini, and an offline keyword baseline. The baseline lets the app and tests run without an API key and gives the evals a non-LLM comparison.

## 6. Definitions

- **Catalog item**: one row of an uploaded catalog, identified by `supplier_id` + `supplier_part_id`.
- **Issue**: a rule finding on an item, with a type, a severity and a message. An issue is *open* until the item changes so the rule no longer fires, or until a reviewer dismisses it as a false flag.
- **Severity**: `error` (blocks buy-ready) or `warning` (shown, does not block).
- **Buy-ready item**: an item with zero open `error` issues. Only buy-ready items appear in buyer search.
- **Preferred item**: an item whose supplier is the preferred supplier for the item's UNSPSC class (first 6 digits of the code).
- **Contracted item**: an item with a non-empty `contract_id`.

## 7. Features, user stories and acceptance criteria

Priorities: **P0** must ship in the MVP, **P1** should ship, **P2** only if time allows.

### F1. Catalog ingestion

**Catalog CSV schema**

| Column | Required | Notes |
|---|---|---|
| `supplier_id` | yes | |
| `supplier_name` | yes | |
| `supplier_part_id` | yes | Unique per supplier |
| `description` | yes | |
| `unit_price` | yes | Positive number |
| `currency` | yes | ISO 4217, for example `USD` |
| `uom` | yes | Unit of measure code, for example `EA`, `BX`, `PK` |
| `unspsc_code` | column required, value may be blank | Blank values are flagged, not rejected |
| `manufacturer`, `manufacturer_part_id`, `short_name`, `lead_time_days`, `contract_id` | no | |

**US-1.1 (P0)** As a supplier catalog manager, I want to upload my catalog as a CSV so that I don't have to enter items one by one.
- Given a UTF-8 CSV with all required columns, when I upload it, then every row is stored as a catalog item and I see a summary: rows read, items stored, issues found by severity.
- Given a file missing a required column, when I upload it, then the upload is rejected before any row is stored, and the message names each missing column.
- Given a file that is not valid CSV, not UTF-8, larger than 5 MB or longer than 10,000 rows, when I upload it, then it is rejected with a message saying which limit was hit.
- Row-level problems (a blank description, a bad price) never reject the file. They become issues on the item (F2), so I see all problems in one pass.
- An `upload` event is logged with the row count and the outcome.

**US-1.2 (P1)** As a supplier catalog manager, I want to download a CSV template so that my file has the right columns the first time.
- The template contains the header row and one example row, and it passes schema validation unchanged.

### F2. Quality checks (deterministic rules)

| Issue type | Fires when | Severity |
|---|---|---|
| `missing_required_field` | A required value is blank, or `unit_price` is not a positive number | error |
| `duplicate_item` | Two rows share `supplier_id` + `supplier_part_id` | error (on the later row) |
| `duplicate_item` | Different part IDs, but the same `manufacturer` + `manufacturer_part_id` | warning |
| `price_outlier` | `unit_price` is outside median ± 3.5 × MAD of items in the same UNSPSC class, with at least 5 peers in the class | warning |
| `uom_mismatch` | `uom` is not in the supported UOM list | error |
| `uom_mismatch` | The description states a pack (for example "box of 100") but `uom` is `EA`, or the reverse | warning |
| `invalid_unspsc` | `unspsc_code` is blank, not 8 digits, or not in the supported UNSPSC list | error |

Thresholds live in one config module so they can be tuned against the eval set.

**US-2.1 (P0)** As a supplier catalog manager, I want every item checked against the rules on upload so that I can fix problems before buyers see them.
- Given an uploaded catalog, when ingestion finishes, then every rule in the table above has run on every item, and each finding is stored as an issue with type, severity, field and a plain-language message.
- The same input always produces the same issues (no randomness, no model calls in rules).
- An `issue_flagged` event is logged per issue.

**US-2.2 (P0)** As a supplier catalog manager, I want to filter issues by type and severity so that I can fix the blockers first.
- The issues view lists items with open issues, sortable by severity, filterable by issue type, and shows the catalog's buy-ready rate at the top.

**US-2.3 (P1)** As a policy owner, I want to dismiss an issue as a false flag, with a reason, so that a rule mistake doesn't block a good item.
- Dismissing requires a reason. The issue is closed, the item is re-evaluated for buy-ready, and an `issue_dismissed` event is logged with the reason.
- Dismissals feed the online false-flag rate (section 8).

### F3. AI enrichment and review queue

**US-3.1 (P0)** As a policy owner, I want a suggested UNSPSC code for items with an `invalid_unspsc` issue so that I don't have to look codes up by hand.
- For each such item, the system requests a suggestion from the configured provider, passing the item fields and the supported code list.
- A suggestion is stored only if the code is in the supported list and the confidence is between 0 and 1. Anything else is discarded and logged as `suggestion_invalid`.
- Each stored suggestion shows the current value, the suggested value with its title, the confidence and the model's rationale.

**US-3.2 (P0)** As a policy owner, I want suggested cleaner descriptions for hard-to-read items so that buyers can find and recognise them.
- Description suggestions are requested for items whose description fails a deterministic readability check: fewer than 4 words, all capitals, or containing abbreviations from a known list (for example `BLK`, `PK`, `W/`).
- A cleaned description is stored only if it keeps every number, unit and part number that appears in the original and adds none. Otherwise it is discarded and logged as `suggestion_invalid`.

**US-3.3 (P0)** As a policy owner, I want to accept or reject each suggestion so that nothing changes without a human decision.
- Accepting applies the value to the item, re-runs the rules on that item and updates its buy-ready status. A `suggestion_accepted` event is logged.
- Rejecting leaves the item unchanged. A `suggestion_rejected` event is logged, with an optional reason.
- No code path applies a suggestion without an accept action. A test enforces this.

**US-3.4 (P1)** As a policy owner, I want to sort the review queue by confidence so that I can clear easy cases quickly.
- The queue sorts by confidence and filters by suggestion type. Suggestions below 0.5 confidence are labelled "low confidence".

**US-3.5 (P0)** As a developer or evaluator, I want the app to run with no API key so that anyone can try it and the evals are reproducible.
- With `LLM_PROVIDER=baseline` (the default), suggestions come from the offline keyword baseline. Switching to `claude` or `gemini` needs only `.env` changes.

### F4. Guided buying rules

**US-4.1 (P0)** As a policy owner, I want to set a preferred supplier per UNSPSC class so that buyers are steered to it.
- A policy maps a UNSPSC class (6 digits) to one preferred `supplier_id`. Creating, changing or removing a policy is logged.

**US-4.2 (P0)** As a policy owner, I want requests above a spend threshold to route to approval so that large purchases get a second look.
- There is one global threshold (default 1,000 in the catalog currency) with an optional override per UNSPSC class.
- When a buyer submits a request, the total is `unit_price × quantity`. If the total is above the applicable threshold, the request status is `needs_approval` and the buyer sees the reason and the threshold. Otherwise it is `within_policy`.
- The routing decision is shown before submission, not only after.
- A `request_submitted` event is logged with the total, the threshold and the status.

**US-4.3 (P1)** As a buyer, I want to be told when a preferred alternative exists so that I can switch before submitting.
- When I select a non-preferred item and a buy-ready preferred item exists in the same UNSPSC class, I see a prompt linking to it.

### F5. Buyer search

**US-5.1 (P0)** As a buyer, I want to search the catalog by keyword so that I can find what I need.
- Search matches the query against description, short name, manufacturer and part IDs, case-insensitively.
- Only buy-ready items are returned.
- A `search` event is logged with the query and the result count, including zero-result searches.

**US-5.2 (P0)** As a buyer, I want contracted and preferred items ranked first so that the compliant choice is the easy one.
- Results are ordered by tier, then by text relevance within a tier: tier 1 contracted, tier 2 preferred supplier, tier 3 other.
- Each result shows a "Contracted" or "Preferred" badge where it applies, plus price, UOM and supplier.

**US-5.3 (P0)** As a buyer, I want to select an item and enter a quantity so that I can raise a request.
- Selecting an item logs `item_selected`. If the item is preferred or contracted, `preferred_item_selected` is logged as well.

### F6. Telemetry and metrics page

**US-6.1 (P0)** As a policy owner, I want every key action logged so that the metrics come from real behaviour.
- Events are stored in an `events` table with timestamp, event type, actor role, item and catalog references, and a JSON payload.
- Event types: `upload`, `issue_flagged`, `issue_dismissed`, `suggestion_shown`, `suggestion_accepted`, `suggestion_rejected`, `suggestion_invalid`, `search`, `item_selected`, `preferred_item_selected`, `request_submitted`, `policy_changed`.

**US-6.2 (P0)** As a policy owner, I want a metrics page so that I can see whether the catalog and the AI are getting better.
- The page shows the metrics in section 8, each with its definition, numerator and denominator, and the time window.
- When a denominator is zero, the page shows "no data yet", not 0%.

### F7. Evals

**US-7.1 (P0)** As the PM, I want a labelled test catalog with planted errors so that I can measure rules and AI before claiming anything.
- A synthetic catalog of about 200 items across office supplies, IT hardware and MRO, with a label file giving each item's true UNSPSC code and the issue types planted in it.
- Planted errors cover every issue type in F2, including near-misses that should *not* fire (for example a high but legitimate price).

**US-7.2 (P0)** As the PM, I want an eval script that reports precision and recall per issue type and UNSPSC suggestion accuracy.
- One command runs the rules and the configured suggestion provider on the eval catalog and writes `docs/evals.md` with: precision, recall and counts per issue type; UNSPSC top-1 accuracy at commodity (8-digit) and class (6-digit) level; accuracy by confidence bucket; provider and model name, date and commit hash.
- The script is deterministic with the baseline provider.

## 8. Success metrics

No metric in this project is reported from invented data. Metrics come from the event log (real sessions) or from the eval script (labelled synthetic data), and each reported number says which.

### North Star: buy-ready item rate

> **Buy-ready item rate** = items with zero open `error` issues ÷ all items in the catalog

Why this metric: an item that isn't buy-ready is invisible to buyers in BuyReady and, in a real suite, is the item that fails to load, gets misclassified by policy or is never found. Raising the rate is the supplier's goal, the policy owner's goal and the precondition for the buyer's goal. It moves when rules find real issues and when suggestions fix them, so it reflects the whole loop.

It is computed from current item and issue state, per catalog and overall. It is shown alongside the count of items, so a small catalog at 100% isn't mistaken for a large one.

### Input metrics

| Metric | Definition | Source |
|---|---|---|
| Suggestion acceptance rate | accepted ÷ (accepted + rejected), split by suggestion type | events |
| Issues by type | open and resolved counts per issue type and severity | issues table |
| Preferred-item selection rate | `preferred_item_selected` ÷ `item_selected` | events |
| UNSPSC suggestion accuracy | correct top-1 suggestions ÷ labelled items, at 8-digit and 6-digit level | eval script |

### Guardrails

A change that improves the North Star but breaks a guardrail is not a win.

| Guardrail | Definition | Why it matters |
|---|---|---|
| **False-flag rate (offline)** | false positives ÷ all flags, per issue type, on the eval set (1 − precision) | Over-flagging blocks good items and teaches suppliers to ignore the tool |
| **False-flag rate (online)** | `issue_dismissed` ÷ `issue_flagged` | The same signal from real reviewers |
| **Unreviewed AI changes** | count of item changes from a suggestion without a `suggestion_accepted` event; must be 0 | Protects the core principle; enforced by a test |
| **Zero-result search rate** | searches with 0 results ÷ all searches | Hiding items that aren't buy-ready could leave buyers with nothing and push them off-catalog |

### Launch targets (hypotheses, not results)

These are the bars the MVP should clear on the eval set before the README reports it as working. They are targets, not measurements.

- Each `error` rule: precision ≥ 0.95 and recall ≥ 0.90.
- Each `warning` rule: precision ≥ 0.80.
- UNSPSC suggestion accuracy: no target until the first baseline run. The target will be set relative to the keyword baseline, and the LLM provider must beat it to be worth its cost.

## 9. Out of scope for the MVP

- Authentication, roles, SSO and multi-tenancy (the persona is chosen in the UI)
- CIF, cXML and BMEcat import (planned for Next)
- Punchout catalogs and live supplier inventory
- A real approval workflow with approvers, delegation and notifications. The MVP routes a request and records its status; nobody approves it.
- Purchase orders, invoices, receiving and ERP integration
- Contract management. `contract_id` is only a flag used for ranking.
- Currency conversion and multi-currency comparison
- Multilingual catalogs
- The full UNSPSC code set. The MVP uses a small curated subset.
- Auto-applying AI suggestions at any confidence
- Production deployment, scale and performance work

## 10. Risks and open questions

| Risk or question | Mitigation or next step |
|---|---|
| LLM self-reported confidence may be poorly calibrated | Report accuracy by confidence bucket in the evals; don't use confidence to auto-apply |
| The cleaned description could invent product facts | The number, unit and part-number preservation check is code-enforced; reviewers see a diff |
| Synthetic eval data may be easier than real catalogs | Label it synthetic everywhere; add real anonymised catalogs only with permission |
| A small UNSPSC subset limits the suggestions | The suggestion is constrained to the subset; out-of-subset items surface as low confidence |
| Hiding items that aren't buy-ready may frustrate buyers | Track the zero-result search rate; revisit "show with warning" if it rises |
| **Open:** should preferred-supplier policy be set at class (6-digit) or commodity (8-digit) level? | Class for the MVP; validate with policy owners in usability tests |
| **Open:** should the spend threshold compare the line total or the request total? | Line total for the MVP, since requests have one line; revisit with multi-line carts |

## 11. Release plan

Build order and status are tracked in [roadmap.md](roadmap.md) and [release-notes.md](release-notes.md). The MVP is built in the order F1 + F2 → F3 → F4 + F5 → F6 → F7, with the eval dataset available early enough to tune F2 thresholds.
