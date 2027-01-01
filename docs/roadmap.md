# Roadmap

*Last updated 2027-01-01. Status keys: **Done**, **In progress**, **Planned**.*

## How features are scored

**RICE = (Reach × Impact × Confidence) ÷ Effort**

BuyReady has no users yet, so Reach can't be a user count. It is a **relative 1 to 10 planning estimate** of how much of the core loop (upload → fix → search → buy) a feature touches, across the three personas. None of these scores is a measurement. They exist to make trade-offs explicit and will be revisited after usability sessions.

| Factor | Scale |
|---|---|
| Reach | 1 to 10, share of the core loop and personas touched (estimate) |
| Impact | 3 = massive, 2 = high, 1 = medium, 0.5 = low, 0.25 = minimal |
| Confidence | 100% = evidence in public docs or an obvious dependency; 80% = strong assumption; 50% = guess |
| Effort | person-weeks for one builder (estimate) |

## RICE scores

| Feature | Reach | Impact | Confidence | Effort | RICE | Horizon |
|---|---:|---:|---:|---:|---:|---|
| F1 Catalog CSV ingestion + schema validation | 10 | 2 | 100% | 0.5 | **40.0** | Now |
| F1 Re-upload as a new version, with resolved / remaining / new issues | 8 | 2 | 100% | 0.5 | **32.0** | Now |
| F2 Deterministic quality rules | 10 | 3 | 100% | 1 | **30.0** | Now |
| F5 Buyer search with contracted and preferred ranking | 8 | 2 | 80% | 0.5 | **25.6** | Now |
| F6 Telemetry + metrics page | 8 | 1 | 100% | 0.5 | **16.0** | Now |
| F4 Guided buying rules (preferred supplier, threshold routing) | 7 | 2 | 80% | 0.75 | **14.9** | Now |
| F7 Labelled eval set + eval script | 6 | 2 | 100% | 1 | **12.0** | Now |
| F3 AI enrichment + review queue | 8 | 2 | 50% | 1.5 | **5.3** | Now |
| Issue dismissal ("false flag") with reason, judgment-based rules only | 5 | 1 | 80% | 0.25 | **16.0** | Now (P1) |
| Inline editing of item fields (price, UOM, description) | 7 | 2 | 80% | 1 | **11.2** | Next |
| "Possible misclassification" warning: accepted code that doesn't fit the description | 7 | 2 | 50% | 1.5 | **4.7** | Next |
| CIF and cXML catalog import | 6 | 2 | 80% | 1.5 | **6.4** | Next |
| Supplier-side review of suggestions before publishing | 6 | 2 | 50% | 1 | **6.0** | Next |
| Bulk accept of high-confidence suggestions (still human-triggered) | 5 | 1 | 80% | 0.5 | **8.0** | Next |
| Catalog version diff (price increases, new and removed items) | 5 | 1 | 80% | 1 | **4.0** | Next |
| Time-to-buy-ready metric (upload to buy-ready, per catalog) | 4 | 1 | 80% | 0.5 | **6.4** | Next |
| Roles and authentication | 6 | 1 | 100% | 1.5 | **4.0** | Next |
| Near-duplicate detection with embeddings | 4 | 1 | 50% | 1.5 | **1.3** | Later |
| Learning from reviewer decisions (few-shot from accepted suggestions) | 5 | 2 | 50% | 2 | **2.5** | Later |
| Attribute extraction (colour, size, pack quantity) | 5 | 1 | 50% | 2 | **1.3** | Later |
| Multi-line carts and request-level thresholds | 4 | 1 | 80% | 1 | **3.2** | Later |
| Punchout catalog support | 4 | 2 | 50% | 3 | **1.3** | Later |

### Why the order isn't pure RICE

F3 (AI enrichment) scores lowest of the MVP features because confidence in its impact is low until it is measured. It stays in **Now** because it is the product's core bet and F7 is what raises that confidence. F7 is built alongside F2 so the rule thresholds are tuned against labelled data rather than guessed.

Possible-misclassification warnings have low confidence (50%) because a wrong-but-valid code is hard to detect without new false flags. They wait until the eval set can measure that false-flag rate.

Inline editing scores higher than some Now items but waits for Next: re-upload already gives suppliers a complete fix loop that matches how they work today (edit the source file, upload a new version), and inline edits raise questions about syncing edits back to the supplier's master file.

## Now: MVP

| Feature | Status |
|---|---|
| PM artifacts (problem, personas, PRD, roadmap, competitive review) | Done |
| F1 Catalog ingestion, re-upload versions, corrected CSV download | Done |
| F2 Quality rules and dismissals | Done |
| F3 AI suggestions + review queue, with the paid-provider cost guard | Done (baseline measured in F7; LLM eval planned) |
| F4 Guided buying rules | Done |
| F5 Buyer search and request | Done |
| F6 Telemetry + metrics page | Done |
| F7 Eval dataset + eval script | Done (baseline and one Claude Haiku 5.5 held-out run); description scoring planned |

## Next

Inline editing of item fields, search synonyms and typo tolerance, "possible misclassification" warnings (a valid code that doesn't fit the description is not detected today), CIF and cXML import, supplier-side review, human-triggered bulk accept, catalog version diffs (price changes, new and removed items), time-to-buy-ready, roles and authentication.

## Later

Embedding-based near-duplicates, learning from reviewer decisions, attribute extraction, multi-line carts, punchout.

## Not planned

PO, invoice and ERP integration; contract authoring; supplier onboarding. BuyReady is a quality and guidance layer, not a procurement suite (see [prd.md](prd.md), section 9).
