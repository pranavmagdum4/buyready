"""Offline keyword baseline. No API key, no network, fully deterministic.

It exists so the app runs without a key and so the evals have a non-LLM comparison. Its
confidence is a *match score*: a keyword-overlap heuristic, not a probability.
"""

from __future__ import annotations

import re
from decimal import Decimal

from app.providers.base import CodeOption, ItemContext, RawProposal

# Distinctive keywords per accepted code. Generic words ("pen", "computer") are left out on
# purpose: a description that says only "pen" should get no match rather than a guess.
KEYWORDS: dict[str, tuple[str, ...]] = {
    "14111507": ("copy paper", "copier paper", "printer paper"),
    "14111525": ("multipurpose paper", "multi-purpose paper"),
    "27111700": ("screwdriver", "wrench", "nut driver", "hex key", "allen key"),
    "31161500": ("screw", "screws", "wood screw", "machine screw"),
    "39101600": ("light bulb", "lightbulb", "led bulb", "lamp", "fluorescent tube", "led tube"),
    "43201803": ("hard disk drive", "hard drive", "hdd"),
    "43201827": ("portable hard drive", "external hard drive", "portable drive"),
    "43201830": ("solid state drive", "ssd"),
    "43211503": ("notebook computer", "laptop"),
    "43211507": ("desktop computer", "desktop pc", "tower pc"),
    "43211509": ("tablet",),
    "43211706": ("keyboard",),
    "43211708": ("mouse", "trackball", "pointing device"),
    "43211711": ("scanner",),
    "43211719": ("microphone", "headset mic"),
    "43211902": ("monitor", "lcd", "display", "screen"),
    "43211903": ("touch screen monitor", "touchscreen monitor", "touch screen", "touchscreen"),
    "43222609": ("router",),
    "43222612": ("network switch", "ethernet switch", "port switch"),
    "43222640": ("wireless access point", "access point", "wifi ap"),
    "44103103": ("toner", "laser cartridge", "laser printer cartridge"),
    "44103105": ("ink cartridge", "inkjet cartridge"),
    "44121605": ("tape dispenser",),
    "44121613": ("staple remover",),
    "44121615": ("stapler",),
    "44121618": ("scissors",),
    "44121619": ("pencil sharpener",),
    "44121701": ("rollerball", "roller ball", "gel pen"),
    "44121704": ("ballpoint", "ball point", "ballpt", "stick pen"),
    "44121705": ("mechanical pencil",),
    "44121706": ("wooden pencil", "graphite pencil", "hb pencil"),
    "44121708": ("marker", "permanent marker", "dry erase marker"),
    "44121716": ("highlighter",),
    "44122101": ("rubber band",),
    "44122104": ("paper clip", "paperclip"),
    "44122105": ("binder clip", "bulldog clip"),
    "44122107": ("staples",),
    "46181500": ("safety vest", "hi-vis", "high visibility", "coverall", "work gloves", "nitrile gloves"),
    "46181804": ("goggles", "safety glasses"),
    "47131803": ("disinfectant",),
    "47131805": ("all purpose cleaner", "all-purpose cleaner", "general purpose cleaner", "multi-surface cleaner",
                 "surface spray", "surface cleaner"),
    "47131821": ("degreaser",),
    "47131824": ("glass cleaner", "window cleaner"),
    "47131829": ("toilet cleaner", "toilet bowl cleaner"),
}

# Accessories and fixtures named after the product they go with. They are removed before matching, so
# "mouse pad" doesn't match "mouse" and "desk lamp" (a light fixture) doesn't match "lamp" (a bulb).
NOT_THE_PRODUCT = ("mouse pad", "mouse mat", "monitor arm", "monitor mount", "desk lamp", "floor lamp")

# Longer keywords are more specific, so they outweigh short ones ("touch screen monitor" > "monitor").
def _weight(keyword: str) -> float:
    return 1.0 + 0.5 * (len(keyword.split()) - 1)


