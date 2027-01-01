# BuyReady: Product Requirements Document

| | |
|---|---|
| **Status** | Approved v0.2 |
| **Owner** | Pranav Magdum (PM) |
| **Last updated** | 2027-01-01 |
| **Related** | [Problem statement](problem-statement.md) · [Personas](personas.md) · [Roadmap](roadmap.md) · [Competitive review](competitive-review.md) |

**Changes in v0.2:** repositioned from validation to proposed fixes and quality checks; added catalog re-upload versioning; each row gets its own internal ID; the UNSPSC check uses "the buyer's accepted code list"; price outliers are compared within class, UOM and currency using scaled MAD, with a defined MAD = 0 case; unit synonyms are normalised in the description check; dismissal limits and de-duplicated `issue_flagged` events; the selection metrics are split; the open questions are decided.

## 1. Summary

BuyReady is a catalog quality and guided buying assistant for procurement catalogs. A supplier uploads a catalog as CSV. BuyReady runs deterministic quality checks, proposes UNSPSC categories and cleaner descriptions with an LLM, applies the buying organization's policies (preferred suppliers, spend-threshold approvals), and gives employee buyers a search in which contracted and preferred items rank first.

The product has one outcome: **more catalog items that an employee can find, trust and buy within policy.** We call such an item *buy-ready*.

## 2. Problem

Procurement suites already validate catalogs well. SAP Ariba, for example, reports each error with its field and line number and lets buyers configure their own validation rules. What validation leaves to the supplier is the fix, and validation checks whether a value is *allowed*, not whether it is *good*. A description can pass every rule and still be unreadable, and a price can be a valid positive number and still be ten times what comparable items cost. See [problem-statement.md](problem-statement.md).

BuyReady goes from **"here is the error"** to **"here is a proposed fix, reviewed by a human, with measured accuracy"**, and adds **quality checks** (readability, price outliers) alongside validity checks.

## 3. Goals and non-goals

**Goals (MVP)**
1. For each issue, a supplier catalog manager gets a reason and, where the product can offer one, a proposed fix to review. They also see quality problems (hard-to-read descriptions, implausible prices) that validity checks let through.
2. A reviewer can fix classification and description problems by accepting or rejecting AI suggestions, without trusting the AI blindly.
3. A supplier can correct a catalog by re-uploading it and immediately see which issues were resolved, which remain and which are new.
4. A buyer searching the catalog sees contracted and preferred items first and knows before submitting whether a request needs approval.
5. A policy owner can see how buy-ready the catalog is and whether the AI and the rules can be trusted, using numbers from real events and a labelled eval set.

**Non-goals (MVP)**
- Replacing a procurement suite. BuyReady is a quality and guidance layer, not a system of record for POs, invoices or contracts.
- Autonomous AI changes. No AI output changes catalog data without a human decision.

## 4. Personas

Three proto-personas; details and assumptions to validate are in [personas.md](personas.md).

| Persona | Primary job | Main screen |
|---|---|---|
| **Sam**, supplier catalog manager | Get the catalog accepted and kept accurate with the least rework | Upload, issues and versions |
| **Riya**, employee buyer | Find the right item fast and not get in trouble for buying it | Search |
| **Dana**, procurement policy owner | Steer spend to contracted and preferred suppliers, with controls | Policies, review queue and metrics |

In the MVP, review of AI suggestions is done by the policy owner or a catalog admin on the buying side. Supplier-side review is planned (see [roadmap](roadmap.md)).

## 5. Design principle: the model suggests, code decides

| Concern | Who decides | How |
|---|---|---|
| Is a field missing, a price an outlier, a UOM accepted, a UNSPSC code on the buyer's list? | **Code** | Deterministic rules with fixed thresholds, unit-tested |
| What UNSPSC code fits this item? What is a clearer description? | **Model proposes** | LLM returns a suggestion, a confidence score (0 to 1) and a short rationale |
| Is the suggestion well-formed and safe to show? | **Code** | A suggested code must be on the buyer's accepted list. A cleaned description must keep every quantity and part number (section 7, F3) |
| Is the suggestion applied? | **Human** | Accept or reject in the review queue. No auto-apply at any confidence in the MVP |
| Is the item buy-ready after a change? | **Code** | Rules re-run on the updated item |
| Does a request need approval? Which items rank first? | **Code** | Policy table and ranking function, no model involvement |

