# Evals (PRD F7)

> **Synthetic eval set.** Every number on this page comes from 237 invented catalog items with hand-written labels ([data/eval/](../data/eval/README.md)). It is not real supplier data and not real usage. It shows how the rules and the baseline behave on cases we thought to write, not how they would do on a real catalog.

This page is written by `python -m app.evals` from [evals.json](evals.json). Each percentage has its count beside it; with 2 to 14 planted cases per rule, one item moves a rule's score a lot.

## How it works

- The set is split before any tuning into a **tuning set** (118 items) and a **held-out test set** (119 items). Each scenario was written twice with different wording and prices; a seeded coin flip per block decides which variant goes where.
- Rules and the baseline may be tuned on the tuning set only. The test set is run once, at the end; the script refuses a second test run for the same provider, model and prompt unless a reason is given, and records it.
- A rule scores a true positive when it flags the labelled row with the labelled rule code. Near misses are rows planted to tempt a rule into a false flag.
- UNSPSC accuracy is measured on every item whose code needs fixing. The denominator includes items the rules never sent to the provider, so a rules miss counts against suggestions too. "No match" is counted separately from right and wrong codes.
- Launch targets (PRD section 8): each error rule precision ≥ 0.95 and recall ≥ 0.90; each warning rule precision ≥ 0.80. No UNSPSC target was set before the first baseline run.

## Held-out test set

Not run yet.

## Tuning set

Reported separately from the test set. These numbers are after tuning on this same set, so they flatter the rules; the test set is the honest figure.

### Tuning set, first run (before any tuning)

- Provider: `baseline`, model `keyword-baseline-v1`, prompt `keywords-v1`
- Run at 2027-01-01T13:23:21+00:00, commit `8d41c60` (with uncommitted changes)
- 118 items

**Rules, per rule code**

| Rule | Severity | Precision | Recall | Near misses flagged | Target | Met? |
|---|---|---|---|---|---|---|
| `required_blank` | error | 100% (4/4) | 100% (4/4) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `price_not_positive` | error | 100% (3/3) | 100% (3/3) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `currency_malformed` | error | 100% (2/2) | 100% (2/2) | 0 of 1 | P ≥ 0.95, R ≥ 0.90 | met |
| `duplicate_key` | error | 100% (2/2) | 100% (2/2) | 0 of 1 | P ≥ 0.95, R ≥ 0.90 | met |
| `duplicate_manufacturer_part` | warning | 100% (2/2) | 100% (2/2) | 0 of 2 | P ≥ 0.80 | met |
| `uom_not_accepted` | error | 100% (3/3) | 100% (3/3) | 0 of 1 | P ≥ 0.95, R ≥ 0.90 | met |
| `uom_pack_conflict` | warning | 100% (3/3) | 75% (3/4) | 0 of 5 | P ≥ 0.80 | met |
| `unspsc_missing` | error | 100% (4/4) | 100% (4/4) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `unspsc_malformed` | error | 100% (3/3) | 100% (3/3) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `unspsc_not_on_list` | error | 100% (13/13) | 100% (13/13) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `price_outlier` | warning | 33% (4/12) | 57% (4/7) | 4 of 8 | P ≥ 0.80 | **missed** |
| `description_hard_to_read` | warning | 57% (4/7) | 80% (4/5) | 2 of 3 | P ≥ 0.80 | **missed** |

**Rules, per issue type**

| Issue type | Precision | Recall |
|---|---|---|
| `missing_required_field` | 100% (9/9) | 100% (9/9) |
| `duplicate_item` | 100% (4/4) | 100% (4/4) |
| `uom_mismatch` | 100% (6/6) | 86% (6/7) |
| `unspsc_not_accepted` | 100% (20/20) | 100% (20/20) |
| `price_outlier` | 33% (4/12) | 57% (4/7) |
| `description_quality` | 57% (4/7) | 80% (4/5) |

**UNSPSC suggestions**

20 items need a code: 12 have a fitting code on the accepted list, 8 have none.

| Measure | Result |
|---|---|
| Top-1 accuracy, 8-digit commodity (items with a fitting code) | 50% (6/12) |
| Top-1 accuracy, 6-digit class (items with a fitting code) | 50% (6/12) |
| Said "no match" although a code fits | 50% (6/12) |
| Gave a wrong code | 0% (0/12) |
| Correct "no match" (items where no code fits) | 62% (5/8) |
| Gave a code although none fits | 38% (3/8) |
| Overall correct (right code or right "no match") | 55% (11/20) |
| Not asked (no rule flagged the code) or invalid answer | 0 not asked, 0 invalid |

