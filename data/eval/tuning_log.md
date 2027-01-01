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
