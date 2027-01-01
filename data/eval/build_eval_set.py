"""Source of the labelled synthetic eval set (PRD F7), and its tuning / held-out test split.

    python data/eval/build_eval_set.py        # writes tuning.csv, test.csv and labels.csv next to this file

Every label below is written by hand next to its row. Nothing here imports or runs BuyReady's rules or
suggestion providers: the labels say what *should* be flagged, according to the labelling guide in
README.md, and the eval script measures how far the rules and providers agree.

Every scenario is written twice, as variant A and variant B, with different wording and prices. A seeded
coin flip per block sends one variant to the tuning set and the other to the held-out test set, so the two
sets cover the same ground without sharing items, and peer groups and duplicate pairs never straddle them.
All suppliers, manufacturers and part numbers are invented.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

HERE = Path(__file__).parent
SEED = 20270101
SUPPLIERS = {"QSO": ("Quillstone Office Supply", "QS"), "NVT": ("Northvale Technology", "NV"),
             "BKI": ("Brightkeel Industrial", "BK")}
CATALOG_COLUMNS = ["supplier_id", "supplier_name", "supplier_part_id", "description", "unit_price", "currency",
                   "uom", "unspsc_code", "manufacturer", "manufacturer_part_id", "short_name", "lead_time_days",
                   "contract_id"]
NONE = "none"  # true_unspsc when no code on the buyer's accepted list fits the item

ROWS: list[dict[str, str]] = []


def R(eid, sup, desc, price, uom, code, mfr="", mpart="", true=None, exp="", nm="", note="", part=None,
      currency="USD", supname=None):
    """One item. exp: rule codes that should fire. nm: rule codes this item is a near miss for (must not fire)."""
    name, prefix = SUPPLIERS[sup]
    ROWS.append({
        "eval_id": eid, "variant": eid[0], "block": eid[2:5],
        "supplier_id": sup, "supplier_name": name if supname is None else supname,
        "supplier_part_id": part if part is not None else f"{prefix}-{eid[2:]}",
        "description": desc, "unit_price": price, "currency": currency, "uom": uom, "unspsc_code": code,
        "manufacturer": mfr, "manufacturer_part_id": mpart, "short_name": "", "lead_time_days": "",
        "contract_id": "",
        "true_unspsc": code if true is None else true, "expected_rules": exp, "near_miss_for": nm, "note": note,
    })


PO, UP, PK_ = "price_outlier", "uom_pack_conflict", "duplicate_manufacturer_part"

# --- Pens, pencils and markers (class 441217) ------------------------------------------------------
R("A-PEN-01", "QSO", "Ballpoint pen, blue ink, medium point", "0.79", "EA", "44121704", "Brindlewood", "BW-101")
R("A-PEN-02", "QSO", "Ballpoint pen, black ink, fine point", "0.79", "EA", "44121704", "Brindlewood", "BW-102")
R("A-PEN-03", "QSO", "Gel pen, black, 0.7 mm", "1.35", "EA", "44121701", "Pennaro", "PN-G07")
R("A-PEN-04", "QSO", "Rollerball pen, blue, 0.5 mm", "1.90", "EA", "44121701", "Pennaro", "PN-R05")
R("A-PEN-05", "QSO", "Permanent marker, black, bullet tip", "1.10", "EA", "44121708", "Brindlewood", "BW-M10")
R("A-PEN-06", "QSO", "Highlighter, yellow, chisel tip", "0.85", "EA", "44121716", "Brindlewood", "BW-H20")
R("A-PEN-07", "QSO", "Mechanical pencil, 0.5 mm, refillable", "2.40", "EA", "44121705", "Pennaro", "PN-MP5")
R("A-PEN-08", "QSO", "Wooden pencil, HB, with eraser", "0.30", "EA", "44121706", "Brindlewood", "BW-P01")
R("A-PEN-09", "QSO", "Ballpoint pen, red ink, medium point", "11.88", "EA", "44121704", "Brindlewood", "BW-103",
  exp=PO, note="price of a box of 12 entered on a single-pen line")
R("A-PEN-10", "QSO", "Ballpoint pens, blue ink, box of 12", "8.90", "BX", "44121704", "Brindlewood", "BW-101-12",
  nm=f"{PO};{UP}", note="box price on a BX line: consistent, and in its own peer group")
R("A-PEN-11", "QSO", "Executive ballpoint pen, brushed steel, gift case", "34.00", "EA", "44121704", "Pennaro",
  "PN-EX1", nm=PO, note="expensive, but the price is right for this pen")

R("B-PEN-01", "QSO", "Stick pen, ballpoint, blue, 1.0 mm", "0.65", "EA", "44121704", "Brindlewood", "BW-201")
R("B-PEN-02", "QSO", "Retractable ballpoint pen, black, 0.7 mm", "1.05", "EA", "44121704", "Brindlewood", "BW-202")
R("B-PEN-03", "QSO", "Gel ink pen, blue, retractable, 0.5 mm", "1.45", "EA", "44121701", "Pennaro", "PN-G15")
R("B-PEN-04", "QSO", "Dry erase marker, black, chisel tip", "1.20", "EA", "44121708", "Brindlewood", "BW-M30")
R("B-PEN-05", "QSO", "Fluorescent highlighter, pink, chisel tip", "0.90", "EA", "44121716", "Brindlewood", "BW-H25")
R("B-PEN-06", "QSO", "Mechanical pencil, 0.7 mm, rubber grip", "2.10", "EA", "44121705", "Pennaro", "PN-MP7")
R("B-PEN-07", "QSO", "Graphite pencil, 2B, pre-sharpened", "0.35", "EA", "44121706", "Brindlewood", "BW-P05")
R("B-PEN-08", "QSO", "Rollerball pen, black, fine", "1.75", "EA", "44121701", "Pennaro", "PN-R07")
R("B-PEN-09", "QSO", "Highlighter, green, chisel tip", "9.60", "EA", "44121716", "Brindlewood", "BW-H26",
  exp=PO, note="price of a pack of 12 entered on a single-highlighter line")
R("B-PEN-10", "QSO", "Permanent markers, assorted colours, pack of 8", "7.40", "PK", "44121708", "Brindlewood",
  "BW-M38", nm=f"{PO};{UP}", note="pack price on a PK line: consistent, and in its own peer group")
R("B-PEN-11", "QSO", "Refillable fountain-style rollerball, lacquered barrel", "42.00", "EA", "44121701",
  "Pennaro", "PN-FR1", nm=PO, note="expensive, but the price is right for this pen")

# --- Desk tools (class 441216) ----------------------------------------------------------------------
R("A-DSK-01", "QSO", "Stapler, desktop, 20-sheet capacity", "7.90", "EA", "44121615", "Brindlewood", "BW-S20")
R("A-DSK-02", "QSO", "Stapler, half strip, 15-sheet", "5.60", "EA", "44121615", "Brindlewood", "BW-S15")
R("A-DSK-03", "QSO", "Scissors, 8 inch, stainless steel blades", "3.20", "EA", "44121618", "Brindlewood", "BW-SC8")
R("A-DSK-04", "QSO", "Tape dispenser, weighted base, black", "6.40", "EA", "44121605", "Brindlewood", "BW-TD1")
R("A-DSK-05", "QSO", "Staple remover, claw style", "1.40", "EA", "44121613", "Brindlewood", "BW-SR1")
R("A-DSK-06", "QSO", "Pencil sharpener, manual, two holes", "1.95", "EA", "44121619", "Brindlewood", "BW-PS2")
R("A-DSK-07", "QSO", "Scissors, 6 inch, soft grip handles", "2.60", "EA", "44121618", "Brindlewood", "BW-SC6")
R("A-DSK-08", "QSO", "Stapler, heavy duty, 100-sheet capacity", "38.50", "EA", "44121615", "Brindlewood",
  "BW-S100", nm=PO, note="heavy-duty model, correctly priced")
R("A-DSK-09", "QSO", "Tape dispenser, desktop, grey", "0.64", "EA", "44121605", "Brindlewood", "BW-TD2",
  exp=PO, note="decimal slip: should be 6.40")

R("B-DSK-01", "QSO", "Full strip stapler, 25 sheets, chrome", "9.80", "EA", "44121615", "Brindlewood", "BW-S25")
R("B-DSK-02", "QSO", "Mini stapler, 12 sheets", "3.10", "EA", "44121615", "Brindlewood", "BW-S12")
R("B-DSK-03", "QSO", "Office scissors, 7 inch, right handed", "2.90", "EA", "44121618", "Brindlewood", "BW-SC7")
R("B-DSK-04", "QSO", "Tape dispenser, refillable, clear", "4.20", "EA", "44121605", "Brindlewood", "BW-TD3")
R("B-DSK-05", "QSO", "Staple remover, pincer type, chrome", "1.60", "EA", "44121613", "Brindlewood", "BW-SR2")
R("B-DSK-06", "QSO", "Pencil sharpener, single hole, metal", "0.95", "EA", "44121619", "Brindlewood", "BW-PS1")
R("B-DSK-07", "QSO", "Electric pencil sharpener, auto stop", "24.90", "EA", "44121619", "Brindlewood", "BW-PSE",
  nm=PO, note="electric model, correctly priced")
R("B-DSK-08", "QSO", "Stapler, desktop, 20-sheet, black", "79.00", "EA", "44121615", "Brindlewood", "BW-S20B",
  exp=PO, note="extra zero: should be 7.90")
R("B-DSK-09", "QSO", "Scissors, 10 inch, heavy duty", "4.80", "EA", "44121618", "Brindlewood", "BW-SC10")

# --- Paper (class 141115) -----------------------------------------------------------------------------
R("A-PAP-01", "QSO", "Copy paper, letter, 20 lb, white, 500 sheets", "5.40", "RM", "14111507", "Ashvale", "AV-L20")
R("A-PAP-02", "QSO", "Copy paper, A4, 80 gsm, white, 500 sheets", "5.90", "RM", "14111507", "Ashvale", "AV-A80")
R("A-PAP-03", "QSO", "Multipurpose paper, letter, 24 lb, bright white", "7.10", "RM", "14111525", "Ashvale", "AV-MP24")
R("A-PAP-04", "QSO", "Multipurpose paper, A4, 90 gsm", "6.80", "RM", "14111525", "Ashvale", "AV-MP90")
R("A-PAP-05", "QSO", "Printer paper, letter, recycled, 500 sheets", "6.20", "RM", "14111507", "Ashvale", "AV-R20")
R("A-PAP-06", "QSO", "Copy paper, legal, 20 lb, 500 sheets", "7.40", "RM", "14111507", "Ashvale", "AV-LG20")
R("A-PAP-07", "QSO", "Copy paper, letter, 20 lb, 500 sheets, high brightness", "54.00", "RM", "14111507",
  "Ashvale", "AV-L20H", exp=PO, note="price of a case of 10 reams entered on a ream line")
R("A-PAP-08", "QSO", "Copy paper, letter, case of 10 reams", "49.50", "CS", "14111507", "Ashvale", "AV-L20C",
  nm=f"{PO};{UP}", note="case price on a CS line: consistent")

R("B-PAP-01", "QSO", "Laser paper, A4, 80 gsm, 500 sheets", "5.70", "RM", "14111507", "Ashvale", "AV-LA4")
R("B-PAP-02", "QSO", "Copier paper, letter, 92 brightness", "5.20", "RM", "14111507", "Ashvale", "AV-C92")
R("B-PAP-03", "QSO", "Multipurpose paper, letter, 20 lb", "6.30", "RM", "14111525", "Ashvale", "AV-MP20")
R("B-PAP-04", "QSO", "Premium multipurpose paper, 28 lb, letter", "9.40", "RM", "14111525", "Ashvale", "AV-MP28")
R("B-PAP-05", "QSO", "Copy paper, A4, recycled, 500 sheets", "6.10", "RM", "14111507", "Ashvale", "AV-RA4")
R("B-PAP-06", "QSO", "Copy paper, 11 x 17, tabloid, 500 sheets", "13.90", "RM", "14111507", "Ashvale", "AV-TB",
  nm=PO, note="tabloid paper costs more; correctly priced")
R("B-PAP-07", "QSO", "Copy paper, letter, 20 lb, 500 sheets", "0.54", "RM", "14111507", "Ashvale", "AV-L20X",
  exp=PO, note="decimal slip: should be 5.40")
R("B-PAP-08", "QSO", "Copy paper, A4, box of 5 reams", "27.50", "BX", "14111507", "Ashvale", "AV-A4B",
  nm=f"{PO};{UP}", note="box price on a BX line: consistent")

# --- Keyboards, mice, scanners, microphones (class 432117) --------------------------------------------
R("A-PER-01", "NVT", "Wireless mouse, optical, USB receiver", "14.90", "EA", "43211708", "Corvane", "CV-M100")
R("A-PER-02", "NVT", "Wired mouse, USB, three buttons", "7.50", "EA", "43211708", "Corvane", "CV-M50")
R("A-PER-03", "NVT", "Keyboard, full size, USB, quiet keys", "21.00", "EA", "43211706", "Corvane", "CV-K200")
R("A-PER-04", "NVT", "Wireless keyboard and palm rest", "32.00", "EA", "43211706", "Corvane", "CV-K300")
R("A-PER-05", "NVT", "USB microphone, desktop, cardioid", "45.00", "EA", "43211719", "Corvane", "CV-MIC1")
R("A-PER-06", "NVT", "Trackball, thumb operated, wireless", "39.00", "EA", "43211708", "Corvane", "CV-TB1")
R("A-PER-07", "NVT", "Document scanner, duplex, 30 pages per minute", "289.00", "EA", "43211711", "Corvane",
  "CV-SC30", nm=PO, note="a scanner shares a class with mice; correctly priced")
R("A-PER-08", "NVT", "Wireless mouse, compact, travel", "1290.00", "EA", "43211708", "Corvane", "CV-M120",
  exp=PO, note="typo: should be 12.90")

R("B-PER-01", "NVT", "Optical mouse, wired, ambidextrous", "8.90", "EA", "43211708", "Corvane", "CV-M60")
R("B-PER-02", "NVT", "Ergonomic vertical mouse, wireless", "29.00", "EA", "43211708", "Corvane", "CV-M200")
R("B-PER-03", "NVT", "Compact keyboard, tenkeyless, USB-C", "34.00", "EA", "43211706", "Corvane", "CV-K150")
R("B-PER-04", "NVT", "Keyboard, numeric keypad, USB", "12.50", "EA", "43211706", "Corvane", "CV-K10")
R("B-PER-05", "NVT", "Conference microphone, omnidirectional, USB", "79.00", "EA", "43211719", "Corvane", "CV-MIC3")
R("B-PER-06", "NVT", "Keyboard, wireless, multi-device pairing", "41.00", "EA", "43211706", "Corvane", "CV-K400")
R("B-PER-07", "NVT", "Flatbed scanner, A4, 4800 dpi", "199.00", "EA", "43211711", "Corvane", "CV-SC48",
  nm=PO, note="a scanner shares a class with mice; correctly priced")
R("B-PER-08", "NVT", "Ergonomic keyboard, split layout", "0.59", "EA", "43211706", "Corvane", "CV-K500",
  exp=PO, note="entered as 0.59 instead of 59.00")

# --- Monitors (class 432119) -------------------------------------------------------------------------
R("A-DSP-01", "NVT", "Monitor, 24 inch, full HD, IPS", "139.00", "EA", "43211902", "Pellucid", "PL-24F")
R("A-DSP-02", "NVT", "Monitor, 27 inch, QHD, height adjustable", "259.00", "EA", "43211902", "Pellucid", "PL-27Q")
R("A-DSP-03", "NVT", "Touch screen monitor, 22 inch, 10-point", "299.00", "EA", "43211903", "Pellucid", "PL-22T")
R("A-DSP-04", "NVT", "Monitor, 22 inch, full HD, VGA and HDMI", "109.00", "EA", "43211902", "Pellucid", "PL-22F")
R("A-DSP-05", "NVT", "Portable monitor, 15.6 inch, USB-C", "189.00", "EA", "43211902", "Pellucid", "PL-156P")
R("A-DSP-06", "NVT", "Curved ultrawide monitor, 34 inch, WQHD", "649.00", "EA", "43211902", "Pellucid", "PL-34U",
  nm=PO, note="large monitor, correctly priced")

R("B-DSP-01", "NVT", "LCD monitor, 23.8 inch, 1080p", "129.00", "EA", "43211902", "Pellucid", "PL-238")
R("B-DSP-02", "NVT", "4K monitor, 32 inch, USB-C hub", "449.00", "EA", "43211902", "Pellucid", "PL-32K",
  nm=PO, note="large 4K monitor, correctly priced")
R("B-DSP-03", "NVT", "Touchscreen monitor, 15.6 inch, portable", "269.00", "EA", "43211903", "Pellucid", "PL-156T")
R("B-DSP-04", "NVT", "Monitor, 27 inch, full HD, speakers", "179.00", "EA", "43211902", "Pellucid", "PL-27F")
R("B-DSP-05", "NVT", "Monitor, 21.5 inch, full HD", "99.00", "EA", "43211902", "Pellucid", "PL-215")
R("B-DSP-06", "NVT", "Monitor, 24 inch, full HD, IPS", "1390.00", "EA", "43211902", "Pellucid", "PL-24X",
  exp=PO, note="extra zero: should be 139.00")

# --- Computers (class 432115) -------------------------------------------------------------------------
R("A-CMP-01", "NVT", "Laptop, 14 inch, 16 GB RAM, 512 GB SSD", "1049.00", "EA", "43211503", "Corvane", "CV-L14")
R("A-CMP-02", "NVT", "Notebook computer, 15.6 inch, 8 GB RAM", "749.00", "EA", "43211503", "Corvane", "CV-L15")
R("A-CMP-03", "NVT", "Desktop computer, small form factor, 16 GB", "829.00", "EA", "43211507", "Corvane", "CV-D16")
R("A-CMP-04", "NVT", "Tablet, 10.9 inch, 128 GB, Wi-Fi", "379.00", "EA", "43211509", "Corvane", "CV-T11")
R("A-CMP-05", "NVT", "Mobile workstation laptop, 16 inch, 64 GB RAM", "2890.00", "EA", "43211503", "Corvane",
  "CV-W16", nm=PO, note="workstation, correctly priced")

R("B-CMP-01", "NVT", "Laptop, 13.3 inch, 8 GB RAM, 256 GB SSD", "699.00", "EA", "43211503", "Corvane", "CV-L13")
R("B-CMP-02", "NVT", "Desktop PC, tower, 32 GB RAM", "1199.00", "EA", "43211507", "Corvane", "CV-D32")
R("B-CMP-03", "NVT", "Tablet, 8 inch, 64 GB", "219.00", "EA", "43211509", "Corvane", "CV-T08")
R("B-CMP-04", "NVT", "Laptop, 15.6 inch, 16 GB RAM, 1 TB SSD", "1149.00", "EA", "43211503", "Corvane", "CV-L16")
R("B-CMP-05", "NVT", "Rugged tablet, 10 inch, drop tested", "1690.00", "EA", "43211509", "Corvane", "CV-RT10",
  nm=PO, note="rugged model, correctly priced")

# --- Cleaning chemicals (class 471318) -----------------------------------------------------------------
R("A-CLN-01", "BKI", "All-purpose cleaner, spray bottle, 32 oz", "4.20", "BT", "47131805", "Saltmarsh", "SM-AP32")
R("A-CLN-02", "BKI", "Glass cleaner, streak free, 32 oz", "3.90", "BT", "47131824", "Saltmarsh", "SM-GC32")
R("A-CLN-03", "BKI", "Disinfectant spray, 19 oz", "6.80", "BT", "47131803", "Saltmarsh", "SM-DS19")
R("A-CLN-04", "BKI", "Toilet bowl cleaner, 24 oz", "3.40", "BT", "47131829", "Saltmarsh", "SM-TB24")
R("A-CLN-05", "BKI", "Degreaser, concentrate, 32 oz", "7.60", "BT", "47131821", "Saltmarsh", "SM-DG32")
R("A-CLN-06", "BKI", "Glass cleaner, ammonia free, 26 oz", "4.10", "BT", "47131824", "Saltmarsh", "SM-GC26")
R("A-CLN-07", "BKI", "Disinfectant, lemon, 32 oz", "81.60", "BT", "47131803", "Saltmarsh", "SM-DL32",
  exp=PO, note="price of a case of 12 entered on a bottle line")

R("B-CLN-01", "BKI", "Multi-surface cleaner, trigger spray, 32 oz", "4.50", "BT", "47131805", "Saltmarsh", "SM-MS32")
R("B-CLN-02", "BKI", "Window cleaner, 32 oz", "3.70", "BT", "47131824", "Saltmarsh", "SM-WC32")
R("B-CLN-03", "BKI", "Disinfectant cleaner, hospital grade, 32 oz", "8.90", "BT", "47131803", "Saltmarsh", "SM-HG32")
R("B-CLN-04", "BKI", "Toilet cleaner, thick gel, 24 oz", "3.60", "BT", "47131829", "Saltmarsh", "SM-TG24")
R("B-CLN-05", "BKI", "Heavy duty degreaser, 32 oz", "8.20", "BT", "47131821", "Saltmarsh", "SM-HD32")
R("B-CLN-06", "BKI", "All purpose cleaner, refill, 1 gallon", "12.90", "GL", "47131805", "Saltmarsh", "SM-AP128")
R("B-CLN-07", "BKI", "Glass cleaner, 32 oz, ammonia free", "0.41", "BT", "47131824", "Saltmarsh", "SM-GC32B",
  exp=PO, note="decimal slip: should be 4.10")

# --- Safety (classes 461815 and 461818; peer groups too small for the outlier rule) -----------------------
R("A-SAF-01", "BKI", "Safety goggles, indirect vent, anti-fog", "6.50", "EA", "46181804", "Wrenfield", "WF-G1")
R("A-SAF-02", "BKI", "Nitrile gloves, disposable, large, box of 100", "11.90", "BX", "46181500", "Wrenfield", "WF-N100L")
R("A-SAF-03", "BKI", "High visibility vest, class 2, yellow", "8.40", "EA", "46181500", "Wrenfield", "WF-HV2")
R("A-SAF-04", "BKI", "Safety goggles, splash resistant", "64.00", "EA", "46181804", "Wrenfield", "WF-G2",
  exp=PO, note="extra digit: should be 6.40; fewer than 5 comparable items")

R("B-SAF-01", "BKI", "Chemical splash goggles, anti-fog", "7.20", "EA", "46181804", "Wrenfield", "WF-G3")
R("B-SAF-02", "BKI", "Work gloves, leather palm, large", "5.80", "PR", "46181500", "Wrenfield", "WF-LG")
R("B-SAF-03", "BKI", "Coverall, disposable, white, XL", "6.90", "EA", "46181500", "Wrenfield", "WF-CX")
R("B-SAF-04", "BKI", "Hi-vis vest, orange, reflective", "89.00", "EA", "46181500", "Wrenfield", "WF-HV3",
  exp=PO, note="typo: should be 8.90; fewer than 5 comparable items")

# --- Required fields, prices and currencies ----------------------------------------------------------
R("A-REQ-01", "QSO", "Binder clips, medium, box of 12", "", "BX", "44122105", exp="required_blank", note="blank price")
R("A-REQ-02", "QSO", "", "2.10", "EA", "44122104", exp="required_blank", note="blank description")
R("A-REQ-03", "QSO", "Rubber bands, assorted sizes, 1 lb bag", "4.60", "", "44122101", exp="required_blank",
  note="blank unit of measure")
R("A-REQ-04", "QSO", "Paper clips, jumbo, box of 100", "1.80", "BX", "44122104", supname="", exp="required_blank",
  note="blank supplier name")
R("A-PRC-01", "QSO", "Staples, standard, box of 5000", "0.00", "BX", "44122107", exp="price_not_positive",
  note="zero price")
R("A-PRC-02", "QSO", "Binder clips, large, box of 12", "3,80", "BX", "44122105", exp="price_not_positive",
  note="comma as the decimal separator")
R("A-PRC-03", "QSO", "Paper clips, standard, box of 100", "$1.20", "BX", "44122104", exp="price_not_positive",
  note="currency symbol in the price")
R("A-CUR-01", "QSO", "Staples, heavy duty, box of 1000", "4.90", "BX", "44122107", currency="US$",
  exp="currency_malformed")
R("A-CUR-02", "QSO", "Rubber bands, size 33, 1 lb bag", "4.20", "BG", "44122101", currency="usd",
  nm="currency_malformed", note="a lower-case ISO code is still valid")
R("A-CUR-03", "QSO", "Binder clips, small, box of 12", "1.90", "BX", "44122105", currency="U.S.",
  exp="currency_malformed")

R("B-REQ-01", "QSO", "Bulldog clips, 51 mm, box of 10", "", "BX", "44122105", exp="required_blank", note="blank price")
R("B-REQ-02", "QSO", "", "1.60", "EA", "44121613", exp="required_blank", note="blank description")
R("B-REQ-03", "QSO", "Paper clips, coloured, box of 500", "3.90", "", "44122104", exp="required_blank",
  note="blank unit of measure")
R("B-REQ-04", "QSO", "Rubber bands, size 64, 1 lb bag", "4.40", "BG", "44122101", part="", exp="required_blank",
  note="blank supplier part ID")
R("B-PRC-01", "QSO", "Staples, 26/6, box of 5000", "-2.50", "BX", "44122107", exp="price_not_positive",
  note="negative price")
R("B-PRC-02", "QSO", "Binder clips, assorted, tub of 30", "4.5 USD", "PK", "44122105", exp="price_not_positive",
  note="currency code in the price")
R("B-PRC-03", "QSO", "Paper clips, giant, box of 50", "N/A", "BX", "44122104", exp="price_not_positive",
  note="text instead of a price")
R("B-CUR-01", "QSO", "Staples, box of 1000", "2.90", "BX", "44122107", currency="USDollar", exp="currency_malformed")
R("B-CUR-02", "QSO", "Binder clips, mini, box of 12", "1.40", "BX", "44122105", currency="$", exp="currency_malformed")
R("B-CUR-03", "QSO", "Rubber bands, size 19, 1 lb bag", "3.80", "BG", "44122101", currency="Usd",
  nm="currency_malformed", note="mixed-case ISO code is still valid")

# --- Duplicates -----------------------------------------------------------------------------------------
R("A-DUP-01", "QSO", "Whiteboard marker, blue, chisel", "1.15", "EA", "44121708", "Brindlewood", "BW-M41", part="QS-7001")
R("A-DUP-02", "QSO", "Whiteboard marker, blue, chisel", "1.15", "EA", "44121708", "Brindlewood", "BW-M41",
  part="QS-7001", exp="duplicate_key", note="exact repeat of A-DUP-01")
R("A-DUP-03", "QSO", "Highlighter, orange, chisel tip", "0.85", "EA", "44121716", "Brindlewood", "BW-H22", part="QS-7002")
R("A-DUP-04", "QSO", "Highlighter, orange, chisel point", "0.89", "EA", "44121716", "Brindlewood", "BW-H22",
  part="QS-7002", exp="duplicate_key", note="same supplier and part ID as A-DUP-03, with a changed price")
R("A-DUP-05", "QSO", "Scissors, 8 inch, titanium coated", "3.80", "EA", "44121618", "Brindlewood", "BW-SC8T",
  part="QS-7003")
R("A-DUP-06", "BKI", "Utility scissors, 8 inch", "4.10", "EA", "44121618", "Halberd", "HB-SC8", part="QS-7003",
  nm="duplicate_key", note="a different supplier using the same part ID is not a duplicate")
R("A-MFR-01", "QSO", "Stapler, desktop, 20-sheet capacity, black", "7.90", "EA", "44121615", "Brindlewood", "BW-S20",
  exp=PK_, note="same supplier and manufacturer part as A-DSK-01 under another part ID")
R("A-MFR-02", "QSO", "Tape dispenser, weighted, black", "6.40", "EA", "44121605", "Brindlewood", "BW-TD1",
  exp=PK_, note="same supplier and manufacturer part as A-DSK-04 under another part ID")
R("A-MFR-03", "NVT", "Staple remover, claw style, black", "1.50", "EA", "44121613", "Brindlewood", "BW-SR1",
  nm=PK_, note="another supplier selling the same manufacturer part is normal")
R("A-MFR-04", "QSO", "Scissors, 6 inch, blunt tip", "1.90", "EA", "44121618", "Halberd", "BW-SC6",
  nm=PK_, note="same manufacturer part number as A-DSK-07 but a different manufacturer")

R("B-DUP-01", "QSO", "Dry erase marker, red, bullet", "1.20", "EA", "44121708", "Brindlewood", "BW-M31", part="QS-8001")
R("B-DUP-02", "QSO", "Dry erase marker, red, bullet", "1.20", "EA", "44121708", "Brindlewood", "BW-M31",
  part="QS-8001", exp="duplicate_key", note="exact repeat of B-DUP-01")
R("B-DUP-03", "QSO", "Mechanical pencil, 0.9 mm", "2.20", "EA", "44121705", "Pennaro", "PN-MP9", part="QS-8002")
R("B-DUP-04", "QSO", "Mechanical pencil 0.9mm, black barrel", "2.35", "EA", "44121705", "Pennaro", "PN-MP9",
  part="QS-8002", exp="duplicate_key", note="same supplier and part ID as B-DUP-03, reworded and repriced")
R("B-DUP-05", "QSO", "Scissors, 9 inch, office", "3.60", "EA", "44121618", "Brindlewood", "BW-SC9", part="QS-8003")
R("B-DUP-06", "NVT", "Scissors, 9 inch, general purpose", "3.70", "EA", "44121618", "Halberd", "HB-SC9",
  part="QS-8003", nm="duplicate_key", note="a different supplier using the same part ID is not a duplicate")
R("B-MFR-01", "QSO", "Full-strip stapler, 25 sheet, chrome finish", "9.80", "EA", "44121615", "Brindlewood", "BW-S25",
  exp=PK_, note="same supplier and manufacturer part as B-DSK-01 under another part ID")
R("B-MFR-02", "QSO", "Staple remover, pincer, chrome", "1.60", "EA", "44121613", "Brindlewood", "BW-SR2",
  exp=PK_, note="same supplier and manufacturer part as B-DSK-05 under another part ID")
R("B-MFR-03", "BKI", "Tape dispenser, refillable, clear base", "4.40", "EA", "44121605", "Brindlewood", "BW-TD3",
  nm=PK_, note="another supplier selling the same manufacturer part is normal")
R("B-MFR-04", "QSO", "Pencil sharpener, brass, single hole", "1.10", "EA", "44121619", "Pennaro", "BW-PS1",
  nm=PK_, note="same manufacturer part number as B-DSK-06 but a different manufacturer")

# --- Units of measure -----------------------------------------------------------------------------------
R("A-UOM-01", "NVT", "Ink cartridge, black, high yield", "24.90", "EACH", "44103105", exp="uom_not_accepted")
R("A-UOM-02", "NVT", "Toner cartridge, black, 3,000 pages", "64.00", "PCS", "44103103", exp="uom_not_accepted")
R("A-UOM-03", "QSO", "Staples, standard, 5000 count", "2.40", "BOX", "44122107", exp="uom_not_accepted",
  note="BOX instead of BX")
R("A-UOM-04", "NVT", "Ink cartridge, cyan, standard", "18.50", "ea", "44103105", nm="uom_not_accepted",
  note="lower-case EA is accepted")
R("A-PCK-01", "QSO", "Ballpoint pens, black, pack of 12", "8.40", "EA", "44121704", exp=UP,
  note="a pack of 12 listed as EA; the price fits the pack, so the UOM is what's wrong")
R("A-PCK-02", "QSO", "Rubber bands, 100 ct, size 33", "1.90", "EA", "44122101", exp=UP)
R("A-PCK-03", "QSO", "Tape dispenser, single unit, each", "6.10", "BX", "44121605", exp=UP,
  note="BX is a pack unit but the description says each")
R("A-PCK-04", "QSO", "Markers, set of 4, assorted", "4.80", "EA", "44121708", exp=UP,
  note="a set of 4 listed as EA; should be ST")
R("A-PCK-05", "QSO", "Scissors, 12 inch, shears", "6.90", "EA", "44121618", nm=UP, note="12 inch is a size, not a pack")
R("A-PCK-06", "QSO", "Gel pens, 12-pack, black", "13.20", "PK", "44121701", nm=UP, note="pack described, UOM is PK")
R("A-PCK-07", "QSO", "Tape dispenser for 1 inch core tape", "5.20", "EA", "44121605", nm=UP,
  note="1 inch core is a size, not a pack")

R("B-UOM-01", "NVT", "Toner cartridge, magenta, 2,300 pages", "61.00", "UNIT", "44103103", exp="uom_not_accepted")
R("B-UOM-02", "NVT", "Ink cartridge, black, standard yield", "16.90", "PIECE", "44103105", exp="uom_not_accepted")
R("B-UOM-03", "QSO", "Copy paper, letter, 20 lb, 500 sheets, white", "5.50", "REAM", "14111507",
  exp="uom_not_accepted", note="REAM instead of RM")
R("B-UOM-04", "NVT", "Toner cartridge, yellow, 2,300 pages", "61.00", "Ea", "44103103", nm="uom_not_accepted",
  note="mixed-case EA is accepted")
R("B-PCK-01", "QSO", "Highlighters, assorted, 6/PK", "4.90", "EA", "44121716", exp=UP)
R("B-PCK-02", "QSO", "Paper clips, box of 100, jumbo", "1.70", "EA", "44122104", exp=UP)
R("B-PCK-03", "QSO", "Stapler, desktop, 20 sheets, each", "7.20", "PK", "44121615", exp=UP,
  note="PK is a pack unit but the description says each")
R("B-PCK-04", "QSO", "Wooden pencils, HB, dozen", "3.60", "EA", "44121706", exp=UP,
  note="a dozen listed as EA; should be DZ")
R("B-PCK-05", "QSO", "Scissors, 5 inch, pointed", "1.80", "EA", "44121618", nm=UP, note="5 inch is a size, not a pack")
R("B-PCK-06", "QSO", "Ballpoint pens, box of 50, blue", "21.00", "BX", "44121704", nm=UP,
  note="box described, UOM is BX")
R("B-PCK-07", "QSO", "Pencil sharpener, 2 hole, each", "2.30", "EA", "44121619", nm=UP, note="says each and UOM is EA")

# --- UNSPSC codes that need a suggestion -----------------------------------------------------------------
# The wording is deliberately varied: many items describe the product without the obvious keyword.
R("A-UNS-01", "NVT", "Cordless optical pointing device, 2.4 GHz", "16.50", "EA", "", true="43211708",
  exp="unspsc_missing", note="a mouse, described without the word")
R("A-UNS-02", "NVT", "27 inch IPS screen, QHD resolution", "239.00", "EA", "4321-1902", true="43211902",
  exp="unspsc_malformed", note="a monitor, described as a screen")
R("A-UNS-03", "NVT", "Laser printer cartridge, black, 3,000 page yield", "58.00", "EA", "44103100", true="44103103",
  exp="unspsc_not_on_list", note="toner, described without the word")
R("A-UNS-04", "QSO", "Stick pen, oil-based ink, 1.0 mm, blue", "0.55", "EA", "44121700", true="44121704",
  exp="unspsc_not_on_list", note="a ballpoint pen, described without the word")
R("A-UNS-05", "NVT", "Ceiling-mount Wi-Fi 6 access point", "159.00", "EA", "43222600", true="43222640",
  exp="unspsc_not_on_list")
R("A-UNS-06", "NVT", "Internal solid state drive, 1 TB, SATA", "79.00", "EA", "", true="43201830",
  exp="unspsc_missing")
R("A-UNS-07", "NVT", "Network switch, 24 port, gigabit, managed", "219.00", "EA", "43222612.0", true="43222612",
  exp="unspsc_malformed")
R("A-UNS-08", "BKI", "Cross-head screwdriver set, 6 pieces", "14.90", "ST", "27111701", true="27111700",
  exp="unspsc_not_on_list")
R("A-UNS-09", "BKI", "Lemon-scented surface spray, 750 ml", "3.80", "BT", "47131800", true="47131805",
  exp="unspsc_not_on_list", note="a general purpose cleaner, described as a spray")
R("A-UNS-10", "BKI", "LED tube, 4 ft, T8, daylight", "6.90", "EA", "", true="39101600", exp="unspsc_missing",
  note="a lamp (bulb), described as a tube")
R("A-UNS-11", "QSO", "Bulldog clip, 32 mm, steel", "0.45", "EA", "44122100", true="44122105",
  exp="unspsc_not_on_list")
R("A-UNS-12", "NVT", "Laptop, 14 inch, 8 GB RAM", "649.00", "EA", "4321150", true="43211503", exp="unspsc_malformed")
R("A-UNS-13", "QSO", "Desk organizer, bamboo, four compartments", "18.90", "EA", "44111500", true=NONE,
  exp="unspsc_not_on_list", note="no code on the accepted list fits")
R("A-UNS-14", "NVT", "Mouse pad, fabric, non-slip base", "3.50", "EA", "43211700", true=NONE,
  exp="unspsc_not_on_list", note="an accessory, not a mouse: no code fits")
R("A-UNS-15", "NVT", "Monitor arm, dual, gas spring", "89.00", "EA", "", true=NONE, exp="unspsc_missing",
  note="a mount, not a monitor: no code fits")
R("A-UNS-16", "BKI", "Hand sanitiser gel, 500 ml pump", "4.90", "BT", "53131626", true=NONE,
  exp="unspsc_not_on_list", note="no code on the accepted list fits")
R("A-UNS-17", "QSO", "Whiteboard, magnetic, 36 x 24 inch", "39.00", "EA", "44111900", true=NONE,
  exp="unspsc_not_on_list", note="no code on the accepted list fits")
R("A-UNS-18", "NVT", "HDMI cable, 2 m, high speed", "7.90", "EA", "26121600", true=NONE, exp="unspsc_not_on_list",
  note="no code on the accepted list fits")
R("A-UNS-19", "BKI", "First aid kit, 50 person", "34.00", "KT", "42172001", true=NONE, exp="unspsc_not_on_list",
  note="no code on the accepted list fits")
R("A-UNS-20", "QSO", "Desk lamp, LED, adjustable arm", "24.50", "EA", "39111500", true=NONE,
  exp="unspsc_not_on_list", note="a light fixture, not a lamp (bulb): no code fits")

R("B-UNS-01", "NVT", "Cordless laser mouse, rechargeable", "24.00", "EA", "", true="43211708", exp="unspsc_missing")
R("B-UNS-02", "NVT", "Flat panel display, 24 inch, 75 Hz", "119.00", "EA", "43211900", true="43211902",
  exp="unspsc_not_on_list")
R("B-UNS-03", "NVT", "Toner, cyan, high capacity", "71.00", "EA", "4410-3103", true="44103103",
  exp="unspsc_malformed")
R("B-UNS-04", "QSO", "Biro, blue, medium nib, pack of 10", "3.20", "PK", "44121700", true="44121704",
  exp="unspsc_not_on_list", note="ballpoint pens, described as biros")
R("B-UNS-05", "NVT", "Wireless AP, dual band, wall plate", "129.00", "EA", "", true="43222640",
  exp="unspsc_missing", note="an access point, abbreviated AP")
R("B-UNS-06", "NVT", "Hard disk drive, 2 TB, 3.5 inch, SATA", "64.00", "EA", "43201800", true="43201803",
  exp="unspsc_not_on_list")
R("B-UNS-07", "NVT", "Router, VPN, 4 LAN ports", "149.00", "EA", "4322260.9", true="43222609",
  exp="unspsc_malformed")
R("B-UNS-08", "BKI", "Adjustable spanner, 10 inch", "12.40", "EA", "27111702", true="27111700",
  exp="unspsc_not_on_list", note="a wrench, described as a spanner")
R("B-UNS-09", "BKI", "Washroom bowl gel cleaner, 750 ml", "3.50", "BT", "", true="47131829", exp="unspsc_missing",
  note="a toilet cleaner, described without the word")
R("B-UNS-10", "BKI", "Wood screws, #8 x 1-1/4 inch, box of 100", "5.90", "BX", "31160000", true="31161500",
  exp="unspsc_not_on_list")
R("B-UNS-11", "QSO", "Binder clip, 19 mm, black", "0.25", "EA", "4412210", true="44122105", exp="unspsc_malformed")
R("B-UNS-12", "NVT", "2-in-1 convertible tablet, 12 inch", "899.00", "EA", "43211500", true="43211509",
  exp="unspsc_not_on_list")
R("B-UNS-13", "QSO", "Plier stapler, 20 sheets", "11.90", "EA", "44121600", true="44121615",
  exp="unspsc_not_on_list")
R("B-UNS-14", "QSO", "Letter tray, stackable, black", "6.90", "EA", "44111500", true=NONE, exp="unspsc_not_on_list",
  note="no code on the accepted list fits")
R("B-UNS-15", "NVT", "Keyboard tray, under-desk, sliding", "59.00", "EA", "", true=NONE, exp="unspsc_missing",
  note="furniture, not a keyboard: no code fits")
R("B-UNS-16", "NVT", "Laptop stand, aluminium, adjustable", "34.00", "EA", "43211600", true=NONE,
  exp="unspsc_not_on_list", note="an accessory, not a laptop: no code fits")
R("B-UNS-17", "BKI", "Paper towels, 2-ply, 12 rolls", "24.00", "CS", "14111700", true=NONE, exp="unspsc_not_on_list",
  note="no code on the accepted list fits")
R("B-UNS-18", "QSO", "Paper shredder, cross cut, 8 sheets", "79.00", "EA", "44101603", true=NONE,
  exp="unspsc_not_on_list", note="no code on the accepted list fits")
R("B-UNS-19", "NVT", "USB flash drive, 64 GB", "9.90", "EA", "43202005", true=NONE, exp="unspsc_not_on_list",
  note="no code on the accepted list fits")
R("B-UNS-20", "BKI", "Extension cord, 6 outlets, 3 m", "14.50", "EA", "39121600", true=NONE,
  exp="unspsc_not_on_list", note="no code on the accepted list fits")
R("B-UNS-21", "BKI", "Coffee, ground, 1 lb bag", "8.90", "BG", "50201706", true=NONE, exp="unspsc_not_on_list",
  note="no code on the accepted list fits")

# --- Descriptions ------------------------------------------------------------------------------------------
R("A-TXT-01", "QSO", "PEN GEL BLU 0.7MM RTRCT", "1.40", "EA", "44121701", exp="description_hard_to_read")
R("A-TXT-02", "QSO", "HIGHLIGHTER CHISEL TIP YELLOW", "0.85", "EA", "44121716", exp="description_hard_to_read")
R("A-TXT-03", "NVT", "Kbd wireless w/ numpad blk", "26.00", "EA", "43211706", exp="description_hard_to_read")
R("A-TXT-04", "NVT", "Ntbk 15.6in i5 8GB 256SSD", "699.00", "EA", "43211503", exp="description_hard_to_read",
  note="abbreviations, but in mixed case")
R("A-TXT-05", "BKI", "Degr. conc. 1qt", "7.20", "BT", "47131821", exp="description_hard_to_read")
R("A-TXT-06", "QSO", "Stapler, 20 sheets", "7.40", "EA", "44121615", nm="description_hard_to_read",
  note="short but clear")
R("A-TXT-07", "NVT", "USB wired mouse", "6.90", "EA", "43211708", nm="description_hard_to_read",
  note="short but clear")
R("A-TXT-08", "QSO", "Copy paper, A4, 80 gsm, FSC certified", "5.80", "RM", "14111507",
  nm="description_hard_to_read", note="contains an acronym but reads fine")

R("B-TXT-01", "QSO", "MARKER PERM BLK FINE 12/PK", "9.90", "PK", "44121708", exp="description_hard_to_read")
R("B-TXT-02", "NVT", "MOUSE OPTICAL USB WIRED", "7.90", "EA", "43211708", exp="description_hard_to_read")
R("B-TXT-03", "QSO", "Pencil mech 0.5 w/ eraser asst clrs", "2.20", "EA", "44121705", exp="description_hard_to_read")
R("B-TXT-04", "BKI", "Glss clnr 32oz RTU", "3.80", "BT", "47131824", exp="description_hard_to_read",
  note="abbreviations, but in mixed case")
R("B-TXT-05", "NVT", "Mon 27in QHD HAS", "259.00", "EA", "43211902", exp="description_hard_to_read",
  note="abbreviations, but in mixed case")
R("B-TXT-06", "QSO", "Highlighter, yellow", "0.80", "EA", "44121716", nm="description_hard_to_read",
  note="short but clear")
R("B-TXT-07", "NVT", "Tablet, 10 inch", "249.00", "EA", "43211509", nm="description_hard_to_read",
  note="short but clear")
R("B-TXT-08", "BKI", "Toilet bowl cleaner with bleach, 24 oz", "3.70", "BT", "47131829",
  nm="description_hard_to_read", note="reads fine")

# --- Valid but wrong codes (no rule checks this yet: a known limitation) --------------------------------------
R("A-VWC-01", "NVT", "Monitor, 24 inch, full HD", "149.00", "EA", "43211706", true="43211902",
  note="coded as a keyboard: on the accepted list, but wrong")
R("B-VWC-01", "QSO", "Ballpoint pen, black ink, fine point", "0.79", "EA", "44121716", true="44121704",
  note="coded as a highlighter: on the accepted list, but wrong")


# The manufacturer-part duplicates (MFR) repeat parts listed in the desk-tools block (DSK), so they must
# land in the same catalog.
LINKED = {"MFR": "DSK"}


def split() -> dict[str, str]:
    """Block -> which variant goes to the tuning set. Fixed by SEED; the other variant is the test set."""
    rng = random.Random(SEED)
    choice = {block: rng.choice("AB") for block in sorted({r["block"] for r in ROWS})}
    for block, parent in LINKED.items():  # items that refer to another block's items go with that block
        choice[block] = choice[parent]
    return choice


def main() -> None:
    ids = [r["eval_id"] for r in ROWS]
    assert len(ids) == len(set(ids)), "duplicate eval_id"
    tuning_variant = split()
    for r in ROWS:
        r["split"] = "tuning" if r["variant"] == tuning_variant[r["block"]] else "test"
    for name in ("tuning", "test"):
        with open(HERE / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CATALOG_COLUMNS + ["eval_id"], extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(r for r in ROWS if r["split"] == name)
    with open(HERE / "labels.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["eval_id", "split", "block", "supplier_id", "supplier_part_id",
                                          "true_unspsc", "expected_rules", "near_miss_for", "note"],
                           extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(ROWS)
    counts = {s: sum(r["split"] == s for r in ROWS) for s in ("tuning", "test")}
    print(f"{len(ROWS)} items: {counts['tuning']} tuning, {counts['test']} test. Tuning variants: {tuning_variant}")


if __name__ == "__main__":
    main()