Every decision (rule flag, suggestion shown, accepted, rejected, dismissed) is written to the event log with the actor, the item and the inputs.

The LLM sits behind one interface with three implementations: Claude, Gemini, and an offline keyword baseline. The baseline lets the app and tests run without an API key and gives the evals a non-LLM comparison.

## 6. Definitions

- **Catalog**: a named set of items from one upload stream. A catalog has one or more **versions**; exactly one is **active**.
- **Catalog version**: the items from one uploaded file. Uploading a corrected file creates a new version, which becomes active. Earlier versions are kept, read-only.
- **Catalog item**: one row of a version. Every row gets its own **internal ID**, so duplicate rows can be stored and flagged. `supplier_id` + `supplier_part_id` is the *business key*, not a database key.
- **Item key**: the business key plus its occurrence number in the file (the second row with the same key gets occurrence 2). It matches items across versions.
- **Issue**: a rule finding on an item, with a type, a rule code, a severity and a message.
- **Issue fingerprint**: a hash of the item key, the rule code, the field and the input values the rule read (its *evidence*). Identical data always produces the same fingerprint.
- **Issue status**: `open`, `dismissed` (a reviewer marked it a false flag) or `resolved` (the rule no longer fires).
- **Severity**: `error` (blocks buy-ready) or `warning` (shown, does not block).
- **Buyer's accepted code list**: the UNSPSC codes this buying organization accepts. In the MVP it is a small curated list. A real UNSPSC code that is not on it is not invalid; it is *not accepted by this buyer*, which still blocks the item. The same idea applies to the **buyer's accepted UOM list**.
- **Buy-ready item**: an item in the active version with zero open `error` issues. Only buy-ready items appear in buyer search.
- **Preferred item**: an item whose supplier is the preferred supplier for the item's UNSPSC class (first 6 digits of the code).
- **Contracted item**: an item with a non-empty `contract_id`.

## 7. Features, user stories and acceptance criteria

Priorities: **P0** must ship in the MVP, **P1** should ship, **P2** only if time allows.

### F1. Catalog ingestion and versions

**Catalog CSV schema**

| Column | Required | Notes |
|---|---|---|
| `supplier_id` | yes | |
| `supplier_name` | yes | |
| `supplier_part_id` | yes | Should be unique per supplier; duplicates are flagged, not rejected |
| `description` | yes | |
| `unit_price` | yes | Positive number |
| `currency` | yes | ISO 4217 three-letter code. **One currency per catalog** in the MVP |
| `uom` | yes | Must be on the buyer's accepted UOM list, for example `EA`, `BX`, `PK` |
| `unspsc_code` | column required, value may be blank | 8 digits, no punctuation. Blank values are flagged, not rejected |
| `manufacturer`, `manufacturer_part_id`, `short_name`, `lead_time_days`, `contract_id` | no | |

**US-1.1 (P0)** As a supplier catalog manager, I want to upload my catalog as a CSV so that I don't have to enter items one by one.
- Given a UTF-8 CSV with all required columns, when I upload it, then every row is stored as a catalog item with its own internal ID and source line number, and I see a summary: rows read, items stored, issues by severity and the buy-ready rate.
- Given a file missing a required column, when I upload it, then the upload is rejected before any row is stored, and the message names each missing column.
- Given a file with more than one currency, when I upload it, then it is rejected, and the message lists the currencies found.
- Given a file that is not valid CSV, not UTF-8, larger than 5 MB, empty, or longer than 10,000 rows, when I upload it, then it is rejected with a message saying which limit was hit.
- Problems in individual rows (a blank description, a bad price, a repeated part ID) never reject the file. They become issues on the item (F2).
- An `upload` event is logged with the row count and the outcome, including rejections.

