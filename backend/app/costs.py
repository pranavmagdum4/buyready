"""LLM cost guard: model prices, per-call cost, worst-case estimates and the total budget.

All money is Decimal. Prices are per million tokens, in USD, from the provider's public pricing page.
A model that is not in MODELS cannot run: there is no way to bound its cost.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from typing import Any
from decimal import ROUND_UP, Decimal

PRICES_CHECKED_ON = "2027-01-01"
PRICES_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"
MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class ModelInfo:
    input_per_mtok: Decimal
    output_per_mtok: Decimal
    server_fallbacks: bool = False          # supports the server-side refusal fallback parameter
    long_prompt_threshold: int | None = None  # above this many input tokens the long-prompt prices apply
    long_input_per_mtok: Decimal | None = None
    long_output_per_mtok: Decimal | None = None


MODELS: dict[str, ModelInfo] = {
    # No server-side refusal fallback for Haiku 5.5: a refusal is handled as a provider error.
    "claude-haiku-5-5": ModelInfo(Decimal("0.10"), Decimal("0.50"), server_fallbacks=False,
                                  long_prompt_threshold=100_000,
                                  long_input_per_mtok=Decimal("0.50"), long_output_per_mtok=Decimal("2.50")),
    "claude-sonnet-5-6": ModelInfo(Decimal("2"), Decimal("10"), server_fallbacks=True),
    "claude-opus-5-6": ModelInfo(Decimal("4"), Decimal("20"), server_fallbacks=True),
}

# Prompt size is estimated before a call, so it is over-estimated on purpose: 2.5 characters per token
# (real text averages more), plus a fixed allowance for message framing and the output schema.
CHARS_PER_TOKEN = Decimal("2.5")
FRAMING_TOKENS = 400
DEFAULT_BUDGET_USD = Decimal("0.50")


class UnpricedModel(Exception):
    pass


def model_info(model: str, models: dict[str, ModelInfo] | None = None) -> ModelInfo:
    table = MODELS if models is None else models
    if model not in table:
        raise UnpricedModel(f"No price configured for model '{model}'. Add it to app/costs.py "
                            f"(prices checked {PRICES_CHECKED_ON}) before using it")
    return table[model]


def _rates(info: ModelInfo, input_tokens: int) -> tuple[Decimal, Decimal]:
    if info.long_prompt_threshold is not None and input_tokens > info.long_prompt_threshold:
        return info.long_input_per_mtok, info.long_output_per_mtok
    return info.input_per_mtok, info.output_per_mtok


def cost_usd(info: ModelInfo, input_tokens: int, output_tokens: int) -> Decimal:
    rate_in, rate_out = _rates(info, input_tokens)
    return (Decimal(input_tokens) * rate_in + Decimal(output_tokens) * rate_out) / MILLION


def estimate_input_tokens(*texts: str) -> int:
    chars = sum(len(t) for t in texts)
    return int((Decimal(chars) / CHARS_PER_TOKEN).to_integral_value(ROUND_UP)) + FRAMING_TOKENS


def worst_case_usd(info: ModelInfo, input_tokens: int, max_output_tokens: int) -> Decimal:
    return cost_usd(info, input_tokens, max_output_tokens)


def money(value: Decimal) -> str:
    """USD to 6 decimal places, rounded up: a cost guard never under-reports."""
    return str(value.quantize(Decimal("0.000001"), rounding=ROUND_UP))


# --- budget -----------------------------------------------------------------------


def budget_usd() -> Decimal:
    raw = os.getenv("LLM_BUDGET_USD", "").strip()
    if not raw:
        return DEFAULT_BUDGET_USD
    try:
        value = Decimal(raw)
    except ArithmeticError:
        return Decimal(0)  # an unreadable budget allows nothing rather than everything
    return value if value.is_finite() and value > 0 else Decimal(0)


def spent_usd(conn: sqlite3.Connection) -> Decimal:
    """Everything charged to the budget so far. Stored in the database, so it survives restarts."""
    return sum((Decimal(r["counted_usd"]) for r in conn.execute("SELECT counted_usd FROM llm_calls")), Decimal(0))


def budget_status(conn: sqlite3.Connection) -> dict[str, str]:
    budget, spent = budget_usd(), spent_usd(conn)
    return {"budget_usd": money(budget), "spent_usd": money(spent), "remaining_usd": money(max(budget - spent, Decimal(0)))}


# --- carrying spend between databases -----------------------------------------------------------

_CALL_COLUMNS = ("ts", "kind", "provider", "model", "served_model", "outcome", "billing", "input_tokens",
                 "output_tokens", "estimated_cost_usd", "worst_case_usd", "counted_usd", "error")


def db_id(conn: sqlite3.Connection) -> str:
    return conn.execute("SELECT value FROM meta WHERE key = 'db_id'").fetchone()[0]


def import_calls(source: Any, target: Any) -> dict[str, Any]:
    """Copy paid-call records from one database into another so the total budget stays correct.

    Used after a run in a temporary database (a smoke test or an eval). Each call keeps its origin, so
    importing twice, or copying calls back to the database they came from, never counts them twice.
    Catalog and item references are dropped: they point into the other database.
    """
    with source.connect() as src:
        source_id = db_id(src)
        rows = [dict(r) for r in src.execute("SELECT * FROM llm_calls ORDER BY id")]
    imported, skipped, counted = 0, 0, Decimal(0)
    with target.connect() as dst:
        target_id = db_id(dst)
        for row in rows:
            origin = row["origin"] or f"{source_id}:{row['id']}"
            if origin.startswith(f"{target_id}:") or dst.execute(
                    "SELECT 1 FROM llm_calls WHERE origin = ?", (origin,)).fetchone():
                skipped += 1
                continue
            dst.execute(f"INSERT INTO llm_calls ({', '.join(_CALL_COLUMNS)}, origin)"
                        f" VALUES ({', '.join('?' for _ in _CALL_COLUMNS)}, ?)",
                        (*[row[c] for c in _CALL_COLUMNS], origin))
            imported += 1
            counted += Decimal(row["counted_usd"])
        status = budget_status(dst)
    return {"imported": imported, "skipped": skipped, "imported_usd": money(counted), **status}
