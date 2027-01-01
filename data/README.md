# Data

Everything here is **synthetic**. The suppliers (Meridian Workplace Supply, Harborline Office & Tech, Summit Facility Supply), the manufacturers and the part numbers are invented for the demo; any resemblance to real companies or products is unintended.

The metrics page recognises these files by their content hash and labels its data **"Demo data, not real usage"** whenever one of them has been uploaded.

`sample_catalog.csv` is a 55-row demo catalog in the BuyReady template format: office supplies, IT and MRO from one fictional distributor, priced in USD. It is for trying the app and for screenshots. It is **not** the eval set, which is separate (237 invented items in [`eval/`](eval/README.md)), and it is not used to tune any rule.

Planted problems, so the demo exercises every rule:

| Rule | Rows |
|---|---|
| `unspsc_not_on_list` | MWS-1022, MWS-2003, MWS-3011, MWS-3015 |
| `unspsc_missing`, `unspsc_malformed` | MWS-2008, MWS-2010 |
| `required_blank` (price) | MWS-2014 |
| `uom_not_accepted` (`EACH`) | MWS-2013 |
| `duplicate_key` | second MWS-1001 |
| `duplicate_manufacturer_part` | MWS-3014 |
| `uom_pack_conflict` | MWS-1010, MWS-3005 |
| `price_outlier` | MWS-1007 (likely priced per box), MWS-1010 |
| `description_hard_to_read` | MWS-1009, MWS-1021, MWS-2012, MWS-3015 |

The other rows are clean.

## Two more catalogs for guided buying

`sample_catalog_harborline.csv` (24 rows, supplier `HOT`) and `sample_catalog_summit.csv` (21 rows, supplier `SFS`) overlap with Meridian on pens, copy paper, toner, mice and monitors, so one search shows contracted, preferred and other results side by side. All three catalogs are in USD.

| Catalog | Contracted rows | Not contracted |
|---|---|---|
| Meridian (`MWS`) | most rows (CT-2027-OFF, CT-2027-IT, CT-2027-MRO) | MWS-1015 to MWS-1022 |
| Harborline (`HOT`) | HOT-P106, HOT-P107 (paper), HOT-T200 (toner), HOT-T203, HOT-T204 (monitors) | the rest, including pens and the wireless mouse |
| Summit (`SFS`) | SFS-101, SFS-103, SFS-104, SFS-106, SFS-107 (cleaning and MRO) | the rest, including the overlapping pen, paper and mouse (SFS-116 to SFS-118) |

No preferred supplier is set by the data: the policy owner sets them in the app. The demo in the README sets Harborline for class 432117 (mice and keyboards) and Summit for class 441217 (pens).

Planted problems:

| Rule | Rows |
|---|---|
| `unspsc_not_on_list` | HOT-P112, SFS-119, SFS-120 |
| `required_blank` (price) | HOT-T210 |
| `uom_not_accepted` (`EACH`) | SFS-120 |
| `description_hard_to_read` | SFS-119 |
