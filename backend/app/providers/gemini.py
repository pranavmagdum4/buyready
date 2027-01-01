"""Gemini provider (google-genai SDK). Same prompts and schemas as Claude; output validated in code."""

from __future__ import annotations

import json
from typing import Any

from app.providers.base import CodeOption, ItemContext, ProviderError, RawProposal
from app.providers.prompts import (
    DESCRIPTION_PROMPT_VERSION,
    DESCRIPTION_SCHEMA,
    DESCRIPTION_SYSTEM,
    UNSPSC_PROMPT_VERSION,
    UNSPSC_SYSTEM,
    description_user_message,
    unspsc_schema,
    unspsc_user_message,
)


class GeminiProvider:
    name = "gemini"
    confidence_kind = "model_confidence"
    unspsc_prompt_version = UNSPSC_PROMPT_VERSION
    description_prompt_version = DESCRIPTION_PROMPT_VERSION

    def __init__(self, model: str, api_key: str, *, timeout: float = 30.0, client: Any = None):
        if not model:
            raise ProviderError("GEMINI_MODEL is not set")
        self.model = model
        from google.genai import types

        self._types = types
        if client is not None:
            self.client = client
        else:
            if not api_key:
                raise ProviderError("GEMINI_API_KEY is not set")
            from google import genai

            # HttpOptions.timeout is in milliseconds.
            self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout * 1000)))

    def suggest_unspsc(self, item: ItemContext, options: list[CodeOption]) -> RawProposal:
        data = self._call(UNSPSC_SYSTEM, unspsc_user_message(item, options), unspsc_schema(options))
        return RawProposal(data.get("code"), data.get("confidence"), data.get("rationale"), self.model)

    def clean_description(self, item: ItemContext) -> RawProposal:
        data = self._call(DESCRIPTION_SYSTEM, description_user_message(item), DESCRIPTION_SCHEMA)
        return RawProposal(data.get("description"), data.get("confidence"), data.get("rationale"), self.model)

    def _call(self, system: str, user: str, schema: dict) -> dict:
        config = self._types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=schema,
            temperature=0,
        )
        try:
            response = self.client.models.generate_content(model=self.model, contents=user, config=config)
        except Exception as exc:  # the SDK raises several error types; none may break the caller
            raise ProviderError(f"Gemini request failed: {type(exc).__name__}") from None
        try:
            data = json.loads(response.text or "")
        except (json.JSONDecodeError, TypeError, ValueError):
            raise ProviderError("Gemini response was not valid JSON") from None
        if not isinstance(data, dict):
            raise ProviderError("Gemini response was not a JSON object")
        return data
