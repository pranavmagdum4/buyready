"""Claude provider (Anthropic Python SDK).

Structured JSON output is requested, but the output is still validated in code afterwards.
The request runs at low effort: choosing from a fixed list is a classification task. Server-side
refusal fallbacks are on by default (ANTHROPIC_FALLBACKS=off turns them off), so a declined
request is re-run on another model; the model that actually answered is recorded.
"""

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

DEFAULT_MODEL = "claude-opus-5-6"


class ClaudeProvider:
    name = "claude"
    confidence_kind = "model_confidence"
    unspsc_prompt_version = UNSPSC_PROMPT_VERSION
    description_prompt_version = DESCRIPTION_PROMPT_VERSION

    def __init__(self, model: str = DEFAULT_MODEL, *, timeout: float = 30.0, fallbacks: bool = True,
                 client: Any = None):
        self.model = model or DEFAULT_MODEL
        self.fallbacks = fallbacks
        import anthropic  # imported here so the baseline works without the package configured

        self._anthropic = anthropic
        if client is not None:
            self.client = client
        else:
            try:
                # Credentials resolve from the environment: ANTHROPIC_API_KEY or an `ant auth login` profile.
                self.client = anthropic.Anthropic(timeout=timeout, max_retries=2)
            except anthropic.AnthropicError as exc:
                raise ProviderError(f"Claude client could not be created: {exc}") from None

    def suggest_unspsc(self, item: ItemContext, options: list[CodeOption]) -> RawProposal:
        data, model = self._call(UNSPSC_SYSTEM, unspsc_user_message(item, options), unspsc_schema(options))
        return RawProposal(data.get("code"), data.get("confidence"), data.get("rationale"), model)

    def clean_description(self, item: ItemContext) -> RawProposal:
        data, model = self._call(DESCRIPTION_SYSTEM, description_user_message(item), DESCRIPTION_SCHEMA)
        return RawProposal(data.get("description"), data.get("confidence"), data.get("rationale"), model)

    def _call(self, system: str, user: str, schema: dict) -> tuple[dict, str]:
        anthropic = self._anthropic
        request = {
            "model": self.model,
            "max_tokens": 4000,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        }
        try:
            if self.fallbacks:
                response = self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **request)
            else:
                response = self.client.messages.create(**request)
        except anthropic.APITimeoutError:
            raise ProviderError("Claude request timed out") from None
        except anthropic.AuthenticationError:
            raise ProviderError("Claude authentication failed: check ANTHROPIC_API_KEY or `ant auth login`") from None
        except anthropic.RateLimitError:
            raise ProviderError("Claude rate limit reached; try again later") from None
        except anthropic.APIStatusError as exc:
            raise ProviderError(f"Claude API error {exc.status_code}") from None
        except anthropic.APIConnectionError:
            raise ProviderError("Could not reach the Claude API") from None
        except anthropic.AnthropicError as exc:  # for example, no credentials configured
            raise ProviderError(f"Claude request failed: {exc}") from None

        if response.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed
            raise ProviderError(f"Claude returned no usable output (stop reason: {response.stop_reason})")
        text = next((b.text for b in reversed(response.content) if b.type == "text"), None)
        try:
            data = json.loads(text or "")
        except json.JSONDecodeError:
            raise ProviderError("Claude response was not valid JSON") from None
        if not isinstance(data, dict):
            raise ProviderError("Claude response was not a JSON object")
        return data, getattr(response, "model", None) or self.model
