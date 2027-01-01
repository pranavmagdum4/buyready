"""The one interface every suggestion provider implements.

Providers return *raw, untrusted* output. Nothing a provider returns is trusted: app.suggestions
validates every field (code on the accepted list, confidence range, preservation check) in code.
Paid providers also report token usage, and app.suggestions turns it into cost against the budget.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    model: str | None = None  # the model that actually answered


class ProviderError(Exception):
    """A provider could not produce an answer: timeout, missing key, API error, unreadable response.

    billing says what to charge to the budget: "usage" (the response reported tokens), "worst_case"
    (the request may have been processed, for example a timeout) or "none" (rejected before processing).

    fatal=True means every later call would fail the same way (bad credentials, a malformed request, an
    unknown model, a rate limit), so the run stops instead of trying the next item.
    """

    def __init__(self, message: str, *, usage: Usage | None = None, billing: str = "none", outcome: str = "error",
                 fatal: bool = False):
        super().__init__(message)
        self.usage = usage
        self.billing = "usage" if usage is not None else billing
        self.outcome = outcome
        self.fatal = fatal


@dataclass(frozen=True)
class ItemContext:
    """The catalog fields sent to a provider. All of them are supplier-written, untrusted text."""
    description: str
    short_name: str
    manufacturer: str
    manufacturer_part_id: str
    uom: str
    current_unspsc_code: str

    def as_data(self) -> dict[str, str]:
        return {
            "description": self.description,
            "short_name": self.short_name,
            "manufacturer": self.manufacturer,
            "manufacturer_part_id": self.manufacturer_part_id,
            "unit_of_measure": self.uom,
            "current_unspsc_code": self.current_unspsc_code,
        }


@dataclass(frozen=True)
class CodeOption:
    code: str
    title: str


@dataclass
class RawProposal:
    """What a provider answered. `value` None means "no match". Every field is unvalidated."""
    value: Any
    confidence: Any
    rationale: Any
    model: str | None = None  # the model that actually answered, if different from the configured one
    usage: Usage | None = None


class SuggestionProvider(Protocol):
    name: str
    model: str
    paid: bool                # True when calls cost money: the cost guard applies
    confidence_kind: str      # "match_score" (baseline heuristic) or "model_confidence" (LLM self-report)
    unspsc_prompt_version: str
    description_prompt_version: str

    def suggest_unspsc(self, item: ItemContext, options: list[CodeOption]) -> RawProposal: ...

    def clean_description(self, item: ItemContext) -> RawProposal: ...

    def worst_case_usd(self, kind: str, item: ItemContext, options: list[CodeOption]) -> Decimal:
        """Upper bound on the cost of one call. Free providers return 0."""
        ...

    def price(self, usage: Usage) -> Decimal:
        """Estimated cost of a call from its reported usage. Free providers return 0."""
        ...
