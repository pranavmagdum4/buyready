# Evals (PRD F7)

> **Synthetic eval set.** Every number on this page comes from 237 invented catalog items with hand-written labels ([data/eval/](../data/eval/README.md)). It is not real supplier data and not real usage. It shows how the rules, the keyword baseline and Claude Haiku 5.5 behave on cases we thought to write, not how they would do on a real catalog.

This page is written by `python -m app.evals` from [evals.json](evals.json). Each percentage has its count beside it; with 2 to 14 planted cases per rule, one item moves a rule's score a lot.

## How it works

- The set is split before any tuning into a **tuning set** (118 items) and a **held-out test set** (119 items). Each scenario was written twice with different wording and prices; a seeded coin flip per block decides which variant goes where.
- Rules and the baseline may be tuned on the tuning set only. The test set is run once, at the end; the script refuses a second test run for the same provider, model and prompt unless a reason is given, and records it.
- A rule scores a true positive when it flags the labelled row with the labelled rule code. Near misses are rows planted to tempt a rule into a false flag.
- UNSPSC accuracy is measured on every item whose code needs fixing. The denominator includes items the rules never sent to the provider, so a rules miss counts against suggestions too. "No match" is counted separately from right and wrong codes.
- Launch targets (PRD section 8): each error rule precision ≥ 0.95 and recall ≥ 0.90; each warning rule precision ≥ 0.80. No UNSPSC target was set before the first baseline run.

## Summary (held-out test set)

- Error rules: launch target met by every rule.
- Warning rules: launch target **missed**.
- Rules that missed their target: `price_outlier`.
- Near misses flagged by mistake: 6 of 20.
- UNSPSC, keyword baseline: right code for 69% (9/13) of items with a fitting code, right "no match" for 75% (6/8) of items with none.
- UNSPSC, claude-haiku-5-5: right code for 100% (13/13), right "no match" for 75% (6/8). PRD target **not met** (details below).

### Baseline against claude-haiku-5-5 (held-out test set, UNSPSC)

| Measure | Baseline (`keyword-baseline-v2`) | claude (`claude-haiku-5-5`) |
|---|---|---|
| Right 8-digit code (items with a fitting code) | 69% (9/13) | 100% (13/13) |
| Right 6-digit class | 69% (9/13) | 100% (13/13) |
| Wrong code (items with a fitting code) | 0% (0/13) | 0% (0/13) |
| "No match" although a code fits | 31% (4/13) | 0% (0/13) |
| Right "no match" (items with no fitting code) | 75% (6/8) | 75% (6/8) |
| A code although none fits | 25% (2/8) | 25% (2/8) |
| **Overall correct** | 71% (15/21) | 90% (19/21) |
| Invalid answers | 0 | 0 |
| Confidence 0.00-0.49: correct of answers | 60% (6/10) | no data (0/0) |
| Confidence 0.50-0.79: correct of answers | 80% (8/10) | 100% (1/1) |
| Confidence 0.80-1.00: correct of answers | 100% (1/1) | 90% (18/20) |
| Calls | 0 (offline) | 21 (0 failed) |
| Tokens | none | 41,620 in, 1,923 out |
| Actual cost (from reported usage) | $0 | $0.005124 |
| Cost per correct answer | $0 (offline) | $0.000270 |

**PRD target (the LLM must beat the baseline on both): not met.** claude-haiku-5-5 beat the baseline on right codes (13/13 against 9/13) and did **not** beat it on right "no match" answers (6/8 against 6/8).

- Run at 2027-01-01T13:38:43+00:00, commit `fe2e2e2`, prompt `unspsc-v1`, the first and only claude-haiku-5-5 run on this set. Nothing was changed to improve the score before or after.
- 21 synthetic items is a small sample: one item moves a rate by 5 to 13 points. The test set is held out but not blind (it was written by the person who tuned the baseline).
- The model's confidence is self-reported and uncalibrated; the baseline's is a keyword match score. The buckets compare each with itself, not with each other.
- The rules are the same code for both runs, so the rule results above apply to both.

Every claude-haiku-5-5 failure on the test set:

| Item | Failure | Description |
|---|---|---|
| B-UNS-15 | code when none: 43211706 (confidence 0.8), truth none | Keyboard tray, under-desk, sliding |
| B-UNS-19 | code when none: 43201827 (confidence 0.8), truth none | USB flash drive, 64 GB |

### Tuning set against test set

The tuning set was tuned on, so its scores are fitted to it. The gap is how much of the tuning did not carry over to new wording.

