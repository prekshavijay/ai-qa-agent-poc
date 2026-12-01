"""Story refinement: reviewers, grounding, resolver, apply/discard, fallbacks."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, List, Optional

from fastapi.testclient import TestClient

from app.agents.story_refinement_agent import StoryRefinementAgent
from app.integrations.llm.base import LLMClient, LLMMessage, LLMProviderError, LLMResponse
from app.main import app
from app.schemas.refinement import ResolverOutput, ReviewerOutput, StoryText
from app.services.story_refinement_service import find_assumptions

client = TestClient(app)

VAGUE_STORY = {
    "title": "Fast checkout",
    "description": "As a shopper, I want checkout to be fast so that I finish my order.",
    "acceptance_criteria": [
        "The checkout page should load quickly.",
        "The shopper can pay with a saved card.",
    ],
}


def _analyzed(story: Optional[dict] = None) -> str:
    story_id = f"STORY-{uuid.uuid4().hex[:8]}"
    body = dict(story or VAGUE_STORY, story_id=story_id)
    assert client.post("/api/requirements/analyze", json=body).status_code == 200
    return story_id


def _refine(story_id: str) -> dict:
    response = client.post(f"/api/stories/{story_id}/refinements")
    assert response.status_code == 200, response.text
    return response.json()


# ── rule-based path (mock provider, the test default) ─────────────────────


def test_rule_based_refinement_finds_grounded_issues() -> None:
    story_id = _analyzed()
    ref = _refine(story_id)

    assert ref["provider"] == "mock"
    assert ref["status"] == "proposed"
    assert ref["base_analysis_version"] == 1
    assert {r["reviewer"] for r in ref["reviewers"]} == {
        "ambiguity", "testability", "completeness", "scope"
    }
    assert all(r["status"] == "completed" for r in ref["reviewers"])

    corpus = " ".join([VAGUE_STORY["title"], VAGUE_STORY["description"], *VAGUE_STORY["acceptance_criteria"]])
    assert ref["findings"], "the vague story should produce findings"
    for finding in ref["findings"]:
        assert finding["quote"] in corpus  # every finding quotes the story

    reviewers = {f["reviewer"] for f in ref["findings"]}
    assert {"ambiguity", "completeness"} <= reviewers

    criteria = ref["proposal"]["acceptance_criteria"]
    assert all(c["text"].lower().startswith("given") for c in criteria)
    assert any("Fill in [precondition]" in c["assumptions"] for c in criteria)
    assert any("quickly" in q["question"] or "fast" in q["question"]
               for q in ref["proposal"]["open_questions"])


def test_apply_creates_new_version_and_closes_refinement() -> None:
    story_id = _analyzed()
    ref = _refine(story_id)
    applied = client.post(
        f"/api/stories/{story_id}/refinements/{ref['refinement_id']}/apply",
        json={
            "title": "Checkout",
            "description": VAGUE_STORY["description"],
            "acceptance_criteria": [
                "Given a shopper with a saved card, when they pay, then the order is placed.",
            ],
        },
    )
    assert applied.status_code == 200, applied.text
    body = applied.json()
    assert body["analysis"]["analysis_version"] == 2
    assert body["refinement"]["status"] == "applied"
    assert body["refinement"]["applied_analysis_version"] == 2

    detail = client.get(f"/api/stories/{story_id}").json()
    assert detail["latest_analysis_version"] == 2
    assert detail["title"] == "Checkout"

    again = client.post(
        f"/api/stories/{story_id}/refinements/{ref['refinement_id']}/apply",
        json={"title": "x"},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "refinement_closed"


def test_discard_and_list() -> None:
    story_id = _analyzed()
    ref = _refine(story_id)
    discarded = client.post(f"/api/stories/{story_id}/refinements/{ref['refinement_id']}/discard")
    assert discarded.json()["status"] == "discarded"
    listed = client.get(f"/api/stories/{story_id}/refinements").json()["refinements"]
    assert [r["refinement_id"] for r in listed] == [ref["refinement_id"]]


def test_unknown_story_returns_404() -> None:
    assert client.post("/api/stories/NOPE-REF/refinements").status_code == 404


def test_find_assumptions() -> None:
    original = StoryText(
        title="Reset password",
        description="",
        acceptance_criteria=["The reset link expires after 30 minutes."],
    )
    assert find_assumptions("Given a link, when 30 minutes pass, then it expires.", original) == []
    notes = find_assumptions(
        'Given [user], when 5 attempts fail, then show "Account locked".', original
    )
    assert "Fill in [user]" in notes
    assert "'5' is not in the original story" in notes
    assert '"Account locked" is not in the original story' in notes


# ── model path with a fake provider ───────────────────────────────────────


class FakeModel(LLMClient):
    provider_name = "anthropic"

    def __init__(self, fail_reviewers: tuple = (), fail_resolver: bool = False) -> None:
        self.fail_reviewers = fail_reviewers
        self.fail_resolver = fail_resolver
        self.reviewer_inputs: List[str] = []

    async def complete(self, messages: List[LLMMessage], **kwargs: Any) -> LLMResponse:
        system = messages[0].content
        model = kwargs.get("response_model")
        if model is ReviewerOutput:
            self.reviewer_inputs.append(messages[1].content)
            lens = system.split(" for ")[1].split(" ")[0].lower()
            if lens in self.fail_reviewers:
                raise LLMProviderError("boom")
            findings = []
            if lens == "ambiguity":
                findings = [
                    {"severity": "major", "quote": "load quickly", "issue": "vague", "suggestion": "ask"},
                    {"severity": "minor", "quote": "text that is not in the story", "issue": "x", "suggestion": "y"},
                ]
            return LLMResponse(content=json.dumps({"findings": findings}), provider="anthropic")
        if model is ResolverOutput:
            if self.fail_resolver:
                raise LLMProviderError("resolver down")
            return LLMResponse(
                content=json.dumps({
                    "title": "Fast checkout",
                    "description": "Shopper checkout.",
                    "acceptance_criteria": [
                        {"text": "Given the cart, when checkout opens, then it loads within 2 seconds.",
                         "finding_ids": ["F1", "F99"]},
                    ],
                    "open_questions": [{"question": "Is 2 seconds right?", "finding_ids": ["F1"]}],
                }),
                provider="anthropic",
            )
        raise AssertionError(f"unexpected call {model}")

    async def is_available(self) -> bool:
        return True


def _story() -> StoryText:
    return StoryText(**VAGUE_STORY)


def test_model_reviewers_are_isolated_grounded_and_resolved() -> None:
    fake = FakeModel(fail_reviewers=("scope",))
    outcome = asyncio.run(StoryRefinementAgent(llm_client=fake).refine(_story()))

    # Goldfish isolation: every reviewer saw exactly the story and nothing else.
    assert all(json.loads(i) == {"story": _story().model_dump()} for i in fake.reviewer_inputs)

    runs = {r.reviewer.value: r for r in outcome.reviewers}
    assert runs["scope"].status == "not_run" and runs["scope"].error
    assert runs["ambiguity"].finding_count == 1 and runs["ambiguity"].dropped_ungrounded == 1
    assert [f.quote for f in outcome.findings] == ["load quickly"]

    assert outcome.provider == "anthropic"
    criterion = outcome.proposal.acceptance_criteria[0]
    assert criterion.finding_ids == ["F1"]  # unknown F99 removed


def test_proposed_numbers_not_in_story_are_flagged_via_api_service() -> None:
    from app.services.story_refinement_service import StoryRefinementService

    outcome = asyncio.run(StoryRefinementAgent(llm_client=FakeModel()).refine(_story()))
    checked = StoryRefinementService._check_proposal(outcome, _story())  # noqa: SLF001
    assert "'2' is not in the original story" in checked.acceptance_criteria[0].assumptions


def test_all_reviewers_failing_falls_back_to_rules() -> None:
    fake = FakeModel(fail_reviewers=("ambiguity", "testability", "completeness", "scope"))
    outcome = asyncio.run(StoryRefinementAgent(llm_client=fake).refine(_story()))
    assert outcome.provider == "unavailable"
    assert all(r.status == "completed" for r in outcome.reviewers)
    assert outcome.findings


def test_resolver_failure_uses_rule_based_proposal() -> None:
    outcome = asyncio.run(StoryRefinementAgent(llm_client=FakeModel(fail_resolver=True)).refine(_story()))
    assert outcome.provider == "anthropic"
    assert "resolver failed" in outcome.provider_note
    assert outcome.proposal.acceptance_criteria
