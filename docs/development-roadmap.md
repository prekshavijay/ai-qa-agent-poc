# Development Roadmap — AI QA Agent POC

Incremental delivery plan. This file is the single source of truth for what is built. [architecture.md](architecture.md) and the [README](../README.md) link here instead of restating status.

**Build order note:** The original plan was to finish each stage before starting the next. In practice, test case management (Stage 2), manual execution (Stage 4), and local test runner integration (Stage 6) were built while the real LLM adapter (Stage 3) and Alembic migrations (Stage 2) were still open. The deterministic mock LLM made this possible. Open items in earlier stages are still owed.

Legend: `[x]` done, `[~]` partly done, `[ ]` not started.

## Stage 1 — Project foundation (done)

- [x] Backend scaffolding (FastAPI, Pydantic, SQLAlchemy)
- [x] Frontend scaffolding (React, TypeScript, Vite, Tailwind)
- [x] SQLite + SQLAlchemy with PostgreSQL-ready `DATABASE_URL`
- [x] Environment-based configuration
- [x] Logging and error handling
- [x] Health-check endpoint (`/health`)
- [x] Provider-agnostic LLM integration stub
- [x] README, `.gitignore`, architecture docs

## Stage 2 — Core domain & persistence (done)

- [x] User story / requirement models and APIs: every analyze stores the story and a numbered analysis version; `/api/stories` lists, reads, and deletes them. Test cases link to the analysis version they came from.
- [x] Test case models and basic CRUD, with versioning and approve / reject / clarify review
- [x] Import existing user stories from Jira (JQL search, read-only), so story entry can be skipped
- [x] Frontend pages for creating and listing stories and reviewing test cases (Requirement Analysis, Stories, Test Case Generation, QA Review)
- [x] Database migrations (Alembic), applied at startup; legacy databases are stamped at the baseline

## Stage 3 — LLM wiring (in progress)

- [x] Register a concrete LLM adapter behind `LLMClient`: Anthropic (Claude, `LLM_PROVIDER=anthropic`) with structured outputs. Not yet run against the live API.
- [~] Prompt templates for story refinement and test case generation. The services build prompts, but they have only been exercised against the mock.
- [ ] Streaming / non-streaming completion support as needed
- [x] Retries, timeouts, and output-schema validation for real providers: SDK retries, `LLM_TIMEOUT_SECONDS`, structured outputs, and draft validation
- [ ] Live check against the Anthropic API, and prompts tuned on real output
- [x] Story refinement (EGM pattern): independent reviewers, resolver, assumption check, apply as a new version. Verified with the rule-based path and a fake model; not yet run against the live API.
- [ ] Cost / token logging (optional for POC)

## Stage 4 — Manual QA assistance (in progress)

- [x] Manual test execution UI (runs pinned to approved versions; results recorded by hand)
- [~] Evidence / notes capture. Automated runs store evidence; there is no manual notes or attachment capture.
- [ ] Defect draft generation from failed steps

## Stage 5 — PR validation (not started)

- [ ] Git provider integration (GitHub/GitLab abstraction)
- [ ] PR diff ingestion and risk summary
- [ ] Suggested regression test selection

## Stage 6 — Automated testing & quality gates (in progress)

- [x] Test runner integration: automation mapping (`e2e/` Playwright, `backend/tests/` pytest) and local execution of QA-confirmed mappings
- [x] Run execution without blocking other API requests (route runs in the threadpool)
- [ ] Background execution so the caller does not wait for the whole run (only if runs get long)
- [x] Isolate test runs from the live database: pytest via `backend/tests/conftest.py`, Playwright via an isolated backend and dev server started by `playwright.servers.ts`
- [ ] Optional SonarQube / static analysis adapter
- [ ] Gate status aggregation

## Stage 7 — QA reporting (in progress)

- [x] Story and run reports (`/api/reports/...`, Reports page)
- [~] Release reports: there is no release concept yet; reports are per story and per run
- [x] Export: Markdown download; PDF through the browser's print view. Dashboard summary across stories
- [~] Traceability: story → requirements → test cases → approved version → result is built; the PR link waits for Stage 5

## Planned feature: learn from human decisions (not started)

Record every agent result and the human decision on it, export approved outcomes as training data, and later fine-tune per-step local models. See [feature-plans/local-model-training.md](feature-plans/local-model-training.md).

## Out of scope for early stages

- Production multi-tenant auth
- Hardcoded AI vendor lock-in
- Full CI/CD productization