ABBREVIATION_EXPANSIONS = {
    "ASST": "assorted", "ASSTD": "assorted", "BALLPT": "ballpoint", "BLK": "black", "BLU": "blue",
    "CLR": "clear", "GRN": "green", "MED": "medium", "RTRCT": "retractable", "STD": "standard",
    "WHT": "white", "W/": "with", "W/O": "without",
}
_PACK_NOTATION = re.compile(r"^(\d+)/(PK|BX|CS)$", re.I)
_PACK_WORDS = {"PK": "pack", "BX": "box", "CS": "case"}
# All-caps words kept as written because they are acronyms, not shouting.
ACRONYMS = frozenset({"AA", "AAA", "AC", "DC", "DVD", "HD", "HDD", "HDMI", "IT", "LCD", "LED", "PC", "SSD", "USB", "UV"})


class BaselineProvider:
    name = "baseline"
    model = "keyword-baseline-v2"
    paid = False
    confidence_kind = "match_score"
    unspsc_prompt_version = "keywords-v2"
    description_prompt_version = "abbreviations-v1"

    def worst_case_usd(self, kind, item, options) -> Decimal:
        return Decimal(0)

    def price(self, usage) -> Decimal:
        return Decimal(0)

    def suggest_unspsc(self, item: ItemContext, options: list[CodeOption]) -> RawProposal:
        text = " " + re.sub(r"[^a-z0-9-]+", " ", f"{item.description} {item.short_name}".lower()) + " "
        for phrase in NOT_THE_PRODUCT:
            text = text.replace(f" {phrase} ", " ")
        scores: dict[str, tuple[float, list[str]]] = {}
        for option in options:
            hits = [k for k in KEYWORDS.get(option.code, ()) if f" {k} " in text]
            if hits:
                scores[option.code] = (sum(_weight(k) for k in hits), hits)
        if not scores:
            return RawProposal(None, 0.0, "No keyword from the accepted list's codes appears in the description.")
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1][0], kv[0]))
        best_code, (best, hits) = ranked[0]
        runner_up = ranked[1][1][0] if len(ranked) > 1 else 0.0
        # Strong when the best code has clear keyword support and no close competitor.
        score = min(1.0, best / 2.0) * (best / (best + runner_up))
        title = next(o.title for o in options if o.code == best_code)
        rationale = f"Matched {', '.join(repr(h) for h in hits)} to '{title}'."
        if runner_up:
            rationale += f" Competing code {ranked[1][0]} also matched, lowering the score."
        return RawProposal(best_code, round(score, 2), rationale)

    def clean_description(self, item: ItemContext) -> RawProposal:
        words = item.description.split()
        out, expanded = [], []
        for word in words:
            core = word.strip(",;")
            tail = word[len(core):] if word.endswith((",", ";")) else ""
            upper = core.upper()
            pack = _PACK_NOTATION.match(core)
            if upper in ABBREVIATION_EXPANSIONS:
                out.append(ABBREVIATION_EXPANSIONS[upper] + tail)
                expanded.append(core)
            elif pack:
                out.append(f"{_PACK_WORDS[pack.group(2).upper()]} of {pack.group(1)}{tail}")
                expanded.append(core)
            elif core.isalpha() and core.isupper() and len(core) > 1 and upper not in ACRONYMS:
                out.append(core.lower() + tail)  # an all-caps word such as PEN -> pen
            else:
                out.append(word)  # part numbers, acronyms such as USB, and normal words stay as they are
        cleaned = " ".join(out)
        cleaned = cleaned[:1].upper() + cleaned[1:]
        if cleaned == item.description:
            return RawProposal(None, 0.0, "No known abbreviation or all-caps word to rewrite.")
        score = 0.5 + 0.1 * min(len(expanded), 5)
        detail = f"Expanded {', '.join(expanded)}" if expanded else "Changed all-caps words to lower case"
        return RawProposal(cleaned, round(score, 2), detail + "; every number and part number kept.")
