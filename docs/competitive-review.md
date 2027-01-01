# Competitive review: catalog and guided buying

*Compiled 2027-01-01 from **public documentation, public supplier guides and marketing pages only**; no hands-on use of any product. Marketing pages describe what vendors claim, not verified behaviour, and they are marked "vendor claim" below. Features change often; check the linked sources before relying on any row.*

## Scope

Three source-to-pay suites, compared on what BuyReady touches:
1. How a supplier catalog gets in (formats, validation, errors)
2. Classification (UNSPSC) handling and AI assistance
3. Catalog approval by the buying organization
4. Guided buying: policy guidance, preferred suppliers, approvals and search ranking

## Comparison

| Capability | SAP Ariba | Coupa | Zycus |
|---|---|---|---|
| **Catalog formats** | CIF, cXML and BMEcat; the CIF header declares the commodity code format, for example `CODEFORMAT: UNSPSC` [A5] | CSV template with bulk loader in the Coupa Supplier Portal [C3] | Hosted, punchout and internal catalogs shown in one search (vendor claim) [Z2] |
| **Validation rules** | Syntactic checks (required fields, number formats, price fields, parametric data) and semantic checks (currency, UOM, commodity codes, supplier ID). Buyers edit global rules or create supplier-specific ones, and suppliers can view or download a customer's rules before publishing [A11]. Two stages: network validation (errors, zero prices, high-level UNSPSC and UOM checks), then customer-specific rules that may be much stricter [A10] | UOMs must already be set up in the customer's instance [C3] | Policy enforcement shows each buyer only approved catalogs (vendor claim) [Z2] |
| **Error reporting** | Errors listed with **description, field and line number for each error**, several at once [A10]. Support articles list the upload errors a supplier may hit [A7]; Spot Buy content offers a downloadable error report [A9] | A "Verify Data" screen shows changes, highlighted, before finishing the upload [C3][C6] | Catalog lifecycle with approvals, versioning and a change summary (vendor claim) [Z3] |
| **Correcting errors** | Edit the original file and upload a new version to replace the existing catalog; the error screen also offers to edit an item from the error list [A10] | Edit items one by one or bulk-reload a corrected CSV [C3] | Not detailed in the public pages reviewed |
| **UNSPSC handling** | Each item must have at least one commodity code, with no punctuation [A4]. Unknown codes fail with "Classification code UNSPSC xxxxxxxx is not known", and the fix is to look up valid values [A6] | UNSPSC per item; if no item-level code is available, use a Segment or Family code, and with the customer's agreement one Segment for the whole catalog [C3] | "Auto-classify catalog and punch-out items with the power of AI" (vendor claim) [Z3]; "AI classification" across the catalog lifecycle (vendor claim) [Z1] |
| **Unit of measure** | UOM is a CIF body field [A4] | UOMs must already be set up in the customer's Coupa, otherwise items can't be saved or loaded; ISO preferred [C3][C6] | Not detailed in the public pages reviewed |
| **Buyer approval of catalog** | Not detailed in the pages reviewed | Each catalog must be approved by the customer; the customer sees a summary of price increases, decreases, new and deactivated items [C4] | Catalog approvals and change summaries (vendor claim) [Z3] |
| **Item identity / duplicates** | Unique ID from Supplier ID, Supplier Part ID and optional Auxiliary ID [A4] | Item uniqueness is Supplier + Supplier Part Num + Contract [C5] | Not detailed in the public pages reviewed |
| **Policy guidance while buying** | Real-time guidance: users learn while shopping when a purchasing or budget policy is violated [A1]. Admins configure validation policies and approval processes [A3] | Guided buying "ensures users choose contract-approved goods"; policy enforced through procure-to-pay (vendor claim) [C1] | Policy, budget and contract checks at every step; approver and spend threshold shown before submitting (vendor claim) [Z1] |
| **Preferred suppliers** | Steer users to preferred suppliers [A1]; guided buying can recommend preferred suppliers for non-catalog requests when integrated with SAP Ariba Sourcing [A2] | "Steers users to preferred suppliers and contracted items" [C1]; a `Preferred` flag on supplier items in item import [C5] | Steers users to preferred suppliers and contracts (vendor claim) [Z4] |
| **Search ranking** | Relevance ranking uses several factors, including free-text relevance [A4] | Predetermined, pre-negotiated, curated catalog items appear at the top, followed by Amazon Business content [C2] | Cross-catalog search through Merlin Intake and MS Teams (vendor claim) [Z2] |
| **Approvals by value** | Approval processes are a prerequisite configured before guided buying [A3] | Not detailed in the pages reviewed | Approvals follow value, category and risk; low-value catalog items can pass straight through [Z4] |
| **AI in buying** | Joule, SAP's generative AI copilot, can reach guided buying scenarios and search [A2] | "AI-powered guided buying" (vendor claim) [C1] | Plain-language intake (Merlin Intake) routes a need to catalog, quote or sourcing (vendor claim) [Z1][Z4] |

## What this means for BuyReady

**Where the suites are strong.** All three cover the full buying flow, approvals and supplier networks at a depth BuyReady won't try to match. Preferred-supplier steering and contracted-first search are already standard. For BuyReady they are the baseline, not the differentiator.

**Validation is not the gap.** SAP Ariba's catalog validation is mature. It has syntactic and semantic rules that buyers configure per supplier [A11], error lists with field and line numbers [A10], and a second, stricter stage of customer-specific rules [A10]. BuyReady should not claim to find errors that these suites miss, and its rules deliberately mirror the same kinds of check.