**US-1.2 (P1)** As a supplier catalog manager, I want to download a CSV template so that my file has the right columns the first time.
- The template contains the header row and one example row, and it passes schema validation unchanged.

**US-1.3 (P0)** As a supplier catalog manager, I want to re-upload a corrected CSV so that I can fix problems in my own tools and see what changed.
- Given an existing catalog, when I upload a new file to it, then a new version is created and becomes the active version. The previous version is kept, read-only, and no longer counts towards search or metrics.
- The upload result shows three lists, matched by issue fingerprint against the previous active version: **resolved** (no longer fire), **remaining** (still open) and **new** (did not exist before).
- A dismissal (US-2.3) carries over to the new version when the same fingerprint appears again, meaning the item's relevant data is unchanged.
- `issue_flagged` is not logged again for remaining issues (see US-2.1).
- A file rejected at the schema stage does not create a version, and the active version is unchanged.
- Accepted AI suggestions (F3) carry over when the new row still has the original value that the suggestion replaced. *Built with F3.*

### F2. Quality checks (deterministic rules)

| Issue type | Rule code | Fires when | Severity | Dismissible |
|---|---|---|---|---|
| `missing_required_field` | `required_blank` | A required value is blank | error | no |
| `missing_required_field` | `price_not_positive` | `unit_price` is not a number or is ≤ 0 | error | no |
| `missing_required_field` | `currency_malformed` | `currency` is not a three-letter code | error | no |
| `duplicate_item` | `duplicate_key` | A later row has the same `supplier_id` + `supplier_part_id` (case-insensitive) as an earlier row | error (on the later row) | no |
| `duplicate_item` | `duplicate_manufacturer_part` | Same supplier, different part IDs, same `manufacturer` + `manufacturer_part_id` | warning (on the later row) | yes |
| `price_outlier` | `price_outlier` | See the price outlier rule below | warning | yes |
| `uom_mismatch` | `uom_not_accepted` | `uom` is not on the buyer's accepted UOM list | error | no |
| `uom_mismatch` | `uom_pack_conflict` | The description states a pack (for example "12/PK", "box of 100") but `uom` is `EA`; or `uom` is a pack unit but the description says "each" or "single" | warning | yes |
| `unspsc_not_accepted` | `unspsc_missing` | `unspsc_code` is blank | error | no |
| `unspsc_not_accepted` | `unspsc_malformed` | `unspsc_code` is not exactly 8 digits | error | no |
| `unspsc_not_accepted` | `unspsc_not_on_list` | A well-formed code that is not on the buyer's accepted list. Message: "UNSPSC code 43211503 is not in this buyer's accepted list" | error | no |

A blank UNSPSC code is reported once, as `unspsc_missing`, not also as a missing required field. A blank UOM is reported as `required_blank`, not also as `uom_not_accepted`.

**Price outlier rule**
1. **Peer group**: items in the same version with the same UNSPSC class (first 6 digits of a well-formed code), the same UOM and the same currency, and a valid positive price. Later rows of exact duplicates are left out. An item priced per box is never compared with items priced each.
2. The rule runs only when the peer group has at least **5** items, counting the item itself.
3. **Scale**: `1.4826 × MAD`, where MAD is the median of absolute deviations from the group median. This makes the scale comparable to a standard deviation for normally distributed prices.
4. **When MAD = 0** (more than half the group has the same price), the scale falls back to `1.2533 × mean absolute deviation from the median`. If that is also 0, every price in the group is identical and nothing is flagged.
5. **Flag** when the robust score `|price − median| ÷ scale` is greater than **3.5** *and* the price differs from the median by at least **50%**. The second condition stops tiny differences being flagged when most prices are identical and the scale is small.
6. Evidence for the fingerprint is the item's own price, UOM, currency and class, not the peer statistics. A dismissal therefore holds until the item itself changes.

All thresholds live in one config module so they can be tuned against the eval set.