| Measure | Tuning set (after tuning) | Test set |
|---|---|---|
| `price_outlier` precision | 33% (4/12) | 38% (5/13) |
| `description_hard_to_read` precision | 100% (4/4) | 80% (4/5) |
| `description_hard_to_read` recall | 80% (4/5) | 80% (4/5) |
| UNSPSC right 8-digit code | 100% (12/12) | 69% (9/13) |
| UNSPSC right "no match" | 100% (8/8) | 75% (6/8) |

### Weakest results

- `price_outlier` precision: 38% (5/13)
- UNSPSC top-1 accuracy (8-digit): 69% (9/13)
- UNSPSC correct "no match": 75% (6/8)
- `uom_pack_conflict` recall: 75% (3/4)
- `description_hard_to_read` precision: 80% (4/5)

## Held-out test set

### Test set, baseline

- Provider: `baseline`, model `keyword-baseline-v2`, prompt `keywords-v2`
- Run at 2027-01-01T13:28:14+00:00, commit `ff8a487`
- 119 items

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
| `unspsc_not_on_list` | error | 100% (14/14) | 100% (14/14) | 0 of 0 | P ≥ 0.95, R ≥ 0.90 | met |
| `price_outlier` | warning | 38% (5/13) | 83% (5/6) | 5 of 7 | P ≥ 0.80 | **missed** |
| `description_hard_to_read` | warning | 80% (4/5) | 80% (4/5) | 1 of 3 | P ≥ 0.80 | met |

**Rules, per issue type**

| Issue type | Precision | Recall |
|---|---|---|
| `missing_required_field` | 100% (9/9) | 100% (9/9) |
| `duplicate_item` | 100% (4/4) | 100% (4/4) |
| `uom_mismatch` | 100% (6/6) | 86% (6/7) |
| `unspsc_not_accepted` | 100% (21/21) | 100% (21/21) |
| `price_outlier` | 38% (5/13) | 83% (5/6) |
| `description_quality` | 80% (4/5) | 80% (4/5) |

**UNSPSC suggestions**

21 items need a code: 13 have a fitting code on the accepted list, 8 have none.

| Measure | Result |
|---|---|
| Top-1 accuracy, 8-digit commodity (items with a fitting code) | 69% (9/13) |
| Top-1 accuracy, 6-digit class (items with a fitting code) | 69% (9/13) |
| Said "no match" although a code fits | 31% (4/13) |
| Gave a wrong code | 0% (0/13) |
| Correct "no match" (items where no code fits) | 75% (6/8) |
| Gave a code although none fits | 25% (2/8) |
| Overall correct (right code or right "no match") | 71% (15/21) |
| Not asked (no rule flagged the code) or invalid answer | 0 not asked, 0 invalid |

