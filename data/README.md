# Data

Everything here is **synthetic**. The supplier (Meridian Workplace Supply), the manufacturers and the part numbers are invented for the demo; any resemblance to real companies or products is unintended.

`sample_catalog.csv` is a 55-row demo catalog in the BuyReady template format: office supplies, IT and MRO from one fictional distributor, priced in USD. It is for trying the app and for screenshots. It is **not** the eval set (planned, F7), and it is not used to tune any rule.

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
