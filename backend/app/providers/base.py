"""The one interface every suggestion provider implements.

Providers return *raw, untrusted* output. Nothing a provider returns is trusted: app.suggestions
validates every field (code on the accepted list, confidence range, preservation check) in code.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class ProviderError(Exception):
    """A provider could not produce an answer: timeout, missing key, API error, unreadable response."""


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


class SuggestionProvider(Protocol):
    name: str
    model: str
    confidence_kind: str  # "match_score" (baseline heuristic) or "model_confidence" (LLM self-report)
    unspsc_prompt_version: str
    description_prompt_version: str

    def suggest_unspsc(self, item: ItemContext, options: list[CodeOption]) -> RawProposal: ...

    def clean_description(self, item: ItemContext) -> RawProposal: ...
