# Live smoke test: Claude Haiku 5.5 on 5 items

**This is a smoke test, not an accuracy result.** It checks that the Claude provider works end to end against the live API (request shape, structured output, usage and cost recording, validation, the review queue) on 5 hand-picked items. Five items say nothing about how often the model is right; accuracy comes from the eval script ([evals.md](evals.md)).

| | |
|---|---|
| Date | 2027-01-01 |
| Model | `claude-haiku-5-5` (the model that answered, as reported by the API), effort `low`, no fallbacks, `max_retries=0`, `max_tokens` 1,000 |
| Data | 5 named lines of the synthetic [`data/sample_catalog.csv`](../data/sample_catalog.csv), chosen before the run |
| Calls | Exactly 5 requests, no retries, no errors |
| Estimated maximum before the run | $0.003319 |
| Actual cost (from reported usage) | **$0.000977** in total, carried into the main database's budget |
| Decisions | None. All suggestions were left pending for a human to review |

| Item | Type | Supplier's value | Suggestion | Confidence (model-reported) | Rationale (model's words) | Validation in code | Tokens in / out | Cost |
|---|---|---|---|---:|---|---|---:|---:|
| 23 · MWS-1022 | unspsc | 44111500 | No match | 0.85 | A mesh desk organizer is office desk accessory equipment, and none of the accepted codes cover desk organizers or desktop storage; the current code 44111500 is not in the accepted list. | Passed (no match is valid) | 2,000 / 85 | $0.000243 |
| 29 · MWS-2003 | unspsc | 43211900 | `43211902` Liquid crystal display LCD panels or monitors | 0.93 | The item is a 24-inch LCD monitor with HDMI input, which matches 'Liquid crystal display LCD panels or monitors' (43211902). The supplier's current code 43211900 is not in the accepted list and is not used. | Passed (pending review) | 2,011 / 101 | $0.000252 |
| 36 · MWS-2010 | unspsc | 4322264 | `43222640` Wireless access point | 0.96 | The item is a dual band wireless access point, which matches the accepted code 43222640 for Wireless access point. The supplier's current code 4322264 is a truncated form of that same class. | Passed (pending review) | 1,996 / 85 | $0.000243 |
| 10 · MWS-1009 | description | PEN BALLPT BLK MED 12/PK | “Ballpoint pen, black, medium point, pack of 12” | 0.90 | Expanded abbreviations (PEN, BALLPT, BLK, MED) and spelled out the 12/PK pack notation without adding any new facts; the manufacturer and part number are omitted from the description, which is not a fact change. | Passed (pending review) | 692 / 120 | $0.000130 |
| 38 · MWS-2012 | description | USB HEADSET MIC W/ NOISE CANCEL | “USB headset with microphone and noise cancelling” | 0.90 | Expanded abbreviations (W/ to with, and reordered to put product type first) while keeping all facts from the original and adding nothing new. | Passed (pending review) | 694 / 84 | $0.000112 |

Per-call costs are rounded up to six decimal places, so they add up to slightly more than the exact total.

What it shows: the structured-output request is accepted by the API; a no-match answer came back for the desk organizer, where no code on the accepted list fits; both descriptions passed the preservation check (every quantity kept). What it doesn't show: whether these answers are typical. The confidence values are self-reported and uncalibrated.

![Review queue with the live Haiku suggestions](screenshots/review-queue-haiku-live.png)
