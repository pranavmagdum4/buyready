# Problem statement

*Last updated 2027-01-01. Evidence here comes from public vendor documentation. It contains no survey or usage data: BuyReady has not been tested with users yet. Findings from real sessions will go in [usability-tests.md](usability-tests.md).*

## The problem in one sentence

Guided buying steers employees to compliant purchases, but it depends on catalog data (categories, units, descriptions, prices) that suppliers send in inconsistent shape, and the tools for fixing that data mostly report failures instead of helping people fix them.

## Who has the problem

- **Supplier catalog managers** prepare and upload catalogs for each buying customer. Each customer's system has its own validation rules, and problems often surface only when a load or publish fails.
- **Employee buyers** search the catalog. When items are poorly described or misclassified they can't find them, or they pick the wrong one, or they buy off-catalog.
- **Procurement policy owners** set rules by category (preferred suppliers, approval thresholds). A policy keyed on a category code is only as good as the codes on the items.

## What the public documentation shows

1. **Classification errors are caught at publish time, one format rule at a time.** SAP Business Network's support article for *"Classification code UNSPSC xxxxxxxx is not known"* explains that a catalog fails validation when its UNSPSC code isn't valid for the customer's UNSPSC version, and the fix is to look up valid values on the UNSPSC website ([SAP support 134111](https://support.ariba.com/item/view/134111_en)). A separate article lists the catalog upload errors a supplier may hit ([SAP KB0397724](https://support.ariba.com/item/view/KB0397724/markdown)).
2. **Category codes are mandatory and strict.** The CIF format requires each item to carry at least one commodity code, with no punctuation ([SAP Help: CIF body row fields](https://help.sap.com/docs/business-network-for-procurement/customer-catalog-format-reference-62cc65bebb5442f38cd28f6bd92f7f3f/required-and-optional-cif-body-row-fields)).
3. **Units of measure must match the buyer's setup.** Coupa's supplier documentation says that units of measure must already be set up in the customer's Coupa instance, or items can't be saved or loaded ([Coupa: Create or edit catalog items](https://docs.coupa.com/en/supplier-documentation/coupa-for-suppliers/the-coupa-supplier-portal-or-csp/features-and-processes-in-the-coupa-supplier-portal/catalogs/create-or-edit-catalog-items)).
4. **Descriptions drive findability.** Coupa's hosted-catalog help says the item name has the biggest influence on search relevance ([Coupa: Hosted catalogs](https://supplier.coupa.com/help/hosted-catalogs)).
5. **Vendors say guided buying depends on catalog quality.** Zycus's guided buying explainer states that guided buying depends on good catalog content ([Zycus: What is guided buying](https://www.zycus.com/glossary/what-is-guided-buying-in-procurement)). All three vendors now market AI classification or AI-guided buying (see [competitive-review.md](competitive-review.md)).

## Why it matters

When catalog data is wrong, every downstream control weakens:
- Category-based policy routes the item wrongly or not at all.
- Search ranking can't favour a preferred item that it can't match.
- Buyers who can't find an item raise a free-text request or buy outside the system, which is the spend guided buying exists to prevent.

## The opportunity

Give suppliers and catalog admins one pass that finds **all** the quality problems in a catalog, explains them and proposes fixes, while keeping every decision with a human and every rule deterministic. Then connect the cleaned catalog directly to guided buying, so the benefit shows up where buyers search.

## Hypotheses to test

These are assumptions, not findings. Each one gets tested in usability sessions or through the evals.

| # | Hypothesis | How we'll test it |
|---|---|---|
| H1 | Seeing all issues at once, by severity, cuts the number of upload attempts needed to reach a clean catalog | Usability task: fix a planted catalog; count attempts and time |
| H2 | Reviewers will accept most high-confidence UNSPSC suggestions, and rejections will cluster in ambiguous categories | Suggestion acceptance rate by confidence bucket and category |
| H3 | Deterministic rules can reach ≥ 0.95 precision on blocking issues, so they don't train suppliers to ignore flags | Eval set: precision per issue type |
| H4 | Ranking contracted and preferred items first raises the share of preferred selections without raising zero-result or abandoned searches | Preferred-item selection rate and zero-result search rate, in sessions |

## Out of scope for this problem

Punchout catalogs, invoice matching, contract authoring and supplier onboarding are real procurement problems, but BuyReady doesn't address them. See the PRD's out-of-scope list.