By confidence (the baseline's confidence is a keyword match score, not a probability):

| Confidence | Answers | Correct |
|---|---|---|
| 0.00-0.49 | 11 | 45% (5/11) |
| 0.50-0.79 | 8 | 62% (5/8) |
| 0.80-1.00 | 1 | 100% (1/1) |

### Tuning set, latest run (after tuning)

- Provider: `baseline`, model `keyword-baseline-v2`, prompt `keywords-v2`
- Run at 2027-01-01T13:26:33+00:00, commit `8d41c60` (with uncommitted changes)
- 118 items

**Rules, per rule code**

| Rule | Severity | Precision | Recall | Near misses flagged | Target | Met? |
|---|---|---|---|---|---|---|
| `required_blank` | error | 100% (4/4) | 100% (4/4) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `price_not_positive` | error | 100% (3/3) | 100% (3/3) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `currency_malformed` | error | 100% (2/2) | 100% (2/2) | 0 of 1 | P ≥ 0.95, R ≥ 0.90 | met |
| `duplicate_key` | error | 100% (2/2) | 100% (2/2) | 0 of 1 | P ≥ 0.95, R ≥ 0.90 | met |
| `duplicate_manufacturer_part` | warning | 100% (2/2) | 100% (2/2) | 0 of 2 | P ≥ 0.80 | met |
| `uom_not_accepted` | error | 100% (3/3) | 100% (3/3) | 0 of 1 | P ≥ 0.95, R ≥ 0.90 | met |
| `uom_pack_conflict` | warning | 100% (4/4) | 100% (4/4) | 0 of 5 | P ≥ 0.80 | met |
| `unspsc_missing` | error | 100% (4/4) | 100% (4/4) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `unspsc_malformed` | error | 100% (3/3) | 100% (3/3) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `unspsc_not_on_list` | error | 100% (13/13) | 100% (13/13) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `price_outlier` | warning | 33% (4/12) | 57% (4/7) | 4 of 8 | P ≥ 0.80 | **missed** |
| `description_hard_to_read` | warning | 100% (4/4) | 80% (4/5) | 0 of 3 | P ≥ 0.80 | met |

**Rules, per issue type**

| Issue type | Precision | Recall |
|---|---|---|
| `missing_required_field` | 100% (9/9) | 100% (9/9) |
| `duplicate_item` | 100% (4/4) | 100% (4/4) |
| `uom_mismatch` | 100% (7/7) | 100% (7/7) |
| `unspsc_not_accepted` | 100% (20/20) | 100% (20/20) |
| `price_outlier` | 33% (4/12) | 57% (4/7) |
| `description_quality` | 100% (4/4) | 80% (4/5) |

**UNSPSC suggestions**

20 items need a code: 12 have a fitting code on the accepted list, 8 have none.

| Measure | Result |
|---|---|
| Top-1 accuracy, 8-digit commodity (items with a fitting code) | 100% (12/12) |
| Top-1 accuracy, 6-digit class (items with a fitting code) | 100% (12/12) |
| Said "no match" although a code fits | 0% (0/12) |
| Gave a wrong code | 0% (0/12) |
| Correct "no match" (items where no code fits) | 100% (8/8) |
| Gave a code although none fits | 0% (0/8) |
| Overall correct (right code or right "no match") | 100% (20/20) |
| Not asked (no rule flagged the code) or invalid answer | 0 not asked, 0 invalid |

By confidence (the baseline's confidence is a keyword match score, not a probability):

| Confidence | Answers | Correct |
|---|---|---|
| 0.00-0.49 | 8 | 100% (8/8) |
| 0.50-0.79 | 10 | 100% (10/10) |
| 0.80-1.00 | 2 | 100% (2/2) |

### Every failure on the tuning set (latest run)

| Item | Rule | Failure | Description | Label note |
|---|---|---|---|---|
| A-DSK-09 | `price_outlier` | missed | Tape dispenser, desktop, grey | decimal slip: should be 6.40 |
| A-SAF-04 | `price_outlier` | missed | Safety goggles, splash resistant | extra digit: should be 6.40; fewer than 5 comparable items |
| B-PER-08 | `price_outlier` | missed | Ergonomic keyboard, split layout | entered as 0.59 instead of 59.00 |
| A-DSK-08 | `price_outlier` | false flag (a planted near miss) | Stapler, heavy duty, 100-sheet capacity | heavy-duty model, correctly priced |
| A-PEN-11 | `price_outlier` | false flag (a planted near miss) | Executive ballpoint pen, brushed steel, gift case | expensive, but the price is right for this pen |
| A-VWC-01 | `price_outlier` | false flag | Monitor, 24 inch, full HD | coded as a keyboard: on the accepted list, but wrong |
| B-PAP-04 | `price_outlier` | false flag | Premium multipurpose paper, 28 lb, letter |  |
| B-PAP-06 | `price_outlier` | false flag (a planted near miss) | Copy paper, 11 x 17, tabloid, 500 sheets | tabloid paper costs more; correctly priced |
| B-PCK-01 | `price_outlier` | false flag | Highlighters, assorted, 6/PK |  |
| B-PCK-04 | `price_outlier` | false flag | Wooden pencils, HB, dozen | a dozen listed as EA; should be DZ |
| B-PER-07 | `price_outlier` | false flag (a planted near miss) | Flatbed scanner, A4, 4800 dpi | a scanner shares a class with mice; correctly priced |
| A-TXT-05 | `description_hard_to_read` | missed | Degr. conc. 1qt |  |
| A-VWC-01 | (no rule) | not caught: valid but wrong code 43211706, truth 43211902 | Monitor, 24 inch, full HD | coded as a keyboard: on the accepted list, but wrong |

## Limits of this eval

- Synthetic and small: 237 items, written by the same person who wrote the rules. Real catalogs will have problems nobody thought to plant.
- Labels were written before the rules were run on the set, but by someone who knew the rules. The hardest cases ("Ntbk 15.6in i5", a set of 4 sold as EA) were included because we expected misses.
- Description rewrites are not scored yet (planned): they need a human or model judge.
- The keyword baseline is a floor for comparison, not a product answer.
