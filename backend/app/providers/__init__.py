"""Suggestion providers behind one interface: baseline (default, offline), Claude, Gemini."""

from __future__ import annotations

import os

from app.providers.base import CodeOption, ItemContext, ProviderError, RawProposal, SuggestionProvider, Usage

__all__ = ["CodeOption", "ItemContext", "ProviderError", "RawProposal", "SuggestionProvider", "Usage",
           "provider_from_env"]


def provider_from_env() -> SuggestionProvider:
    """Build the provider named by LLM_PROVIDER. Raises ProviderError if it can't be configured."""
    name = os.getenv("LLM_PROVIDER", "baseline").strip().lower()
    if name == "baseline":
        from app.providers.baseline import BaselineProvider
        return BaselineProvider()
    if name == "claude":
        from app.providers.claude import ClaudeProvider
        return ClaudeProvider(os.getenv("ANTHROPIC_MODEL", ""),
                              fallbacks=os.getenv("ANTHROPIC_FALLBACKS", "default").lower() != "off")
    if name == "gemini":
        from app.providers.gemini import GeminiProvider
        return GeminiProvider(os.getenv("GEMINI_MODEL", ""), os.getenv("GEMINI_API_KEY", ""))
    raise ProviderError(f"Unknown LLM_PROVIDER '{name}'. Use baseline, claude or gemini")
