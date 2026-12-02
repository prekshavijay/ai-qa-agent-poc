"""Anthropic (Claude) adapter behind LLMClient.

Uses the official `anthropic` SDK. When the caller passes `response_model`
(a Pydantic model), the request uses structured outputs, so the reply is
JSON that matches that model. The services still check the reply against
their deterministic draft before trusting it.

Error mapping, so agents keep their existing fallback behavior:
- missing or rejected credentials -> LLMNotConfiguredError
- network, timeout, rate limit, server errors, refusals, truncated or
  unparseable output -> LLMProviderError (an OSError; agents fall back to
  the deterministic draft)
"""

from __future__ import annotations

from typing import Any, List, Optional, Tuple, Type

import anthropic
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.core.logging import get_logger
from app.integrations.llm.base import (
    LLMClient,
    LLMMessage,
    LLMNotConfiguredError,
    LLMProviderError,
    LLMResponse,
)

logger = get_logger(__name__)

ANTHROPIC_PROVIDER_NAME = "anthropic"
DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-5"
DEFAULT_MAX_TOKENS = 16000
DEFAULT_EFFORT = "medium"
# Server-side refusal fallback: if the model declines, the API re-runs the
# request on a fallback model chosen by refusal category, inside the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _split_messages(messages: List[LLMMessage]) -> Tuple[Optional[str], List[dict]]:
    """Anthropic takes the system prompt separately from the turns."""
    system_parts = [m.content for m in messages if m.role == "system"]
    turns = [
        {"role": m.role, "content": m.content}
        for m in messages
        if m.role in ("user", "assistant")
    ]
    if not turns or turns[0]["role"] != "user":
        raise ValueError("Anthropic requests must start with a user message.")
    return ("\n\n".join(system_parts) or None), turns


class AnthropicLLMClient(LLMClient):
    """Claude via the official SDK, with structured outputs when requested."""

    provider_name = ANTHROPIC_PROVIDER_NAME

    def __init__(self, client: Optional[Any] = None) -> None:
        # `client` lets tests inject a fake SDK client.
        self._client = client
        self._model = (settings.llm_model or "").strip() or DEFAULT_ANTHROPIC_MODEL

    def _sdk(self) -> Any:
        if self._client is None:
            api_key = (settings.llm_api_key or "").strip() or None
            try:
                # Without LLM_API_KEY the SDK resolves ANTHROPIC_API_KEY or an
                # `ant auth login` profile on its own.
                self._client = anthropic.AsyncAnthropic(
                    api_key=api_key,
                    timeout=float(settings.llm_timeout_seconds),
                    max_retries=2,
                )
            except anthropic.AnthropicError as exc:
                raise LLMNotConfiguredError(
                    f"Anthropic client could not be created: {exc}"
                ) from exc
        return self._client

    async def complete(
        self,
        messages: List[LLMMessage],
        *,
        model: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: Optional[int] = None,
        response_model: Optional[Type[BaseModel]] = None,
        effort: Optional[str] = None,
        **kwargs: Any,
    ) -> LLMResponse:
        # Current Claude models reject sampling parameters; depth is set by effort.
        del temperature, kwargs
        system, turns = _split_messages(messages)
        model_id = model or self._model
        request: dict = {
            "model": model_id,
            "max_tokens": max_tokens or DEFAULT_MAX_TOKENS,
            "messages": turns,
            "output_config": {"effort": effort or DEFAULT_EFFORT},
            "betas": [FALLBACK_BETA],
            "fallbacks": "default",
        }
        if system:
            request["system"] = system
        if response_model is not None:
            request["output_format"] = response_model

        try:
            response = await self._sdk().beta.messages.parse(**request)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise LLMNotConfiguredError(f"Anthropic rejected the credentials: {exc}") from exc
        except anthropic.CredentialsError as exc:
            raise LLMNotConfiguredError(f"No Anthropic credentials found: {exc}") from exc
        except anthropic.APITimeoutError as exc:
            raise LLMProviderError(f"Anthropic request timed out: {exc}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMProviderError(f"Anthropic could not be reached: {exc}") from exc
        except anthropic.RateLimitError as exc:
            raise LLMProviderError(f"Anthropic rate limit reached: {exc}") from exc
        except anthropic.BadRequestError as exc:
            # A 400 means this adapter built a bad request; log it loudly.
            logger.error("Anthropic rejected the request (400): %s", exc)
            raise LLMProviderError(f"Anthropic rejected the request: {exc}") from exc
        except anthropic.APIStatusError as exc:
            raise LLMProviderError(
                f"Anthropic returned HTTP {exc.status_code}: {exc}"
            ) from exc
        except ValidationError as exc:
            raise LLMProviderError(
                f"Anthropic output did not match {response_model.__name__}: {exc}"
            ) from exc

        request_id = getattr(response, "_request_id", None)
        if response.stop_reason == "refusal":
            category = getattr(getattr(response, "stop_details", None), "category", None)
            raise LLMProviderError(
                f"Anthropic declined the request (category={category}, request_id={request_id})"
            )
        if response.stop_reason == "max_tokens":
            raise LLMProviderError(
                f"Anthropic output was cut off at max_tokens (request_id={request_id})"
            )

        text = "".join(block.text for block in response.content if block.type == "text")
        if not text.strip():
            raise LLMProviderError(f"Anthropic returned no text (request_id={request_id})")

        usage = getattr(response, "usage", None)
        logger.info(
            "Anthropic call model=%s served_by=%s request_id=%s input_tokens=%s output_tokens=%s",
            model_id,
            response.model,
            request_id,
            getattr(usage, "input_tokens", None),
            getattr(usage, "output_tokens", None),
        )
        return LLMResponse(
            content=text,
            model=response.model,
            provider=ANTHROPIC_PROVIDER_NAME,
            raw={
                "request_id": request_id,
                "stop_reason": response.stop_reason,
                "input_tokens": getattr(usage, "input_tokens", None),
                "output_tokens": getattr(usage, "output_tokens", None),
                "external_call": True,
            },
        )

    async def is_available(self) -> bool:
        """True when credentials can be resolved. Makes no network call."""
        try:
            self._sdk()
        except LLMNotConfiguredError:
            return False
        return True
