# Stage 8: Intermediate Zoom Out Review

- **Target:** `docs/architecture.md` (full file, lines 1–82, unedited since Stage 5)
- **Goldfish context:** `README.md`, `zoom_out_report.md`, `comprehension_report.md`, `critic_report.md`
- **Reviewer:** `egm-zoom-out` (standard: `zoom-out-standard`)
- **Failed reviewers:** none

**Orchestrator notes:**
- The reviewer also read `docs/development-roadmap.md`. It said `architecture.md` line 24 links to the roadmap. That is wrong: line 24 only mentions `docs/` and contains no link. Finding N1 depends on the roadmap, and I checked it: `development-roadmap.md` line 5 still marks Stage 1 "(current)", and line 3 says "Do not implement future stages until the current stage is approved".
- I also confirmed that `backend/app/database/session.py:60` creates the schema with `Base.metadata.create_all`.

## Verdict: Needs revision (Stage 5 verdict confirmed)

The layering is sound and nothing is over-engineered. The document fails for two reasons:

- It describes a system that no longer exists (lines 15–16 vs 45).
- It has no view of how data flows or what entities exist.

Stage 7 judged this 80-line POC architecture overview against `feature-spec-standard`, so it asked for a full design spec. Most of that would bloat the document. About 40–50 added lines would be enough for it to pass.

## 1. Stage 5 findings: confirmed or revised

| Stage 5 ID | Outcome | Note |
|---|---|---|
| C1 (Blocker) | Confirmed, widened | The roadmap is stale too (N1). Three documents now disagree, not two. |
| C2 (Major) | Confirmed; fix in code | Change the `async def execute_run` route to a plain `def`. Add one sentence to the doc: "Execution is synchronous within the request, with a 180 s timeout per script." No queue. |
| C3, C4 (Major) | Confirmed | Both are fixed by A2. |
| C5 (Major) | Confirmed | Fixed by A3 (two sentences). |
| C6 (Major) | **Declined** | Circuit breakers, retries and degraded mode for a mock-only LLM are YAGNI. Defer to roadmap Stage 3 (`development-roadmap.md:23–28`). |
| C7, C8 (Nit) | Confirmed | C8 fix: "schema via `create_all` today; Alembic planned (Stage 2)". |
| C9 (Nit) | **Upgraded to Major** | K8 and K12 show that the local, no-auth assumption is a real limit, and the README starts the server on `0.0.0.0` (README:85). Fixed by A5. |
| C10, C11 (Nit) | **Declined** | Heuristic matching tiers and an artifact-store interface are speculative. |

## 2. Minimal additions to pass (A1–A8, about 120–130 lines total)

| ID | Severity | Addition | Lines | Resolves |
|---|---|---|---|---|
| A1 | 🔴 | **Current components and status.** Replace "foundation only in Stage 1" with the six lifecycle capabilities. For each, one line: built or planned, and which route/agent/service owns it. Link to the roadmap for status instead of restating it. | 3–16 | C1, K4, CMP-1, CMP-2, part of K3 |
| A2 | 🟡 | **Pipeline and entities.** One flow line or a small ASCII diagram: story → requirements → test cases → approved version → run → mapping → automated execution → evidence. Then one line for each of the 5–6 entities, with their statuses inline (mapping: `needs_review`/`mapped`/`disabled`; results: `not_run`/`passed`/`failed`/`blocked`; a run is `completed` when no result is `not_run`). Use "approved version" as the only term for that concept. No state-machine diagrams. | 18–46 | C3, C4, K5, K16, CMP-4, CMP-5 |
| A3 | 🟡 | **What an agent is.** Two sentences. (1) An agent builds a deterministic draft, asks the LLM to refine it, checks the reply against the draft, and falls back to the draft if no provider is set. (2) Only requirement analysis and test case generation use agents; other routes call services directly. | 34, 42–43 | C5, K7, CMP-3 |
| A4 | 🟡 | **Split line 45.** One bullet per service, saying what it owns. Move rule details (argument lists, ID/tag-only matching, artifact paths) to the README feature sections (README:100–137). Name `test_execution_runner` in `services/` as a deliberate exception to line 35. | 45 | K6, C7 |
| A5 | 🟡 | **Constraints and known risks**, 5–6 bullets: <br>• Local single-user POC with no authentication. Approvals have no actor or audit trail (non-goal). Bind to `127.0.0.1`. <br>• Execution runs repo scripts with the API's privileges. <br>• Execution is synchronous, with a 180 s timeout per script. <br>• SQLite allows one writer at a time; PostgreSQL is needed before concurrent use. <br>• Artifacts stay on local disk with no retention policy. <br>• The LLM is a mock today. | new | K2, K8, K9, K10, K12, ZO-8 (proportionate versions) |
| A6 | 🟢 | **Goals and non-goals**, 2–3 lines. Link README "What is intentionally not included" (169–175) and roadmap "Out of scope" (54–58). No separate problem statement; README:3 already states the problem. | 3–16 | rest of K3 |
| A7 | 🟢 | **Mark planned items.** Jira/Git/SonarQube are planned. Replace "migrations hook points" with "schema via `create_all`; Alembic planned". | 35, 38 | C8, K13 (reduced), K17 |
| A8 | 🟢 | **Layout and paths.** Add `e2e/`, `backend/tests/` and `artifacts/` to the tree, and say whether `artifacts/` is git-ignored. State that table paths are relative to `backend/`. Change line 63 to "agents and services depend only on `LLMClient`". | 20–25, 31–38, 63 | K15, K18, part of K11 |

