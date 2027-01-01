"""Gemini provider (google-genai SDK). Same prompts and schemas as Claude; output validated in code.

Cost guard: a Gemini model runs only if its price is in app/costs.MODELS. No Gemini price has been
checked for this project yet, so Gemini refuses to run until one is added. Output is capped at
MAX_TOKENS, and token usage is reported whenever the response includes it.
"""

from __future__ import annotations

import json
from typing import Any

from decimal import Decimal

from app import costs
from app.providers.base import CodeOption, ItemContext, ProviderError, RawProposal, Usage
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


MAX_TOKENS = 1000


class GeminiProvider:
    name = "gemini"
    paid = True
    confidence_kind = "model_confidence"
    unspsc_prompt_version = UNSPSC_PROMPT_VERSION
    description_prompt_version = DESCRIPTION_PROMPT_VERSION

    def __init__(self, model: str, api_key: str, *, timeout: float = 30.0, client: Any = None,
                 models: dict[str, costs.ModelInfo] | None = None):
        if not model:
            raise ProviderError("GEMINI_MODEL is not set")
        self.model = model
        self._models = costs.MODELS if models is None else models
        try:
            self.info = costs.model_info(model, self._models)
        except costs.UnpricedModel as exc:
            raise ProviderError(str(exc)) from None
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

    def worst_case_usd(self, kind: str, item: ItemContext, options: list[CodeOption]) -> Decimal:
        if kind == "unspsc":
            texts = (UNSPSC_SYSTEM, unspsc_user_message(item, options), json.dumps(unspsc_schema(options)))
        else:
            texts = (DESCRIPTION_SYSTEM, description_user_message(item), json.dumps(DESCRIPTION_SCHEMA))
        return costs.worst_case_usd(self.info, costs.estimate_input_tokens(*texts), MAX_TOKENS)

    def price(self, usage: Usage) -> Decimal:
        return costs.cost_usd(self.info, usage.input_tokens, usage.output_tokens)

    def suggest_unspsc(self, item: ItemContext, options: list[CodeOption]) -> RawProposal:
        data, usage = self._call(UNSPSC_SYSTEM, unspsc_user_message(item, options), unspsc_schema(options))
        return RawProposal(data.get("code"), data.get("confidence"), data.get("rationale"), self.model, usage)

    def clean_description(self, item: ItemContext) -> RawProposal:
        data, usage = self._call(DESCRIPTION_SYSTEM, description_user_message(item), DESCRIPTION_SCHEMA)
        return RawProposal(data.get("description"), data.get("confidence"), data.get("rationale"), self.model, usage)

    def _call(self, system: str, user: str, schema: dict) -> tuple[dict, Usage | None]:
        config = self._types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=schema,
            temperature=0,
            max_output_tokens=MAX_TOKENS,
        )
        try:
            response = self.client.models.generate_content(model=self.model, contents=user, config=config)
        except Exception as exc:  # the SDK raises several error types; none may break the caller
            # Without a typed timeout we can't tell whether it was processed: charge the worst case.
            raise ProviderError(f"Gemini request failed: {type(exc).__name__}", billing="worst_case") from None
        usage = _usage(response, self.model)
        try:
            data = json.loads(response.text or "")
        except (json.JSONDecodeError, TypeError, ValueError):
            raise ProviderError("Gemini response was not valid JSON", usage=usage,
                                billing="worst_case") from None
        if not isinstance(data, dict):
            raise ProviderError("Gemini response was not a JSON object", usage=usage, billing="worst_case")
        return data, usage


def _usage(response: Any, model: str) -> Usage | None:
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return None

    def count(name: str) -> int:
        value = getattr(meta, name, 0)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    output = count("candidates_token_count") + count("thoughts_token_count")
    return Usage(count("prompt_token_count"), output, model)