**The gap BuyReady targets: from "here is the error" to "here is a proposed fix".** In the pages reviewed, the fix is left to the supplier. The documented path is to edit the source file and upload a new version [A10], and for an unknown UNSPSC code, to look up valid values on the UNSPSC website [A6]. Zycus markets AI auto-classification [Z3], but the public pages don't say whether a human reviews the result, how confident the model is, or how accurate it has been.

**A second gap: validity is not quality.** The documented checks ask whether a value is allowed: present, well-formed, on an accepted list, non-zero. None of the pages reviewed describes checking whether a description is readable enough to be found, or whether a price is plausible compared with similar items in the same catalog. Coupa does show buyers price changes between catalog versions [C4], which is a different check.

BuyReady's position:
1. **Proposed fixes, reviewed by a human**: a UNSPSC code from the buyer's accepted list or a cleaner description, each with a confidence and a rationale. Nothing applies without an accept.
2. **Measured accuracy**: precision, recall and suggestion accuracy from a labelled eval set, published in the repo.
3. **Quality as well as validity**: readability checks, and price outliers computed within the same UNSPSC class, UOM and currency.
4. **A visible fix loop**: each re-upload shows the issues resolved, remaining and new, matching the "upload a new version" workflow suppliers already follow [A10].
5. **Catalog quality tied to buying outcomes**: the buy-ready rate (North Star) sits next to the preferred or contracted selection rate on one metrics page.

**What BuyReady should not do.** Compete on breadth (sourcing, invoicing, supplier networks) or on validation coverage, or claim AI accuracy it hasn't measured.

**Relevance to SAP Ariba specifically.** BuyReady's issue types map onto the check categories in SAP's own documentation: required fields and price fields (syntactic), and currency, UOM and commodity codes (semantic) [A11]. Its "buyer's accepted list" mirrors customer-specific validation rules [A10]. A natural next step is CIF import ([roadmap](roadmap.md), Next), so that suggested fixes and quality checks can run on a catalog before it reaches SAP Business Network.

## Sources

**SAP Ariba**
- [A1] SAP, *Guided buying capability*: https://sap.com/products/spend-management/procurement/guided-buying.html
- [A2] SAP Help, *Enabling guided buying*: https://help.sap.com/docs/buying-invoicing/guided-buying-administration/enabling-guided-buying
- [A3] SAP support, *What do I need to have in place to enable guided buying?*: https://support.ariba.com/item/view/189561
- [A4] SAP Help, *Required and optional CIF body row fields*: https://help.sap.com/docs/business-network-for-procurement/customer-catalog-format-reference-62cc65bebb5442f38cd28f6bd92f7f3f/required-and-optional-cif-body-row-fields
- [A5] SAP Help, *CIF header syntax and keys*: https://help.sap.com/docs/buying-invoicing/catalog-format-reference/cif-header-syntax-and-keys-dd91f6e5f0181014ac4fecfc941d39ec
- [A6] SAP support, *"Classification code UNSPSC xxxxxxxx is not known" when publishing catalog*: https://support.ariba.com/item/view/134111_en
- [A7] SAP support, *I received an error when uploading a catalog*: https://support.ariba.com/item/view/KB0397724/markdown
- [A8] SAP Help, *Guided buying parameters*: https://help.sap.com/docs/buying-invoicing/guided-buying-administration/guided-buying-parameters-ef4c199e9e2b401a8211585084d4d916
- [A9] SAP Help, *Content Management for SAP Ariba Spot Buy* (PDF): https://help.sap.com/doc/99055e69a77942a4907481ff1cfc1c7e/2511/en-US/MasterContentManagementAndSupplierPricing.pdf
- [A10] SAP Ariba, *Creating and Publishing Static Catalogs*, supplier guide published by the City of Edmonton (PDF): https://edmonton.ca/sites/default/files/public-files/assets/SAPAribaCreatingandPublishingStaticCatalogs.pdf
- [A11] SAP Learning, *Setting up catalog validation*: https://learning.sap.com/courses/loading-catalogs/setting-up-catalog-validation_eb484659-d3ea-4c76-891a-93dda33f4997

**Coupa**
- [C1] Coupa, *Procurement*: https://coupa.com/products/procure-to-pay/procurement
- [C2] Coupa, *Open Buy with Amazon Business* brochure (PDF): https://get.coupa.com/rs/950-OLU-185/images/AB_CoupaOpenBuyBrochure_FINAL.pdf
- [C3] Coupa docs, *Create or edit catalog items*: https://docs.coupa.com/en/supplier-documentation/coupa-for-suppliers/the-coupa-supplier-portal-or-csp/features-and-processes-in-the-coupa-supplier-portal/catalogs/create-or-edit-catalog-items
- [C4] Coupa Compass, *Create or edit a catalog*: https://compass.coupa.com/en-us/products/product-documentation/supplier-resources/for-suppliers/coupa-supplier-portal/set-up-the-csp/catalogs/create-or-edit-a-catalog
- [C5] Coupa docs, *Item import (flat file)*: https://docs.coupa.com/en/developer-documentation/coupa-core-flat-files-csv/flat-file-csv-import/item-import
- [C6] Coupa supplier help, *Hosted catalogs*: https://supplier.coupa.com/help/hosted-catalogs

**Zycus**
- [Z1] Zycus, *eProcurement software for guided buying*: https://zycus.com/solution/procure-to-pay/e-procurement-software
- [Z2] Zycus, *Procurement catalog management software*: https://zycus.com/solution/procure-to-pay/e-procurement/catalog-management-software
- [Z3] Zycus, *Requisition management software*: https://zycus.com/solution/procure-to-pay/e-procurement/requisition-management-software
- [Z4] Zycus, *What is guided buying in procurement*: https://zycus.com/glossary/what-is-guided-buying-in-procurement
