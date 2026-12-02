# Architecture — AI QA Agent POC

## Purpose

This document describes the components of the AI QA Agent POC, how data flows between them, and the limits of the current design. The system is designed to assist six parts of the QA lifecycle:

1. User story creation
2. Test case generation
3. Manual QA support
4. PR validation
5. Automated testing
6. Final QA reporting

Related documents:

- [Development roadmap](development-roadmap.md) is the authoritative status list for what is built and what is planned.
- [README](../README.md) covers setup, configuration variables, endpoints, and feature behavior.

### Goals

- Show that a QA workflow can go from a user story to traceable test cases, a human approval step, manual and automated execution, and stored evidence.
- Keep every generated artifact traceable to the story statement it came from.
- Keep the LLM provider swappable, with a deterministic mock as the default.

### Non-goals (for the POC)

- Authentication, user identity, and audit trails (see [Constraints and known risks](#constraints-and-known-risks)).
- Multi-user or networked deployment.
- Job queues, execution retries, and artifact retention.

Writing back to Jira, and Git and SonarQube integrations, are not excluded. They are planned for later roadmap stages.

## Current capabilities

| Lifecycle step | Status (summary; the roadmap is authoritative) | Entry point (route → agent / service) |
|---|---|---|
| 1. User story creation | Built (typed in, or imported from Jira; every analysis is kept as a numbered version) | `routes/requirements.py` → `RequirementAnalysisAgent` → `requirement_analysis_service`, then `story_service`; `routes/stories.py` → `story_service`; `routes/jira.py` → `jira_import_service` → `integrations/jira` |
| 2. Test case generation | Built (with review, approval, and versioning) | `routes/test_cases.py` → `TestCaseGenerationAgent` → `test_case_generation_service`; `routes/test_case_management.py` → `test_case_management_service` |
| 3. Manual QA support | Built (manual runs and results) | `routes/qa_execution.py` → `qa_execution_service` |
| 4. PR validation | Planned | none |
| 5. Automated testing | Built (local Playwright and pytest only) | `routes/automation_mapping.py` → `automation_mapping_service`; `routes/qa_execution.py` → `qa_execution_service` → `test_execution_runner` |
| 6. Final QA reporting | Built (story and run reports, summary, Markdown and print/PDF export; PR links wait for Stage 5) | `routes/reports.py` → `report_service`, `report_markdown` |

## High-level layout

```text
ai-qa-agent-poc/
├── backend/          # FastAPI application
│   ├── app/          # Application code (layers below)
│   └── tests/        # pytest suite; also a source of mappable automated tests
├── frontend/         # React + Vite SPA
├── e2e/              # Playwright specs; a source of mappable automated tests
├── artifacts/        # Generated evidence
│   └── qa-execution/ #   per-run evidence (git-ignored)
└── docs/             # Architecture and roadmap
```

## Backend layers

Paths in this table are relative to `backend/`.

| Layer | Path | Responsibility |
|-------|------|----------------|
| API | `app/api/` | HTTP routes only |
| Schemas | `app/schemas/` | Pydantic request/response models and status enums |
| Services | `app/services/` | Business rules and persistence |
| Agents | `app/agents/` | Draft via service, refine via LLM, validate via service |
| Integrations | `app/integrations/` | External systems. Today: LLM (mock and Anthropic) and Jira (read-only). Planned: Git, SonarQube. |
| Models | `app/models/` | SQLAlchemy ORM entities |
| Database | `app/database/` | Engine and sessions; applies Alembic migrations at startup |
| Core | `app/core/` | Config, logging, exceptions |

### Agents and services

An agent asks its service for a deterministic draft, sends the input and draft to the LLM, and has the service check the reply against the draft. If the reply fails that check, or the provider is not configured or cannot be reached, the agent returns the draft and records why. Only requirement analysis and test case generation use agents. All other routes call services directly.

The **Final QA assessment** service (`qa_assessment_service`, rules in `qa_assessment_rules`) consolidates recorded requirement, manual, and automated evidence into immutable report snapshots using deterministic rules (`qa-assessment-rules-v1`: FAIL > BLOCKED > INCOMPLETE > PASS). It never invents results or lets narrative text override the final status.

Services:

- **Requirement analysis** extracts requirements from a story. It keeps only statements written in the story.
- **Story** stores each analyzed story and keeps every analysis as an immutable, numbered version. Re-analyzing identical text with an identical result reuses the latest version.
- **Jira import** (`jira_import_service`, `integrations/jira`) searches Jira with JQL and imports chosen issues as stories keyed by the issue key, so nobody retypes them. The summary becomes the title; the description is converted from Atlassian Document Format (Cloud) or wiki markup (Data Center); acceptance criteria come from `JIRA_ACCEPTANCE_CRITERIA_FIELD` if set, otherwise from the list under an "Acceptance Criteria" heading. Each import runs the analysis; re-importing unchanged text keeps the same version. Stories record `source=jira` and a link to the issue. Jira is only read.
- **Story refinement** (`StoryRefinementAgent`, EGM pattern) runs four independent reviewers in parallel (ambiguity, testability, completeness, scope). Each sees only the story text. Findings must quote text that is in the story or they are dropped; a reviewer whose call fails is recorded as not run. A resolver then sees the story and all findings and proposes a clearer story in Given/When/Then form, using `[placeholders]` and open questions for anything the story does not settle. The service flags numbers and quoted values the original story does not contain. Nothing changes until the person applies their chosen text, which re-runs the analysis as a new version. With the mock or no provider, rule-based reviewers and a template proposal run instead.
- **Test case generation** turns analyzed requirements into test cases. It references only requirement IDs from the analysis.
- **Test case management** saves generated cases, versions every edit, and records approve, reject, and clarify reviews. For a stored story, it accepts only requirement IDs from the stored analysis version and records that version on each case.
- **QA execution** creates runs from approved versions, records manual results, and triggers automated execution.
- **Automation mapping** discovers existing scripts and stores QA-confirmed links between scripts and approved versions.
- **Reports** (`report_service`) are read-only. A story report traces each requirement of the latest analysis to its test cases, their review status, whether the approved version has a confirmed script, and the latest final result across runs. It derives a coverage state per requirement (none, drafted, approved, passing, failing), totals, and gaps sorted by severity: untested or failing requirements, unapproved cases, cases from an older analysis version, cases pointing at requirements no longer in the analysis. Run reports list each result with its requirement and whether it ran manually or automatically. `report_markdown` renders both as Markdown; PDF comes from the browser's print view.
- **Test execution runner** (`services/test_execution_runner.py`) launches mapped scripts as local subprocesses and writes evidence. It stays in Services, not Integrations, because it wraps local tools rather than a reusable external API.

Feature rules, such as how discovery matches scripts and endpoint details, are in the README.

## Data flow

```text
story ─► requirements ─► test cases ─► approved version ─► run ─► results
 (stored, versioned)                          │                     ▲
                                              └─► mapping ─► automated execution ─► evidence
```

Persisted entities (`app/models/`):

| Entity | Purpose | Status values |
|---|---|---|
| `StoryRecord` | The current text of a story, keyed by `story_id` (the Jira key for imported stories) | `source`: `manual`, `jira` |
| `StoryAnalysis` | One immutable analysis version: the text as analyzed and the full result | `analysis_status`: `complete`, `needs_clarification`, `insufficient_input` |
| `StoryRequirement` | One functional or non-functional requirement of an analysis version | none |
| `StoryRefinement` | One refinement run: reviewer results, findings, proposal, and the version it produced | `status`: `proposed`, `applied`, `discarded` |
| `TestCaseRecord` | A test case linked to a story ID, requirement IDs, and the analysis version it came from (`source_analysis_version`) | `review_status`: `pending_review`, `approved`, `rejected`, `needs_clarification` |
| `TestCaseVersion` | An immutable copy of a case; one is created for each edit | none |
| `TestCaseReview` | One approve, reject, or clarify action | none |
| `AutomationMapping` | A link from one test in a script (pytest function or Playwright title) to an approved version | `mapping_status`: `needs_review`, `mapped`, `disabled` |
| `QaExecutionRun` | One execution of selected approved cases | `status`: `queued`, `running`, `completed`, `failed` |
| `QaExecutionResult` | The outcome of one case in a run, pinned to the approved version that was current when the run was created | `status`: `not_run`, `passed`, `failed`, `blocked` |

A run becomes `completed` only when no result is `not_run`. Only `mapped` links count as automated. Test cases saved before stories were stored have no `source_analysis_version` and keep their own copy of the requirement IDs.

## Database strategy

- **POC default:** SQLite via `DATABASE_URL=sqlite:///./qa_agent.db`. The path is relative to the working directory, which is `backend/` when the app is run as documented.
- **Future:** set `DATABASE_URL` to a PostgreSQL DSN (e.g. `postgresql+psycopg2://...`). No data migration from SQLite is planned for the POC.
- Application code uses SQLAlchemy 2.x APIs. SQLite-specific options (`check_same_thread`, foreign key PRAGMA) are applied only when the URL is SQLite. The PostgreSQL path has not been tested.
- The schema is managed by Alembic (`backend/migrations/`). `init_db()` runs `upgrade head` at startup. A database created by the old `create_all` path is stamped at the baseline revision first, so it keeps its data. `tests/test_migrations.py` fails when models and migrations differ.

## LLM integration

`app/integrations/llm/` defines a provider-agnostic contract:

- `LLMClient`: abstract interface (`complete`, `is_available`).
- `get_llm_client()`: factory driven by `LLM_PROVIDER`.
- `MockLLMClient`: deterministic provider used when `LLM_PROVIDER` is empty or `mock`. It returns structured JSON and makes no external call. The health endpoints report whether the mock is active.
- No API keys are hardcoded; credentials come from environment variables.
- `AnthropicLLMClient` (`LLM_PROVIDER=anthropic`): Claude through the official `anthropic` SDK, model `claude-opus-5-5` unless `LLM_MODEL` overrides it. Agents pass their response model, so the call uses structured outputs and returns JSON in the exact schema the service validates. Effort is set explicitly; sampling parameters such as `temperature` are not sent. The SDK retries 429, 5xx, and connection errors twice; `LLM_TIMEOUT_SECONDS` (default 120) bounds each attempt. Server-side refusal fallback is on: if the model declines, the API re-runs the request on a fallback model in the same call.
- Error mapping: rejected or missing credentials raise `LLMNotConfiguredError`; timeouts, network, rate-limit, server errors, refusals, and truncated or invalid output raise `LLMProviderError`. In both cases the agent returns its deterministic draft and marks the provider `unavailable`.
- Agents depend only on `LLMClient`. Token cost logging and streaming are not built.

## Frontend

- React + TypeScript + Vite, styled with Tailwind CSS.
- `src/services/` holds the API clients; `src/pages/`, `src/components/`, `src/hooks/`, and `src/types/` hold the UI.
- Pages: Home, How it works (animated walkthrough of this data flow), Requirement Analysis, Stories, Test Case Generation, QA Review, QA Execution, Automation Mapping, Reports.
- The Vite dev server proxies `/health` and `/api` to the backend.

## Configuration

All backend settings are loaded from environment variables via `pydantic-settings`. Copy `backend/.env.example` to `backend/.env` for local development. The README lists the main variables; `backend/.env.example` has the full set.

## Error handling and logging

- Structured JSON error responses (`code`, `message`, `details`).
- Global handlers for domain, HTTP, validation, and unexpected errors.
- `LOG_LEVEL` sets the root log level (default `INFO`). With `DEBUG=false`, uvicorn access logs drop to `WARNING`. With `DEBUG=true` (the default), every SQL statement is logged.

## Key decisions

- **SQLite first.** Setup needs no database server. The rejected option, PostgreSQL from day one, adds setup cost for a single local user.
- **Local subprocess execution.** It reuses the existing local Playwright and pytest setups. The rejected options, a CI runner or job queue, add infrastructure the POC does not need yet.
- **Explicit-ID matching for automation.** Discovery suggests a link only when a test case ID appears in the script, and QA must confirm it. The rejected option, heuristic or LLM matching, can produce false links that QA would have to catch.
- **In-house `LLMClient`.** A two-method interface with a deterministic mock keeps tests repeatable. The rejected option, a multi-provider library, adds a dependency for a two-method interface.

## Constraints and known risks

- **Local, single-user, no authentication.** Anyone who can reach the API can approve test cases, confirm mappings, and trigger execution. Approvals have no recorded actor. Run the backend on `127.0.0.1` only.
- **Execution runs repository code.** Automated execution runs mapped scripts under `e2e/` and `backend/tests/` with the backend's own privileges and environment. Mapping paths are re-validated, but script contents are trusted.
- **Execution is synchronous.**
  - `POST /api/qa-execution/runs/{run_id}/execute` runs scripts one after another inside the request. Each script has a 180 s timeout, and the caller waits for the whole run.
  - The route is a plain `def`, so FastAPI runs it in its threadpool and other requests keep being served.
  - A second execute call for the same run gets `409 execution_in_progress`. The lock is held in process memory, so it does not cover more than one backend process.
- **Test runs use their own databases.**
  - pytest: scripts launched by execution inherit the live `DATABASE_URL`. `backend/tests/conftest.py` replaces it with a temporary SQLite file before the app is imported, so neither direct `pytest` runs nor pytest scripts launched by execution write to `qa_agent.db`. Mapped pytest tests must stay under `backend/tests/` to get this protection.
  - Playwright: both configs start a fake Jira on `:8099`, an isolated backend on `:8001` (temporary SQLite file) and a Vite dev server on `:5174` that proxies to it (`playwright.servers.ts`). Specs reach the backend through `API_BASE` in `e2e/helpers.ts`, never the live `:8000`. The test backend is forced to `LLM_PROVIDER=mock` and the fake Jira, so e2e runs never call a real model or a real Jira even when `backend/.env` configures them. Each Playwright subprocess launched by execution pays a few seconds of server start-up, and a run fails if `:8001` or `:5174` is already in use.
- **SQLite allows one writer at a time.** Move to PostgreSQL before any concurrent use.
- **Evidence stays on local disk.** It is written under `artifacts/qa-execution/` with no size limit or retention policy.
- **Jira credentials live in `backend/.env`.** The token is used only for read requests (search and get issue). Anyone who can reach the API can trigger those reads.
- **The mock is the default LLM.** With `LLM_PROVIDER=anthropic`, story text and drafts are sent to Anthropic's API. Every reply is still checked against the deterministic draft, so the model cannot add requirements the story does not state.