By confidence (the baseline's confidence is a keyword match score, not a probability):

| Confidence | Answers | Correct |
|---|---|---|
| 0.00-0.49 | 10 | 60% (6/10) |
| 0.50-0.79 | 10 | 80% (8/10) |
| 0.80-1.00 | 1 | 100% (1/1) |

### Every failure on the test set

Each row is a real miss or false flag from the run above, not a selection.

| Item | Rule | Failure | Description | Label note |
|---|---|---|---|---|
| A-PCK-04 | `uom_pack_conflict` | missed | Markers, set of 4, assorted | a set of 4 listed as EA; should be ST |
| B-SAF-04 | `price_outlier` | missed | Hi-vis vest, orange, reflective | typo: should be 8.90; fewer than 5 comparable items |
| A-CMP-05 | `price_outlier` | false flag (a planted near miss) | Mobile workstation laptop, 16 inch, 64 GB RAM | workstation, correctly priced |
| A-DSP-06 | `price_outlier` | false flag (a planted near miss) | Curved ultrawide monitor, 34 inch, WQHD | large monitor, correctly priced |
| A-PCK-01 | `price_outlier` | false flag | Ballpoint pens, black, pack of 12 | a pack of 12 listed as EA; the price fits the pack, so the UOM is what's wrong |
| A-PER-07 | `price_outlier` | false flag (a planted near miss) | Document scanner, duplex, 30 pages per minute | a scanner shares a class with mice; correctly priced |
| B-CLN-03 | `price_outlier` | false flag | Disinfectant cleaner, hospital grade, 32 oz |  |
| B-CLN-05 | `price_outlier` | false flag | Heavy duty degreaser, 32 oz |  |
| B-DSK-07 | `price_outlier` | false flag (a planted near miss) | Electric pencil sharpener, auto stop | electric model, correctly priced |
| B-PEN-11 | `price_outlier` | false flag (a planted near miss) | Refillable fountain-style rollerball, lacquered barrel | expensive, but the price is right for this pen |
| B-TXT-05 | `description_hard_to_read` | missed | Mon 27in QHD HAS | abbreviations, but in mixed case |
| B-TXT-06 | `description_hard_to_read` | false flag (a planted near miss) | Highlighter, yellow | short but clear |
| B-UNS-04 | UNSPSC suggestion | no match wrong: no code, truth 44121704 | Biro, blue, medium nib, pack of 10 | |
| B-UNS-05 | UNSPSC suggestion | no match wrong: no code, truth 43222640 | Wireless AP, dual band, wall plate | |
| B-UNS-08 | UNSPSC suggestion | no match wrong: no code, truth 27111700 | Adjustable spanner, 10 inch | |
| B-UNS-09 | UNSPSC suggestion | no match wrong: no code, truth 47131829 | Washroom bowl gel cleaner, 750 ml | |
| B-UNS-15 | UNSPSC suggestion | code when none: 43211706, truth none | Keyboard tray, under-desk, sliding | |
| B-UNS-16 | UNSPSC suggestion | code when none: 43211503, truth none | Laptop stand, aluminium, adjustable | |
| B-VWC-01 | (no rule) | not caught: valid but wrong code 44121716, truth 44121704 | Ballpoint pen, black ink, fine point | coded as a highlighter: on the accepted list, but wrong |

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

## Tuning log

Every change below came from a failure on the **tuning set**. The test set was not run until all of them were made. The same person wrote the test set and did the tuning, so the held-out set is not blind: it was written before tuning, but its wording was known while tuning. To limit that, no word or phrase that appears only in the test set was added.

| Change | Tuning-set failure behind it | Effect on the tuning set |
|---|---|---|
| `description_hard_to_read`: flag descriptions of fewer than **3** words (was 4) | All 3 false flags were clear 3-word descriptions: "Stapler, 20 sheets", "USB wired mouse", "Highlighters, assorted, 6/PK" | false flags 3 → 0 |
| `description_hard_to_read`: a mixed- or lower-case word of 3+ letters with no vowel counts as an abbreviation, except units such as `gsm`, `dpi`, `mm` | "Ntbk 15.6in i5 8GB 256SSD" was missed | found. "Degr. conc. 1qt" is still missed: it was only caught before by the word count |
| `uom_pack_conflict`: "dozen" is a pack quantity | "Wooden pencils, HB, dozen" sold as EA was missed | recall 3/4 → 4/4 |
| Baseline `keyword-baseline-v2`: new keywords "pointing device", "screen", "touch screen", "laser (printer) cartridge", "stick pen", "surface spray", "surface cleaner", "LED tube" | 6 items got "no match" although a code fits | 6 → 0 |
| Baseline `keyword-baseline-v2`: "mouse pad", "mouse mat", "monitor arm", "monitor mount", "desk lamp", "floor lamp" are removed before matching | 3 accessories and fixtures got the code of the product they go with | 3 → 0 |

Tried and not kept: five variants of `price_outlier` (log-scale prices, thresholds from 2.5 to 3.5, ratio limits from 2x to 4x, commodity-level peers before class-level ones). None reached the 0.80 precision target on the tuning set, and most lost a planted error. The false flags are real premium items (a 100-sheet stapler, an executive pen, a scanner among mice) that price alone can't tell apart from a typo in a small, mixed peer group. The rule is unchanged, and it is a dismissible warning for this reason.

The tuning-set scores after these changes are close to perfect because they were fitted to it. Use the test set's numbers.

## Limits of this eval

- Synthetic and small: 237 items, written by the same person who wrote the rules. Real catalogs will have problems nobody thought to plant.
- The error rules score 100% because the planted errors are clear-cut (a blank price, an 8-digit code that isn't on the list) and there are only 2 to 14 of each. That shows the rules do what they say, not that they would find every real problem.
- The test set is held out but not blind: it was written before tuning, by the person who then tuned. No word that appears only in the test set was added while tuning (see the tuning log).
- Labels were written before the rules were run on the set, but by someone who knew the rules. The hardest cases ("Ntbk 15.6in i5", a set of 4 sold as EA) were included because we expected misses.
- Description rewrites are not scored yet (planned): they need a human or model judge.
- Only UNSPSC suggestions were sent to the LLM; its rule results are the rules', not the model's.
- The keyword baseline is a floor for comparison, not a product answer.
