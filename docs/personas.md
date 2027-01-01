# Personas

*These are proto-personas: assumptions based on public product documentation and on how procurement catalogs work, not on interviews. Each one lists what must be validated. As usability sessions happen, findings will be recorded in [usability-tests.md](usability-tests.md) and these personas will be updated.*

---

## Sam: supplier catalog manager

**Context.** Works at a mid-sized distributor of office supplies, IT accessories and MRO items. Maintains one master product file and produces customer-specific catalogs for several buying organizations, each on a different procurement platform with its own template and validation rules.

**Goals**
- Get the catalog accepted on the first or second attempt.
- Keep prices and availability correct so orders aren't disputed.
- Have products show up when the customer's employees search.

**Pains**
- Error reports say *what* is wrong, with field and line, but working out the *fix* is manual: looking up a UNSPSC code the customer accepts, or finding which unit of measure they have set up.
- A catalog can pass the network's checks and then fail a customer's stricter rules, so problems come back after Sam thought the catalog was done.
- Each correction means editing the source file and uploading a new version, without an easy view of what the new version fixed or broke.
- Internal descriptions are full of abbreviations (`PEN BALLPT BLK MED 12/PK`). They pass validation and make sense in the warehouse, but buyers don't search for them.

**Job to be done.** *When I prepare a catalog for a customer, I want each problem to come with a fix I can check, and each re-upload to show what changed, so I can get to an accepted catalog and move on.*

**What BuyReady gives Sam.** Every issue with a severity and a reason, checked against the buyer's accepted code and UOM lists; UNSPSC and description suggestions to accept or reject; quality flags (readability, implausible prices) beyond validity; a version history showing issues resolved, remaining and new; a buy-ready rate that says when the catalog is good enough.

**Success looks like.** Less time and fewer upload rounds to reach a high buy-ready rate, before the customer sees the catalog.

**To validate.** How many customers and formats a typical catalog manager handles; whether suppliers or buyers own UNSPSC fixes in practice; whether an AI suggestion is trusted more when the rationale is visible; whether re-uploading is acceptable or inline editing is needed early.

---

## Riya: employee buyer

**Context.** A project coordinator who buys a few times a month: toner, a replacement monitor, safety gloves for a site visit. Not a procurement specialist and doesn't want to become one.

**Goals**
- Find the right item in a couple of searches.
- Know before submitting whether a request will need approval and how long that might take.
- Not get a message from procurement afterwards saying the purchase broke a rule.

**Pains**
- Search returns many near-identical items with cryptic names.
- Doesn't know which supplier is preferred or contracted, or why it matters.
- Finds out about approval rules only after submitting.

**Job to be done.** *When I need something for work, I want to find an approved option quickly and know it's fine to buy, so I can get back to my real job.*

**What BuyReady gives Riya.** Search that shows only buy-ready items with clear descriptions; contracted and preferred items first with badges; an upfront message when a request will route to approval.

**Success looks like.** Finds an item in one or two searches; chooses a preferred item without being forced to; no surprises after submitting.

**To validate.** Whether badges change choices or go unnoticed; whether hiding items that aren't buy-ready frustrates buyers who know an item exists; what wording makes the approval message clear.

---

## Dana: procurement policy owner

**Context.** Category manager for indirect spend (office, IT peripherals, MRO). Negotiates contracts, names preferred suppliers and owns the buying policies. Reports on compliant spend to the head of procurement.

**Goals**
- Steer spend to contracted and preferred suppliers.
- Keep approval rules simple enough that people follow them.
- Show leadership that the catalog and the controls work, with numbers that hold up.

**Pains**
- Policies keyed on categories fail silently when items are misclassified.
- Reviewing catalog changes is manual and hard to prioritise.
- AI features are pitched with big claims that are hard to verify, and a wrong auto-classification can route spend to the wrong place.

**Job to be done.** *When I set buying policy for a category, I want to trust that the catalog behind it is classified and described correctly, so that the policy actually steers spend.*

**What BuyReady gives Dana.** Preferred-supplier and threshold rules per UNSPSC class; a review queue of AI suggestions with confidence and rationale, where nothing applies without approval; a metrics page with the buy-ready rate, acceptance rate and false-flag guardrails, plus eval results showing how accurate the rules and suggestions are.

**Success looks like.** Buy-ready rate rising; preferred or contracted selection rate rising; false-flag rate staying low.

**To validate.** Whether policy owners or a central catalog team do the review in practice; whether class-level (6-digit) policy is granular enough; which metrics a head of procurement actually asks for.
