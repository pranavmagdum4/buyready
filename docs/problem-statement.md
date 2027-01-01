# Problem statement

*Last updated 2027-01-01. Evidence here comes from public vendor documentation and public supplier guides. It contains no survey or usage data: BuyReady has not been tested with users yet. Findings from real sessions will go in [usability-tests.md](usability-tests.md).*

## The problem in one sentence

Procurement suites are good at telling a supplier that catalog data is *invalid*, but they leave the *fix* to the supplier, and they check whether values are allowed rather than whether they are *good enough for a buyer to find and trust*.

## Who has the problem

- **Supplier catalog managers** prepare and upload catalogs for each buying customer. Each customer can set its own validation rules, stricter than the network's.
- **Employee buyers** search the catalog. When items are poorly described or misclassified, they can't find them, pick the wrong one or buy off-catalog.
- **Procurement policy owners** set rules by category (preferred suppliers, approval thresholds). A policy keyed on a category code is only as good as the codes on the items.

## What the public documentation shows

**Validation is mature.**
1. SAP Ariba runs two kinds of checks: *syntactic* (required fields, number formats, price fields, parametric data) and *semantic* (currency, unit of measure, commodity codes, supplier ID). Buyers can edit global validation rules or create rules for a single supplier, and suppliers can view or download a customer's rules before publishing ([SAP Learning: Setting up catalog validation](https://learning.sap.com/courses/loading-catalogs/setting-up-catalog-validation_eb484659-d3ea-4c76-891a-93dda33f4997)).
2. SAP Business Network lists validation errors with a **description, field and line number for each error**. Its example shows several duplicate-key errors on different lines at once ([City of Edmonton supplier guide: SAP Ariba, Creating and Publishing Static Catalogs](https://edmonton.ca/sites/default/files/public-files/assets/SAPAribaCreatingandPublishingStaticCatalogs.pdf)).
3. Validation runs in two stages. The network checks for errors, zero prices and, at a high level, UNSPSC codes and units of measure. Customer-specific rules for UNSPSC, UOM and zero prices "can be more detailed and much more strict", so a catalog can pass the network and then fail the customer's rules (same guide).
4. Coupa requires units of measure to be set up in the customer's Coupa already, or items can't be saved or loaded ([Coupa: Create or edit catalog items](https://docs.coupa.com/en/supplier-documentation/coupa-for-suppliers/the-coupa-supplier-portal-or-csp/features-and-processes-in-the-coupa-supplier-portal/catalogs/create-or-edit-catalog-items)).

**The fix is left to the supplier.**

5. The guide's instruction for correcting errors is to "go back to the original Excel Catalog file, make the corrections, then update the Catalog file, and upload the new version to replace the existing Catalog" (City of Edmonton guide, above).
6. For an unknown UNSPSC code, SAP's support article says the code isn't valid for the customer's UNSPSC version; the supplier should update the codes to that version and look up valid values on the UNSPSC website ([SAP support 134111](https://support.ariba.com/item/view/134111_en)).

**Validity isn't quality.**

7. A description can pass validation and still be hard to find. Coupa's help says the item name has the biggest influence on search relevance ([Coupa: Hosted catalogs](https://supplier.coupa.com/help/hosted-catalogs)), and the City of Edmonton guide asks suppliers to "be descriptive in the Description field", because all the words are indexed.
8. A price can be a valid positive number and still be implausible, for example a per-box price entered against an each-priced item. Among the pages reviewed, zero-price checks are documented (point 3) and Coupa shows buyers price increases and decreases between catalog versions ([Coupa Compass: Create or edit a catalog](https://compass.coupa.com/en-us/products/product-documentation/supplier-resources/for-suppliers/coupa-supplier-portal/set-up-the-csp/catalogs/create-or-edit-a-catalog)). None of them describes comparing a price against similar items in the same catalog.
9. Vendors say guided buying depends on catalog quality. Zycus states that guided buying depends on good catalog content ([Zycus: What is guided buying](https://zycus.com/glossary/what-is-guided-buying-in-procurement)). All three vendors market AI classification or AI-guided buying, but the pages reviewed don't publish accuracy figures (see [competitive-review.md](competitive-review.md)).

## Why it matters

When catalog data is wrong or merely poor, every downstream control weakens:
- Category-based policy routes the item wrongly or not at all.
- Search ranking can't favour a preferred item that it can't match.
- Buyers who can't find an item raise a free-text request or buy outside the system, which is the spend guided buying exists to prevent.

## The opportunity

Go from **"here is the error"** to **"here is a proposed fix, reviewed by a human, with measured accuracy"**:
- Propose a fix wherever possible (a UNSPSC code from the buyer's accepted list, a cleaner description), with a confidence and a rationale.
- Keep every decision with a human and every rule deterministic.
- Check **quality** (readability, price outliers within comparable items) as well as **validity**.
- Publish the accuracy of the rules and the suggestions, measured on a labelled eval set.
- Connect the cleaned catalog to guided buying, so the benefit shows up where buyers search.

## Hypotheses to test

These are assumptions, not findings. Each one gets tested in usability sessions or through the evals.

| # | Hypothesis | How we'll test it |
|---|---|---|
| H1 | Proposed fixes with a rationale cut the time to bring a catalog to buy-ready, compared with an error list alone | Usability task: fix a planted catalog with suggestions shown, and a matched one with suggestions hidden; compare time, upload rounds and residual errors |
| H2 | Reviewers will accept most high-confidence UNSPSC suggestions, and rejections will cluster in ambiguous categories | Suggestion acceptance rate by confidence bucket and category |
| H3 | Deterministic rules can reach ≥ 0.95 precision on blocking issues, so they don't train suppliers to ignore flags | Eval set: precision per issue type |
| H4 | Ranking contracted and preferred items first raises the share of preferred or contracted selections without raising zero-result or abandoned searches | Selection rates and zero-result search rate, in sessions |
| H5 | Quality checks find problems that validity checks pass | Eval set: planted quality problems in rows that pass every validity rule; recall of the quality rules on them |

## Out of scope for this problem

Punchout catalogs, invoice matching, contract authoring and supplier onboarding are real procurement problems, but BuyReady doesn't address them. See the PRD's out-of-scope list.
