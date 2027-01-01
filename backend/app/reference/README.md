# Reference lists: the buyer's accepted codes

These files stand in for one buying organization's configuration. In the MVP they are edited here, not in the UI.

## `accepted_unspsc.csv`

The UNSPSC codes this buyer accepts: a small, curated subset covering office supplies, IT hardware and MRO. A real UNSPSC code that is not in this file is **not invalid**. It is "not in this buyer's accepted list", which is still an error for this buyer.

Every code and title was checked against the public UNSPSC lookup of the Alberta Purchasing Connection (`https://purchasing.alberta.ca/api/lookup/unspsc-codes/prefix-search?prefix=<digits>`) on 2027-01-01. Some MRO entries are class-level codes (ending in `00`) because that lookup lists no commodity codes under those classes. For the full code set and its terms of use, see [unspsc.org](https://www.unspsc.org).

## `accepted_uom.csv`

The units of measure this buyer has set up, using two-letter codes common in procurement catalogs. `is_pack = yes` marks units that contain several items. The `uom_pack_conflict` rule uses this to warn when an item priced per pack is described as "each", or the reverse.