## 3. Requested additions to decline or move

| Stage 6/7 item | Decision | Where it belongs |
|---|---|---|
| K1 Alternatives Considered (Blocker) | **Decline as Blocker.** It comes from the wrong standard (N2). | Optional: a "Key decisions" list of 3–4 bullets (SQLite-first, in-process subprocess execution, explicit-ID matching, in-house `LLMClient`), one reason each. |
| K2 full Risks & Mitigations / threat model | **Replace with A5.** | |
| K9 artifact endpoint controls (path traversal, allow-list, size cap, retention) | **Move.** | Verify in code and tests, or in an automated-execution feature doc. |
| K11, CMP-8 LLM contract details (schema validation, retries, timeouts, rate limits, cost, provider values) | **Defer.** Premature. | Roadmap Stage 3. |
| K14 mapping marker syntax, cardinality, invalidation | **Move.** Feature-level detail. | README "Automation mapping" section or a feature doc. |
| K21, CMP-11 configuration variable table | **Link instead.** | README:67–72 already has it. |
| CMP-12, K21 error-code catalogue and failure-to-status mapping | **Decline.** Implementation detail. | |
| K21, design-1-N4 frontend page list | **Decline.** | README names the pages. |
| K13 SQLite→PostgreSQL data migration | **Decline.** | One clause: "no data migration planned for the POC". |
| K10 WAL mode and transaction tuning | **Decline** as premature. | Separately, check in code whether execution-triggered pytest runs share `qa_agent.db`. If they do, add one line to A5. |
| K19, K20 wording and formatting nits | **Optional.** Not required to pass. | The relative SQLite path depending on the working directory (line 50) is worth one word. |

## 4. New issues the earlier stages missed

**N1. 🔴 Blocker (part of C1): the roadmap is stale, and the code has gone beyond it.**
- `development-roadmap.md:5` marks Stage 1 "(current)". Line 3 forbids starting future stages before the current one is approved.
- The code already implements parts of Stage 2 (test case models), Stage 4 (manual execution) and Stage 6 (test runner).
- Stage 3 (a real LLM adapter) and Stage 2's Alembic item are not done.
- No single document is the source of truth for status.

Fix: update the roadmap ticks and record the changed build order. The architecture doc and README should then point to the roadmap for status.

**N2. 🟡 Major (process): Stage 7 used a standard that does not fit this document.** `feature-spec-standard` requires Problem, Goals, Alternatives and Risks, and that is what produced Blockers K1–K3. For a living architecture overview, reclassify them as in section 3. Otherwise the revision becomes one design spec covering five features, and it will go out of date quickly.

**N3. 🟡 Major: the documents split responsibilities unclearly.** The README already holds feature behaviour (README:100–137), line 45 copies part of it, and Stages 6 and 7 ask for more. Set the rule:
- README: how to run, plus endpoints.
- Architecture doc: components, flow, entities, constraints.
- Roadmap: status.
- Feature docs: rules and conventions.

**N4. 🟢 Nit:** Line 50 builds the default path into the text. After A8, it becomes a one-word fix ("relative to the working directory").

## Code spot-checks (reviewer and orchestrator)

- `backend/app/api/routes/qa_execution.py:116`: `async def execute_run` (unchanged)
- `backend/app/services/test_execution_runner.py:85`: `subprocess.run`; line 22: `DEFAULT_TIMEOUT_SECONDS = 180`
- `backend/app/database/session.py:60`: `Base.metadata.create_all(bind=engine)`
