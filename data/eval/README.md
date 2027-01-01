# Eval set (PRD F7)

**Synthetic data.** 237 invented items from three fictional suppliers (Quillstone Office Supply, Northvale Technology, Brightkeel Industrial) with invented manufacturers and part numbers. None of it comes from a real catalog, and none of it overlaps with the demo catalogs in `data/`.

| File | What it is |
|---|---|
| [`build_eval_set.py`](build_eval_set.py) | The source: every item and its labels, written by hand, and the split |
| `tuning.csv` | 118 items. Rules and the baseline may be tuned on this set only |
| `test.csv` | 119 items. Held out: run once, at the end, after tuning |
| `labels.csv` | The labels for both sets, keyed by `eval_id` |

`tuning.csv` and `test.csv` are normal BuyReady catalogs with one extra column, `eval_id`, which the app ignores. Regenerate them with `python data/eval/build_eval_set.py`.

## How the labels were written

The labels say what *should* be flagged, by the definitions below. They were written with each item, before any rule or provider was run on the set, and nothing in `build_eval_set.py` runs BuyReady's code. Where a rule can't see a problem (for example, too few comparable items for the price check), the label still marks the problem: that is a recall failure, not a label change.

| Field | Meaning |
|---|---|
| `true_unspsc` | The right code from the buyer's accepted list, or `none` when no code on the list fits |
| `expected_rules` | Rule codes that should fire on this row |
| `near_miss_for` | Rules this row is a deliberate trap for: they must not fire. Every rule not in `expected_rules` must not fire either; this column only marks the traps |

| Rule | Label it when |
|---|---|
| `required_blank` | A required field is blank |
| `price_not_positive` | A price is given but isn't a positive plain number (`0.00`, `-2.50`, `3,80`, `$1.20`, `N/A`) |
| `currency_malformed` | The currency isn't a three-letter code. Case doesn't matter: `usd` is fine |
| `duplicate_key` | The later of two rows with the same supplier and the same part ID |
| `duplicate_manufacturer_part` | The later of two rows from the **same** supplier with the same manufacturer and manufacturer part, under different part IDs |
| `uom_not_accepted` | The unit of measure isn't on the accepted list. Case doesn't matter |
| `uom_pack_conflict` | The unit doesn't match the quantity the description states: a pack, box, set or dozen listed as EA, or "each" under a pack unit |
| `unspsc_missing`, `unspsc_malformed`, `unspsc_not_on_list` | The code is blank, isn't 8 digits, or isn't on the accepted list |
| `price_outlier` | The price is **wrong** for the item as described and its unit: a typo, a decimal slip, or a pack or case price on a single-unit line. Not labelled when the price is right but unusual (a heavy-duty stapler, a workstation laptop), and not labelled when the description states the pack and only the unit is wrong: then the fix is the unit |
| `description_hard_to_read` | A buyer would struggle to read it: all capitals, or cryptic abbreviations. Not labelled for a short description that is clear ("Stapler, 20 sheets") |

## What the set covers

- Every rule, in both sets, with near misses that must not fire: correct prices that are unusual, pack prices under pack units, lower-case units and currencies, one part ID used by two suppliers, one manufacturer part sold by two suppliers, the same part number from two manufacturers, sizes that look like pack quantities ("12 inch"), and short but clear descriptions.
- Problems the rules may not catch: a set or a dozen sold as EA, mixed-case abbreviations ("Ntbk 15.6in i5"), wrong prices in peer groups smaller than 5, and a valid code that is wrong for the item (no rule checks this yet).
- 41 items that need a UNSPSC suggestion, 16 of them with no fitting code. Many describe the product without the obvious keyword ("cordless optical pointing device", "biro", "spanner"), and some contain a keyword for the wrong product ("mouse pad", "monitor arm", "keyboard tray", "desk lamp").

## The split

Every scenario was written twice, as variant A and variant B, with different wording and prices. A seeded coin flip per block (`SEED` in the script) sends one variant to the tuning set and the other to the test set, so both sets cover the same ground without sharing items. Price peer groups and duplicate pairs stay inside one set; the manufacturer-part duplicates follow the block whose parts they repeat.
