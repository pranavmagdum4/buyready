# Screenshots

All from real runs of the app on the synthetic catalogs in [`data/`](../data/). All but one use the offline baseline provider; the live Haiku screenshot is labelled as such.

**Metrics.** Each metric with its definition, numerator, denominator, window and source, and AI spend with the budget left. The page is labelled **Demo data, not real usage** because the catalogs are the bundled samples and the events are the developer's own clicks. The two eval-based metrics carry a **Synthetic eval set** badge: they come from the held-out eval run, not from these clicks. UNSPSC suggestion accuracy shows the baseline and Claude Haiku 5.5 side by side. AI spend shows the 26 paid calls recorded so far (the smoke test and the Haiku eval run, $0.006101), imported into this demo database from the main one.

![Metrics](screenshots/metrics.png)

**Review queue.** Original, current and suggested values with a word diff, the confidence labelled by kind (the baseline's is a *match score*, not a probability), the rationale and the provenance. No-match answers are shown as such, without a score.

![Review queue](screenshots/review-queue.png)

**Upload and issues** after accepting four suggestions, downloading the corrected CSV, fixing two more rows and re-uploading it as version 2.

![Upload and issues](screenshots/upload-issues.png)

**Paid-run confirmation.** What a paid provider asks before running: the item count, the model, the estimated maximum cost and the budget left. This screenshot used the real Claude provider code with an offline stub client, so the estimate is the one the app would confirm, but no API call was made.

![Paid-run confirmation](screenshots/paid-run-confirm.png)

**Live Claude Haiku 5.5 suggestions** from the one [smoke test](live-smoke-test.md) on 5 named items: 4 suggestions and 1 correct no-match, all left for review. A smoke test, not an accuracy result.

![Review queue with live Haiku suggestions](screenshots/review-queue-haiku-live.png)

[Policies](screenshots/policies.png): preferred suppliers and thresholds, editable only as the policy owner.

Roles are **simulated**: the selector in the header sets the role sent with each request. There is no login.

The search screenshot is in the [README](../README.md).
