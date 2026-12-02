"""Anthropic adapter: request shape, response handling, and error mapping.

Uses a fake SDK client, so no network access or API key is needed.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import anthropic
import httpx2
import pytest

from app.agents.requirement_analysis_agent import RequirementAnalysisAgent
from app.integrations.llm.anthropic_client import (
    DEFAULT_ANTHROPIC_MODEL,
    FALLBACK_BETA,
    AnthropicLLMClient,
)
from app.integrations.llm.base import LLMMessage, LLMNotConfiguredError, LLMProviderError
from app.schemas.requirements import RequirementAnalysisResponse, StoryInput

MESSAGES = [
    LLMMessage(role="system", content="Return JSON only."),
    LLMMessage(role="user", content='{"task": "x"}'),
]


def _response(text: str = '{"ok": true}', stop_reason: str = "end_turn", **extra) -> Any:
    response = SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
        stop_reason=stop_reason,
        stop_details=extra.get("stop_details"),
        model=extra.get("model", DEFAULT_ANTHROPIC_MODEL),
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
    )
    response._request_id = "req_test"
    return response


class FakeSDK:
    def __init__(self, result: Any = None, error: Optional[BaseException] = None) -> None:
        self.calls: List[Dict[str, Any]] = []
        self._result = result if result is not None else _response()
        self._error = error
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    async def _parse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._result


def _run(coro):
    return asyncio.run(coro)


def _http_error(cls, status: int):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(status, request=request, json={"error": {"message": "x"}})
    return cls("boom", response=response, body=None)


def test_request_shape_uses_system_effort_fallbacks_and_no_temperature() -> None:
    sdk = FakeSDK()
    result = _run(
        AnthropicLLMClient(client=sdk).complete(
            MESSAGES, temperature=0.0, response_model=RequirementAnalysisResponse
        )
    )
    call = sdk.calls[0]
    assert call["model"] == DEFAULT_ANTHROPIC_MODEL
    assert call["system"] == "Return JSON only."
    assert call["messages"] == [{"role": "user", "content": '{"task": "x"}'}]
    assert call["output_config"] == {"effort": "medium"}
    assert call["output_format"] is RequirementAnalysisResponse
    assert call["betas"] == [FALLBACK_BETA] and call["fallbacks"] == "default"
    assert "temperature" not in call
    assert result.content == '{"ok": true}'  # thinking blocks are skipped
    assert result.provider == "anthropic"
    assert result.raw["request_id"] == "req_test"


@pytest.mark.parametrize(
    "error, expected",
    [
        (_http_error(anthropic.AuthenticationError, 401), LLMNotConfiguredError),
        (_http_error(anthropic.PermissionDeniedError, 403), LLMNotConfiguredError),
        (_http_error(anthropic.RateLimitError, 429), LLMProviderError),
        (_http_error(anthropic.InternalServerError, 500), LLMProviderError),
        (_http_error(anthropic.BadRequestError, 400), LLMProviderError),
        (anthropic.APITimeoutError(request=httpx2.Request("POST", "https://x")), LLMProviderError),
        (anthropic.APIConnectionError(request=httpx2.Request("POST", "https://x")), LLMProviderError),
    ],
)
def test_sdk_errors_are_mapped(error: BaseException, expected: type) -> None:
    with pytest.raises(expected):
        _run(AnthropicLLMClient(client=FakeSDK(error=error)).complete(MESSAGES))


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_refusal_and_truncation_raise_provider_error(stop_reason: str) -> None:
    sdk = FakeSDK(result=_response(stop_reason=stop_reason))
    with pytest.raises(LLMProviderError):
        _run(AnthropicLLMClient(client=sdk).complete(MESSAGES))


def test_provider_error_is_an_oserror_so_agents_fall_back() -> None:
    assert issubclass(LLMProviderError, OSError)


def test_agent_falls_back_to_draft_when_anthropic_fails() -> None:
    story = StoryInput(
        title="Reset password",
        acceptance_criteria=["The reset link expires after 30 minutes."],
    )
    failing = AnthropicLLMClient(client=FakeSDK(error=_http_error(anthropic.RateLimitError, 429)))
    result = _run(RequirementAnalysisAgent(llm_client=failing).analyze(story))
    assert result.provider == "unavailable"
    assert result.functional_requirements  # the deterministic draft


def test_agent_uses_valid_structured_reply() -> None:
    story = StoryInput(
        title="Reset password",
        acceptance_criteria=["The reset link expires after 30 minutes."],
    )
    agent = RequirementAnalysisAgent()
    draft = agent._service.build_draft(story)  # noqa: SLF001 - reuse the real draft as the reply
    sdk = FakeSDK(result=_response(text=json.dumps(draft.model_dump(mode="json"))))
    result = _run(
        RequirementAnalysisAgent(llm_client=AnthropicLLMClient(client=sdk)).analyze(story)
    )
    assert result.provider == "anthropic"
    assert [r.requirement_id for r in result.functional_requirements] == [
        r.requirement_id for r in draft.functional_requirements
    ]