**US-2.1 (P0)** As a supplier catalog manager, I want every item checked against the rules on upload so that I can fix problems before buyers see them.
- Given an uploaded catalog, when ingestion finishes, then every rule in the table has run on every item, and each finding is stored as an issue with its type, rule code, severity, field, source line and a plain-language message.
- The same input always produces the same issues (no randomness, no model calls in rules).
- `issue_flagged` is logged **once per fingerprint per catalog**: on the first upload where it appears. Re-running the rules on unchanged data, or re-uploading a file where the issue remains, does not log it again. This keeps the false-flag rate honest.

**US-2.2 (P0)** As a supplier catalog manager, I want to filter issues by type and severity so that I can fix the blockers first.
- The issues view lists items with open issues, sortable by severity, filterable by issue type, severity and status, and shows the catalog's buy-ready rate at the top.

**US-2.3 (P1)** As a policy owner, I want to dismiss a judgment-based flag as a false flag, with a reason, so that it stops distracting suppliers and the false-flag metric reflects real rule mistakes.
- Only rules marked **Dismissible** in the table above can be dismissed. These are the judgment-based rules: price outliers, pack conflicts and manufacturer-part near-duplicates. Fact-based errors (a blank field, a non-positive price, an unaccepted UOM or UNSPSC code, a repeated business key) cannot be dismissed, so a dismissal can never make an item without a price or an accepted category buy-ready. If a fact-based error is wrong, the fix is to the data or to the buyer's accepted list.
- Dismissing requires a non-empty reason. The issue becomes `dismissed` and an `issue_dismissed` event is logged with the reason.
- A dismissal is stored against the catalog and the issue fingerprint. It survives a rule re-run on unchanged data and carries over to new versions with the same fingerprint. If the item's relevant data changes, the fingerprint changes and the new finding is open.

### F3. AI enrichment and review queue

**US-3.1 (P0)** As a policy owner, I want a suggested UNSPSC code for items with an `unspsc_not_accepted` issue so that I don't have to look codes up by hand.
- For each such item, the system requests a suggestion from the configured provider, passing the item fields and the buyer's accepted code list.
- A suggestion is stored only if the code is on the accepted list and the confidence is between 0 and 1. Anything else is discarded and logged as `suggestion_invalid`.
- Each stored suggestion shows the current value, the suggested value with its title, the confidence and the model's rationale.

**US-3.2 (P0)** As a policy owner, I want suggested cleaner descriptions for hard-to-read items so that buyers can find and recognise them.
- Description suggestions are requested for items whose description fails a deterministic readability check: fewer than 4 words, all capitals, or containing abbreviations from a known list (for example `BLK`, `W/`, `ASSTD`).
- **Preservation check (code decides).** Before comparing the two descriptions, quantity expressions are normalised: unit synonyms map to one canonical unit (`PK`, `PACK`, `PKG` → pack; `BX` → box; `CS` → case; `EA` → each; `IN`, `"` → inch) and forms such as `12/PK`, `12PK`, `12-pack` and `pack of 12` all become *12 pack*. The cleaned description must then contain exactly the same multiset of quantities (value and unit) and the same set of part numbers (tokens mixing letters and digits, compared case-insensitively) as the original. So `12/PK` → `pack of 12` passes, while `12/PK` → `pack of 10`, `12/PK` → `box of 12`, or an added number or part number fails. A failed check discards the suggestion and logs `suggestion_invalid`.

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
- A policy maps a UNSPSC class (6 digits) to one preferred `supplier_id`. Creating, changing or removing a policy is logged as `policy_changed`.

**US-4.2 (P0)** As a policy owner, I want requests above a spend threshold to route to approval so that large purchases get a second look.
- There is one global threshold (default 1,000 in the catalog currency) with an optional override per UNSPSC class.
- When a buyer submits a request, the **line total** is `unit_price × quantity`. If it is above the applicable threshold, the request status is `needs_approval` and the buyer sees the reason and the threshold. Otherwise it is `within_policy`.
- The routing decision is shown before submission, not only after.
- A `request_submitted` event is logged with the total, the threshold and the status.

**US-4.3 (P1)** As a buyer, I want to be told when a preferred alternative exists so that I can switch before submitting.
- When I select a non-preferred item and a buy-ready preferred item exists in the same UNSPSC class, I see a prompt linking to it.

