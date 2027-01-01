"""Claude provider (Anthropic Python SDK).

Cost guard settings: Claude Haiku 5.5 by default, low effort, max_tokens 1000 (thinking counts towards
it), no SDK retries. Hitting max_tokens or a refusal is a provider error; nothing retries automatically.
Server-side refusal fallbacks are sent only to models that support them (not Haiku 5.5), and
ANTHROPIC_FALLBACKS=off turns them off. Token usage is reported for every response, failed or not.
The API key is never read, logged or included in an error message by this module; the SDK reads it
from the environment or from an `ant auth login` profile.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any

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

DEFAULT_MODEL = "claude-haiku-5-5"
MAX_TOKENS = 1000
EFFORT = "low"


class ClaudeProvider:
    name = "claude"
    paid = True
    confidence_kind = "model_confidence"
    unspsc_prompt_version = UNSPSC_PROMPT_VERSION
    description_prompt_version = DESCRIPTION_PROMPT_VERSION

    def __init__(self, model: str = DEFAULT_MODEL, *, timeout: float = 30.0, fallbacks: bool = True,
                 client: Any = None, models: dict[str, costs.ModelInfo] | None = None):
        self.model = model or DEFAULT_MODEL
        self._models = costs.MODELS if models is None else models
        try:
            self.info = costs.model_info(self.model, self._models)  # refuse a model with no price
        except costs.UnpricedModel as exc:
            raise ProviderError(str(exc)) from None
        self.fallbacks = fallbacks and self.info.server_fallbacks
        import anthropic  # imported here so the baseline works without the package configured

        self._anthropic = anthropic
        if client is not None:
            self.client = client
        else:
            try:
                self.client = anthropic.Anthropic(timeout=timeout, max_retries=0)
            except anthropic.AnthropicError:
                raise ProviderError("Claude client could not be created: no credentials configured") from None

    # --- cost ---------------------------------------------------------------------

    def _messages(self, kind: str, item: ItemContext, options: list[CodeOption]) -> tuple[str, str, dict]:
        if kind == "unspsc":
            return UNSPSC_SYSTEM, unspsc_user_message(item, options), unspsc_schema(options)
        return DESCRIPTION_SYSTEM, description_user_message(item), DESCRIPTION_SCHEMA

    def worst_case_usd(self, kind: str, item: ItemContext, options: list[CodeOption]) -> Decimal:
        system, user, schema = self._messages(kind, item, options)
        tokens = costs.estimate_input_tokens(system, user, json.dumps(schema))
        worst = costs.worst_case_usd(self.info, tokens, MAX_TOKENS)
        if self.fallbacks:
            # A declined request can be re-run on another model: bound it by the dearest priced model.
            dearest = max(self._models.values(), key=lambda m: m.output_per_mtok)
            worst += costs.worst_case_usd(dearest, tokens, MAX_TOKENS)
        return worst

    def price(self, usage: Usage) -> Decimal:
        info = self._models.get(usage.model or self.model)
        if info is None:  # a fallback model we have no price for: charge the dearest known price
            info = max(self._models.values(), key=lambda m: m.output_per_mtok)
        return costs.cost_usd(info, usage.input_tokens, usage.output_tokens)

    # --- calls --------------------------------------------------------------------

    def suggest_unspsc(self, item: ItemContext, options: list[CodeOption]) -> RawProposal:
        data, usage = self._call(*self._messages("unspsc", item, options))
        return RawProposal(data.get("code"), data.get("confidence"), data.get("rationale"), usage.model, usage)

    def clean_description(self, item: ItemContext) -> RawProposal:
        data, usage = self._call(*self._messages("description", item, []))
        return RawProposal(data.get("description"), data.get("confidence"), data.get("rationale"), usage.model, usage)

    def _call(self, system: str, user: str, schema: dict) -> tuple[dict, Usage]:
        anthropic = self._anthropic
        request = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": schema}},
        }
        try:
            if self.fallbacks:
                response = self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **request)
            else:
                response = self.client.messages.create(**request)
        except anthropic.APITimeoutError:
            # The request may still have been processed and billed: charge the worst case.
            raise ProviderError("Claude request timed out", billing="worst_case", outcome="timeout") from None
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            raise ProviderError("Claude authentication failed: check ANTHROPIC_API_KEY or `ant auth login`",
                                outcome="auth_error", fatal=True) from None
        except anthropic.RateLimitError:
            raise ProviderError("Claude rate limit reached; try again later", outcome="rate_limited",
                                fatal=True) from None
        except (anthropic.BadRequestError, anthropic.NotFoundError, anthropic.UnprocessableEntityError) as exc:
            raise ProviderError(f"Claude rejected the request ({exc.status_code}): {_api_message(exc)}",
                                outcome="bad_request", fatal=True) from None
        except anthropic.APIStatusError as exc:
            raise ProviderError(f"Claude API error {exc.status_code}") from None
        except anthropic.APIConnectionError:
            raise ProviderError("Could not reach the Claude API", billing="worst_case", outcome="timeout") from None
        except anthropic.AnthropicError as exc:
            raise ProviderError(f"Claude request failed ({type(exc).__name__})") from None

        usage = _usage(response, self.model)
        if response.stop_reason == "max_tokens":
            raise ProviderError(f"Claude hit the {MAX_TOKENS}-token limit before answering; not retried",
                                usage=usage, outcome="max_tokens")
        if response.stop_reason == "refusal":
            raise ProviderError("Claude declined this request", usage=usage, outcome="refused")
        if response.stop_reason != "end_turn":  # schema_enforcement_failed and anything unexpected
            raise ProviderError(f"Claude returned no usable output (stop reason: {response.stop_reason})", usage=usage)
        text = next((b.text for b in reversed(response.content) if b.type == "text"), None)
        try:
            data = json.loads(text or "")
        except json.JSONDecodeError:
            raise ProviderError("Claude response was not valid JSON", usage=usage) from None
        if not isinstance(data, dict):
            raise ProviderError("Claude response was not a JSON object", usage=usage)
        return data, usage


def _usage(response: Any, model: str) -> Usage:
    u = getattr(response, "usage", None)

    def count(name: str) -> int:
        value = getattr(u, name, 0)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    # Cache reads and writes are charged at the full input rate: an over-estimate, never an under-estimate.
    input_tokens = count("input_tokens") + count("cache_creation_input_tokens") + count("cache_read_input_tokens")
    served = getattr(response, "model", None)
    return Usage(input_tokens, count("output_tokens"), served if isinstance(served, str) and served else model)


def _api_message(exc: Any) -> str:
    """The API's own error message, shortened, with anything that looks like a key removed."""
    body = getattr(exc, "body", None)
    message = body.get("error", {}).get("message") if isinstance(body, dict) else None
    text = str(message or type(exc).__name__)
    return re.sub(r"sk-ant-\S+", "[redacted]", text)[:200]
