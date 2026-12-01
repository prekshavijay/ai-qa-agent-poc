"""EGM-style story refinement.

Goldfish: four independent reviewers. Each sees only the story text and one
lens (ambiguity, testability, completeness, scope), never the other
reviewers' findings. Every finding must quote text that is in the story;
findings that do not are dropped.

Elephant: one resolver sees the story and all findings and proposes a
clearer story, with acceptance criteria in Given/When/Then form. Anything
the story does not settle becomes an [placeholder] and an open question.

Without a real provider (mock or unconfigured), or when calls fail, a
deterministic version built on the existing requirement rules runs instead
and the response says so.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.integrations.llm.base import LLMClient, LLMMessage, LLMNotConfiguredError
from app.integrations.llm.mock import MOCK_PROVIDER_NAME
from app.integrations.llm.provider import get_llm_client
from app.schemas.refinement import (
    FindingSeverity,
    OpenQuestion,
    ProposedCriterion,
    RefinementFinding,
    RefinementProposal,
    ResolverOutput,
    ReviewerKind,
    ReviewerOutput,
    ReviewerRun,
    StoryText,
)
from app.services.requirement_rules import find_vague_terms, is_concrete, split_sentences

logger = get_logger(__name__)

_GWT = re.compile(r"\bgiven\b.*\bwhen\b.*\bthen\b", re.IGNORECASE | re.DOTALL)
_FAILURE = re.compile(
    r"\b(invalid|error|fail|fails|failed|reject|rejected|denied|not|cannot|can't|locked|expired|wrong|missing)\b",
    re.IGNORECASE,
)

REVIEWER_PROMPTS: Dict[ReviewerKind, str] = {
    ReviewerKind.AMBIGUITY: (
        "You review one user story for AMBIGUITY only. Find words or phrases a tester "
        "could read two ways: vague adjectives (fast, easy, secure), undefined actors, "
        "undefined terms, unclear references."
    ),
    ReviewerKind.TESTABILITY: (
        "You review one user story for TESTABILITY only. Find acceptance criteria that "
        "have no observable, checkable outcome, or that are not written as a precondition, "
        "an action, and an expected result."
    ),
    ReviewerKind.COMPLETENESS: (
        "You review one user story for COMPLETENESS only. Find missing cases a tester "
        "would need: failure and error paths, invalid input, boundaries and limits, "
        "empty states, permissions."
    ),
    ReviewerKind.SCOPE: (
        "You review one user story for SCOPE only. Find contradictions between "
        "statements, and places where the story bundles more than one independent "
        "feature that should be split."
    ),
}

REVIEWER_RULES = (
    " Rules: quote the exact story text the problem is about, copied character for "
    "character (for a missing case, quote the closest related sentence or the title). "
    "Do not invent facts, numbers, actors or business rules in suggestions; when "
    "something is unknown, suggest asking the product owner. Return no findings if "
    "the story has no problem in your area."
)

RESOLVER_PROMPT = (
    "You rewrite one user story so a QA team can test it, using reviewer findings. "
    "Write every acceptance criterion as 'Given ..., when ..., then ...'. Keep every "
    "behavior the original story states; do not drop requirements. Do not invent "
    "numbers, limits, actors, messages or business rules that are not in the story. "
    "Where a needed value is unknown, write a placeholder in square brackets such as "
    "[maximum attempts] and add an open question asking for it. Reference the IDs of "
    "the findings each criterion or question addresses. Keep the title short."
)


@dataclass
class RefinementOutcome:
    provider: str
    provider_note: str
    reviewers: List[ReviewerRun]
    findings: List[RefinementFinding]
    proposal: RefinementProposal
    raw_questions: List[OpenQuestion] = field(default_factory=list)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _corpus(story: StoryText) -> str:
    return _norm(" \n ".join([story.title, story.description, *story.acceptance_criteria]))


def _segments(story: StoryText) -> List[Tuple[str, bool]]:
    """(text, is_acceptance_criterion) for every sentence a finding may quote."""
    parts: List[Tuple[str, bool]] = [(story.title, False)]
    parts += [(s, False) for s in split_sentences(story.description)]
    parts += [(c, True) for c in story.acceptance_criteria]
    return [(text, is_ac) for text, is_ac in parts if text.strip()]


# ── deterministic reviewers and resolver ───────────────────────────────────


def deterministic_review(story: StoryText, kind: ReviewerKind) -> List[dict]:
    findings: List[dict] = []
    if kind == ReviewerKind.AMBIGUITY:
        for text, is_ac in _segments(story):
            for term in find_vague_terms(text):
                findings.append({
                    "severity": "major" if is_ac else "minor",
                    "quote": text,
                    "issue": f"'{term}' is vague and cannot be checked by a tester.",
                    "suggestion": f"Replace '{term}' with a measurable value or a specific behavior agreed with the product owner.",
                })
    elif kind == ReviewerKind.TESTABILITY:
        for criterion in story.acceptance_criteria:
            if not is_concrete(criterion):
                findings.append({
                    "severity": "major",
                    "quote": criterion,
                    "issue": "This criterion does not state an observable result a tester can check.",
                    "suggestion": "State the expected result: what the user sees or what the system stores.",
                })
            elif not _GWT.search(criterion):
                findings.append({
                    "severity": "minor",
                    "quote": criterion,
                    "issue": "This criterion is not written as a precondition, an action and a result.",
                    "suggestion": "Rewrite it as Given / When / Then.",
                })
    elif kind == ReviewerKind.COMPLETENESS:
        if not story.acceptance_criteria:
            findings.append({
                "severity": "major",
                "quote": story.title,
                "issue": "The story has no acceptance criteria.",
                "suggestion": "Add criteria for the main success path and at least one failure path.",
            })
        elif not any(_FAILURE.search(c) for c in story.acceptance_criteria):
            findings.append({
                "severity": "major",
                "quote": story.title,
                "issue": "No acceptance criterion says what happens when the action fails or input is invalid.",
                "suggestion": "Ask the product owner for the expected behavior on failure and add a criterion for it.",
            })
    elif kind == ReviewerKind.SCOPE:
        if re.search(r"\band\b", story.title, re.IGNORECASE):
            findings.append({
                "severity": "minor",
                "quote": story.title,
                "issue": "The title joins two goals with 'and'; this may be two stories.",
                "suggestion": "Check whether each goal can be delivered and tested on its own; if so, split the story.",
            })
        if len(story.acceptance_criteria) > 8:
            findings.append({
                "severity": "minor",
                "quote": story.title,
                "issue": f"The story has {len(story.acceptance_criteria)} acceptance criteria, which suggests more than one feature.",
                "suggestion": "Group the criteria by feature and consider splitting the story.",
            })
    return findings


def deterministic_resolve(story: StoryText, findings: List[RefinementFinding]) -> RefinementProposal:
    by_quote: Dict[str, List[str]] = {}
    for f in findings:
        by_quote.setdefault(_norm(f.quote), []).append(f.finding_id)

    criteria: List[ProposedCriterion] = []
    for criterion in story.acceptance_criteria:
        text = criterion if _GWT.search(criterion) else (
            f"Given [precondition], when [user action], then {criterion[:1].lower()}{criterion[1:]}"
        )
        criteria.append(ProposedCriterion(
            criterion_id="", text=text, finding_ids=by_quote.get(_norm(criterion), []),
        ))

    completeness = [f.finding_id for f in findings if f.reviewer == ReviewerKind.COMPLETENESS]
    if completeness:
        criteria.append(ProposedCriterion(
            criterion_id="",
            text="Given [precondition], when [invalid input or failure], then [expected error behavior]",
            finding_ids=completeness,
        ))

    questions: List[OpenQuestion] = []
    by_term: Dict[str, OpenQuestion] = {}
    for f in findings:
        if f.reviewer == ReviewerKind.AMBIGUITY:
            # One question per vague word, linked to every finding that uses it.
            for term in find_vague_terms(f.quote) or ["this wording"]:
                if term in by_term:
                    by_term[term].finding_ids.append(f.finding_id)
                    continue
                by_term[term] = OpenQuestion(
                    question=f"What exact value or behavior does '{term}' mean in this story?",
                    finding_ids=[f.finding_id],
                )
                questions.append(by_term[term])
        elif f.reviewer == ReviewerKind.COMPLETENESS:
            questions.append(OpenQuestion(
                question="What should happen when the action fails or the input is invalid?",
                finding_ids=[f.finding_id],
            ))
    # One question per distinct text.
    seen: set = set()
    questions = [q for q in questions if not (q.question in seen or seen.add(q.question))]
    return RefinementProposal(
        title=story.title, description=story.description,
        acceptance_criteria=criteria, open_questions=questions,
    )


# ── agent ──────────────────────────────────────────────────────────────────


class StoryRefinementAgent:
    def __init__(self, llm_client: Optional[LLMClient] = None) -> None:
        self._llm_client = llm_client

    def _client(self) -> LLMClient:
        return self._llm_client or get_llm_client()

    async def refine(self, story: StoryText) -> RefinementOutcome:
        client = self._client()
        provider = getattr(client, "provider_name", "unspecified")
        if provider == MOCK_PROVIDER_NAME or not await client.is_available():
            return self._deterministic(
                story,
                provider=MOCK_PROVIDER_NAME if provider == MOCK_PROVIDER_NAME else "unavailable",
                note=(
                    "Rule-based refinement: no language model was called. Reviewers used the "
                    "existing requirement rules and the proposal uses [placeholders]."
                ),
            )

        results = await asyncio.gather(
            *(self._run_reviewer(client, story, kind) for kind in ReviewerKind)
        )
        runs = [run for run, _ in results]
        raw = [(run.reviewer, items) for run, items in results]
        if all(run.status == "not_run" for run in runs):
            logger.warning("Every refinement reviewer failed; using rule-based refinement")
            outcome = self._deterministic(
                story,
                provider="unavailable",
                note="Every model reviewer failed, so rule-based refinement was used instead.",
            )
            return outcome

        findings, runs = self._ground_findings(story, raw, runs)
        try:
            proposal = await self._resolve(client, story, findings)
            note = (
                f"{sum(r.status == 'completed' for r in runs)} of {len(runs)} reviewers ran "
                "independently; the resolver proposal was checked against the original story."
            )
        except (LLMNotConfiguredError, OSError, TimeoutError, ValueError) as exc:
            logger.warning("Refinement resolver failed (%s); using rule-based proposal", exc)
            proposal = deterministic_resolve(story, findings)
            note = "Model reviewers ran, but the resolver failed, so a rule-based proposal is shown."
        return RefinementOutcome(
            provider=provider, provider_note=note, reviewers=runs,
            findings=findings, proposal=proposal,
        )

    def _deterministic(self, story: StoryText, *, provider: str, note: str) -> RefinementOutcome:
        raw = [(kind, deterministic_review(story, kind)) for kind in ReviewerKind]
        runs = [ReviewerRun(reviewer=kind, status="completed") for kind in ReviewerKind]
        findings, runs = self._ground_findings(story, raw, runs)
        return RefinementOutcome(
            provider=provider, provider_note=note, reviewers=runs,
            findings=findings, proposal=deterministic_resolve(story, findings),
        )

    async def _run_reviewer(
        self, client: LLMClient, story: StoryText, kind: ReviewerKind
    ) -> Tuple[ReviewerRun, List[dict]]:
        messages = [
            LLMMessage(role="system", content=REVIEWER_PROMPTS[kind] + REVIEWER_RULES),
            LLMMessage(role="user", content=json.dumps({"story": story.model_dump()}, ensure_ascii=False)),
        ]
        try:
            response = await client.complete(messages, response_model=ReviewerOutput)
            parsed = ReviewerOutput.model_validate_json(response.content)
        except Exception as exc:  # noqa: BLE001 - any failure means this reviewer did not run
            logger.warning("Refinement reviewer %s did not run: %s", kind.value, exc)
            return ReviewerRun(reviewer=kind, status="not_run", error=str(exc)[:300]), []
        return (
            ReviewerRun(reviewer=kind, status="completed"),
            [item.model_dump(mode="json") for item in parsed.findings],
        )

    def _ground_findings(
        self,
        story: StoryText,
        raw: List[Tuple[ReviewerKind, List[dict]]],
        runs: List[ReviewerRun],
    ) -> Tuple[List[RefinementFinding], List[ReviewerRun]]:
        corpus = _corpus(story)
        findings: List[RefinementFinding] = []
        by_kind = {run.reviewer: run for run in runs}
        for kind, items in raw:
            run = by_kind[kind]
            for item in items:
                quote = str(item.get("quote", "")).strip()
                if not quote or _norm(quote) not in corpus:
                    run.dropped_ungrounded += 1
                    continue
                findings.append(RefinementFinding(
                    finding_id=f"F{len(findings) + 1}",
                    reviewer=kind,
                    severity=FindingSeverity(item.get("severity", "minor")),
                    quote=quote,
                    issue=str(item.get("issue", "")).strip(),
                    suggestion=str(item.get("suggestion", "")).strip(),
                ))
                run.finding_count += 1
        return findings, runs

    async def _resolve(
        self, client: LLMClient, story: StoryText, findings: List[RefinementFinding]
    ) -> RefinementProposal:
        payload = {
            "story": story.model_dump(),
            "findings": [f.model_dump(mode="json") for f in findings],
        }
        response = await client.complete(
            [
                LLMMessage(role="system", content=RESOLVER_PROMPT),
                LLMMessage(role="user", content=json.dumps(payload, ensure_ascii=False)),
            ],
            response_model=ResolverOutput,
        )
        parsed = ResolverOutput.model_validate_json(response.content)
        valid = {f.finding_id for f in findings}
        return RefinementProposal(
            title=parsed.title.strip() or story.title,
            description=parsed.description.strip(),
            acceptance_criteria=[
                ProposedCriterion(
                    criterion_id="",
                    text=item.text.strip(),
                    finding_ids=[i for i in item.finding_ids if i in valid],
                )
                for item in parsed.acceptance_criteria
                if item.text.strip()
            ],
            open_questions=[
                OpenQuestion(question=q.question.strip(), finding_ids=[i for i in q.finding_ids if i in valid])
                for q in parsed.open_questions
                if q.question.strip()
            ],
        )