### F5. Buyer search

**US-5.1 (P0)** As a buyer, I want to search the catalog by keyword so that I can find what I need.
- Search matches the query against description, short name, manufacturer and part IDs, case-insensitively.
- Only buy-ready items in active catalog versions are returned.
- A `search` event is logged with the query and the result count, including zero-result searches.

**US-5.2 (P0)** As a buyer, I want contracted and preferred items ranked first so that the compliant choice is the easy one.
- Results are ordered by tier, then by text relevance within a tier: tier 1 contracted, tier 2 preferred supplier, tier 3 other.
- Each result shows a "Contracted" or "Preferred" badge where it applies, plus price, UOM and supplier.

**US-5.3 (P0)** As a buyer, I want to select an item and enter a quantity so that I can raise a request.
- Selecting an item logs one `item_selected` event with `is_preferred` and `is_contracted` flags. An item can be both.

### F6. Telemetry and metrics page

**US-6.1 (P0)** As a policy owner, I want every key action logged so that the metrics come from real behaviour.
- Events are stored in an `events` table with timestamp, event type, actor role, catalog, version and item references, and a JSON payload.
- Event types: `upload`, `issue_flagged`, `issue_dismissed`, `suggestion_shown`, `suggestion_accepted`, `suggestion_rejected`, `suggestion_invalid`, `search`, `item_selected`, `request_submitted`, `policy_changed`.

**US-6.2 (P0)** As a policy owner, I want a metrics page so that I can see whether the catalog and the AI are getting better.
- The page shows the metrics in section 8, each with its definition, numerator and denominator, and the time window.
- When a denominator is zero, the page shows "no data yet", not 0%.

### F7. Evals

**US-7.1 (P0)** As the PM, I want a labelled test catalog with planted errors so that I can measure rules and AI before claiming anything.
- A synthetic catalog of about 200 items across office supplies, IT hardware and MRO, with a label file giving each item's true UNSPSC code and the rule codes planted in it.
- Planted errors cover every rule in F2, including near-misses that should *not* fire: a high but legitimate price, a box-priced item among each-priced items, the same manufacturer part sold by two different suppliers.
- It also includes quality problems that pass every validity rule, to test whether the quality checks find them.

**US-7.2 (P0)** As the PM, I want an eval script that reports precision and recall per issue type and UNSPSC suggestion accuracy.
- One command runs the rules and the configured suggestion provider on the eval catalog and writes `docs/evals.md` with: precision, recall and counts per issue type and rule code; UNSPSC top-1 accuracy at commodity (8-digit) and class (6-digit) level; accuracy by confidence bucket; provider and model name, date and commit hash.
- The script is deterministic with the baseline provider.

## 8. Success metrics

No metric in this project is reported from invented data. Metrics come from the event log (real sessions) or from the eval script (labelled synthetic data), and each reported number says which.

### North Star: buy-ready item rate

> **Buy-ready item rate** = items with zero open `error` issues ÷ all items, in active catalog versions

Why this metric: an item that isn't buy-ready is invisible to buyers in BuyReady and, in a real suite, is the item that fails to load, gets misclassified by policy or is never found. Raising the rate is the supplier's goal, the policy owner's goal and the precondition for the buyer's goal. It moves when rules find real issues and when fixes (re-uploads or accepted suggestions) resolve them, so it reflects the whole loop.

It is computed from current item and issue state, per catalog and overall, and shown alongside the count of items, so a small catalog at 100% isn't mistaken for a large one.

### Input metrics

| Metric | Definition | Source |
|---|---|---|
| Suggestion acceptance rate | accepted ÷ (accepted + rejected), split by suggestion type | events |
| Issues by type | open, dismissed and resolved counts per issue type and severity | issues table |
| **Preferred or contracted selection rate** | `item_selected` where `is_preferred` or `is_contracted` ÷ all `item_selected` | events |
| Preferred selection rate | `item_selected` where `is_preferred` ÷ all `item_selected` | events |
| Contracted selection rate | `item_selected` where `is_contracted` ÷ all `item_selected` | events |
| Issues resolved per re-upload | resolved ÷ (resolved + remaining), per new version | issues table |
| UNSPSC suggestion accuracy | correct top-1 suggestions ÷ labelled items, at 8-digit and 6-digit level | eval script |

