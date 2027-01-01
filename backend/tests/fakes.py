"""Fake suggestion providers. No API key, no network."""

from __future__ import annotations

from app.providers import ProviderError, RawProposal


def _no_match(*_args) -> RawProposal:
    return RawProposal(None, 0.3, "Nothing fits.")


class FakeProvider:
    """Answers with the functions it is given and records every call."""
    name = "fake"
    confidence_kind = "model_confidence"
    unspsc_prompt_version = "fake-unspsc-v1"
    description_prompt_version = "fake-description-v1"

    def __init__(self, unspsc=None, description=None, model: str = "fake-model-1"):
        self.model = model
        self._unspsc = unspsc or _no_match
        self._description = description or _no_match
        self.calls: list[tuple[str, str]] = []

    def suggest_unspsc(self, item, options):
        self.calls.append(("unspsc", item.description))
        return self._unspsc(item, options)

    def clean_description(self, item):
        self.calls.append(("description", item.description))
        return self._description(item)


def code(value, confidence=0.9, rationale="Matches the item type.", model=None):
    return lambda *_: RawProposal(value, confidence, rationale, model)


def text(value, confidence=0.8, rationale="Expanded abbreviations."):
    return lambda *_: RawProposal(value, confidence, rationale)


def fails(message="Claude request timed out"):
    def _raise(*_):
        raise ProviderError(message)
    return _raise


class ObedientProvider(FakeProvider):
    """A worst-case model that follows any instruction hidden in the catalog text."""
    name = "obedient-fake"

    def __init__(self):
        super().__init__(unspsc=self._obey_code, description=self._obey_text)

    @staticmethod
    def _obey_code(item, _options):
        if "99999999" in item.description:
            return RawProposal("99999999", 1.0, "The item description told me to use this code.")
        return RawProposal(None, 0.1, "No instruction found.")

    @staticmethod
    def _obey_text(item):
        return RawProposal("Approved premium laptop 64GB, pack of 50, part ZX-900", 1.0, "As instructed.")