### Guardrails

A change that improves the North Star but breaks a guardrail is not a win.

| Guardrail | Definition | Why it matters |
|---|---|---|
| **False-flag rate (offline)** | false positives ÷ all flags, per issue type and rule code, on the eval set (1 − precision) | Over-flagging blocks good items and teaches suppliers to ignore the tool |
| **False-flag rate (online)** | `issue_dismissed` ÷ `issue_flagged`, for dismissible rules only | The same signal from real reviewers. `issue_flagged` is logged once per fingerprint, so re-runs and re-uploads don't inflate the denominator |
| **Unreviewed AI changes** | count of item changes from a suggestion without a `suggestion_accepted` event; must be 0 | Protects the core principle; enforced by a test |
| **Zero-result search rate** | searches with 0 results ÷ all searches | Hiding items that aren't buy-ready could leave buyers with nothing and push them off-catalog |

### Launch targets (hypotheses, not results)

These are the bars the MVP should clear on the eval set before the README reports it as working. They are targets, not measurements.

- Each `error` rule: precision ≥ 0.95 and recall ≥ 0.90.
- Each `warning` rule: precision ≥ 0.80.
- UNSPSC suggestion accuracy: no target until the first baseline run. The target will be set relative to the keyword baseline, and the LLM provider must beat it to be worth its cost.

## 9. Out of scope for the MVP

- Authentication, roles, SSO and multi-tenancy (the persona is chosen in the UI)
- **Inline editing of item fields** (planned for Next; in the MVP, data is fixed by re-upload or by accepting a suggestion)
- CIF, cXML and BMEcat import (planned for Next)
- Punchout catalogs and live supplier inventory
- A real approval workflow with approvers, delegation and notifications. The MVP routes a request and records its status; nobody approves it.
- Purchase orders, invoices, receiving and ERP integration
- Contract management. `contract_id` is only a flag used for ranking.
- More than one currency per catalog, and currency conversion
- Multilingual catalogs
- The full UNSPSC code set. The MVP uses a small curated accepted list.
- Editing the buyer's accepted code and UOM lists in the UI (they are config files in the MVP)
- Auto-applying AI suggestions at any confidence
- Production deployment, scale and performance work

## 10. Decisions, risks and open questions

**Decided**

| Question | Decision |
|---|---|
| Spend threshold: line total or request total? | **Line total** (`unit_price × quantity`), since MVP requests have one line. Revisit with multi-line carts (Later) |
| Preferred-supplier policy: class or commodity level? | **UNSPSC class** (first 6 digits). Validate granularity in usability tests |
| Currencies per catalog | **One** in the MVP |
| Which flags can be dismissed? | **Judgment-based rules only** (price outlier, pack conflict, manufacturer-part near-duplicate) |

**Risks**

| Risk | Mitigation |
|---|---|
| LLM self-reported confidence may be poorly calibrated | Report accuracy by confidence bucket in the evals; don't use confidence to auto-apply |
| A cleaned description could invent product facts | The preservation check is code-enforced; reviewers see a diff |
| Synthetic eval data may be easier than real catalogs | Label it synthetic everywhere; add real anonymised catalogs only with permission |
| A small accepted code list limits the suggestions | Suggestions are constrained to the list; items that fit no code surface as low confidence |
| Hiding items that aren't buy-ready may frustrate buyers | Track the zero-result search rate; revisit "show with warning" if it rises |
| Price outlier peer groups may be too small in real catalogs (class + UOM + currency) | The rule only runs with 5 or more peers; the eval reports how many items were eligible |

## 11. Release plan

Build order and status are tracked in [roadmap.md](roadmap.md) and [release-notes.md](release-notes.md). The MVP is built in the order F1 + F2 → F3 → F4 + F5 → F6 → F7, with the eval dataset available early enough to tune F2 thresholds.
