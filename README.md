# AI QA Agent POC

Proof-of-concept foundation for an AI system that assists the software QA lifecycle — from user stories through test generation, manual QA, PR validation, automation, and reporting.

**Status:** requirement analysis, test case generation and review, manual QA execution, automation mapping, and local automated execution are built. The LLM is a deterministic mock. PR validation, QA reporting, and Jira, Git, and SonarQube integrations are not built yet. See [docs/development-roadmap.md](docs/development-roadmap.md) for status and [docs/architecture.md](docs/architecture.md) for components and limits.

## Folder structure

```
ai-qa-agent-poc/
├── backend/
│   ├── app/
│   │   ├── api/            # HTTP routes
│   │   ├── agents/         # Requirement analysis and test case generation agents
│   │   ├── services/       # Business rules, persistence, test execution runner
│   │   ├── integrations/   # External adapters (LLM stub)
│   │   ├── models/         # SQLAlchemy ORM models
│   │   ├── schemas/        # Pydantic schemas
│   │   ├── core/           # Config, logging, exceptions
│   │   ├── database/       # Engine & sessions (SQLite; PostgreSQL untested)
│   │   └── main.py         # FastAPI entrypoint
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── services/
│       ├── types/
│       └── hooks/
├── e2e/                    # Playwright specs
├── artifacts/              # Generated evidence and reports
├── docs/
│   ├── architecture.md
│   └── development-roadmap.md
└── README.md
```

## Prerequisites

- Python 3.9+ (3.11+ recommended)
- Node.js 20+ and npm
- (Optional) PostgreSQL later — not required for the SQLite POC

## Install dependencies

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

### Frontend

```bash
cd frontend
npm install
```

## Configuration

Copy `backend/.env.example` to `backend/.env` and adjust as needed.

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | Default `sqlite:///./qa_agent.db`; later use a PostgreSQL DSN |
| `CORS_ORIGINS` | Allowed frontend origins |
| `LOG_LEVEL` | Root log level (default `INFO`) |
| `DEBUG` | Default `true`, which logs every SQL statement; `false` also quiets uvicorn access logs |
| `LLM_PROVIDER` | `mock` (default, no external call) or `anthropic` |
| `LLM_API_KEY` | Anthropic key; leave empty to use `ANTHROPIC_API_KEY` |
| `LLM_MODEL` | Defaults to `claude-opus-5-5` |
| `LLM_TIMEOUT_SECONDS` | Per-attempt timeout, default `120` |
| `VITE_API_BASE_URL` | Optional frontend override; leave unset to use Vite proxy |

**Do not commit `.env` or API keys.**

## Run locally

Open two terminals.

### Backend (http://127.0.0.1:8000)

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- Docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### Frontend (http://127.0.0.1:5173)

```bash
cd frontend
npm run dev
```

The Vite dev server proxies `/health` and `/api` to the backend.

## Requirement analysis

`POST /api/requirements/analyze` accepts a user story and returns structured requirements, ambiguities, and clarification questions.

`GET /api/requirements/health` reports whether the deterministic mock provider is active.

Every analysis is saved. The response's `analysis_version` says which stored version it is; re-analyzing identical text with an identical result reuses the latest version.

When `LLM_PROVIDER` is empty or `mock`, the requirement analysis agent uses that mock. The mock does not call an external model. Extraction rules live in the requirement analysis service and keep a statement only when it is written in the story. The frontend **Requirement Analysis** page submits stories to this endpoint.

## Import stories from Jira

If your stories already exist in Jira, open **Requirement Analysis → Import from Jira** instead of typing them. Search with JQL, tick issues, and **Import and analyze**: each issue becomes a stored story keyed by its Jira key, linked back to the issue, and analyzed. **Open analysis** shows the result and the Refine panel directly. Re-importing an issue stores a new version only if its text changed. Jira is only read.

Configure in `backend/.env`, then restart the backend:

| Variable | Purpose |
|----------|---------|
| `JIRA_BASE_URL` | e.g. `https://<site>.atlassian.net` |
| `JIRA_EMAIL` | Atlassian account email (Jira Cloud). Leave empty for Data Center |
| `JIRA_API_TOKEN` | Cloud API token, or a Data Center personal access token |
| `JIRA_ACCEPTANCE_CRITERIA_FIELD` | Optional custom field ID holding acceptance criteria; otherwise the list under an "Acceptance Criteria" heading in the description is used |
| `JIRA_DEFAULT_JQL` | Search shown by default |

Endpoints: `GET /api/jira/status`, `GET /api/jira/issues?jql=…`, `POST /api/jira/import`.

## Stories

- `GET /api/stories` lists stored stories with their latest version, requirement count, and test case count.
- `GET /api/stories/{story_id}` returns the current story text, the latest analysis, and the version history.
- `GET /api/stories/{story_id}/analyses/{version}` returns one stored version, including the story text as it was analyzed.
- `DELETE /api/stories/{story_id}` deletes a story and its versions. It returns `409 story_has_test_cases` if test cases were saved for it.

When test cases are saved for a stored story, requirement IDs are checked against the stored analysis version named in `analysis.analysis_version` (or the latest), and each case records that version as `source_analysis_version`. The frontend **Stories** page lists stories, shows each version, and can start test case generation from any version.

### Story refinement

On the **Requirement Analysis** page, **Refine story** runs four independent reviewers (ambiguity, testability, completeness, scope) on the stored story, then proposes a clearer version with Given/When/Then criteria and open questions. Values the original story does not contain are flagged, and criteria with `[placeholders]` must be filled in or unticked before applying. Applying stores the chosen text as a new analysis version.

- `POST /api/stories/{story_id}/refinements` runs a refinement.
- `GET /api/stories/{story_id}/refinements` lists them.
- `POST /api/stories/{story_id}/refinements/{refinement_id}/apply` stores the chosen text as a new version.
- `POST /api/stories/{story_id}/refinements/{refinement_id}/discard` closes a proposal without changes.

With `LLM_PROVIDER=mock` the reviewers use the rule set and the proposal uses templates; with `anthropic` each reviewer and the resolver is a separate Claude call.

## Test case generation

`POST /api/test-cases/generate` accepts a `RequirementAnalysisResponse` and returns structured, traceable test cases (positive, negative, boundary, edge, and integration where supported).

`GET /api/test-cases/health` reports whether the deterministic mock provider is active for generation.

Generation consumes the requirement analysis output only — it does not re-analyse or invent requirements. The frontend **Test Case Generation** page can analyze a story first, or continue from a completed Requirement Analysis result.

## QA execution

`POST /api/qa-execution/runs` creates a manual execution run for selected test cases that are currently approved. Each case is stored as `not_run` and linked to that approved version. Later edits do not change the link.

`POST /api/qa-execution/runs/{run_id}/results` records a manual result and recalculates passed, failed, blocked, and not-run counts. The run stays incomplete while any case is `not_run`, and becomes `completed` only when every case is `passed`, `failed`, or `blocked`.

`GET /api/qa-execution/health` reports local automated execution availability. The frontend **QA Execution** page lists runs, records manual results, and can execute confirmed mapped scripts. Automated execution is described below.

## Automation mapping

`POST /api/automation-mapping/discover` scans `e2e/` (Playwright) and `backend/tests/` (pytest) for existing scripts and suggests matches only when a test case ID or tag appears explicitly in the script. Suggestions are returned as `needs_review` and are not saved automatically.

`POST /api/automation-mapping` confirms a mapping to an approved test case version. Only status `mapped` counts as automated; `needs_review` and `disabled` stay manual-only for future execution. The frontend **Automation Mapping** page is used to review and confirm mappings.

### How discovery matches scripts

Discovery lists one item per pytest `test_*` function or Playwright `test('…')` title. It suggests an item for a test case (for example `TC-001`) when any of these holds:

- The ID appears as a whole word anywhere in the file (pattern `TC-` followed by three or more digits). This includes comments, docstrings, and `test_case_id = "TC-001"`.
- A Playwright `tag: 'TC-001'` value equals the ID exactly.
- The test name or title contains the ID, for example `test('TC-001 user can log in', …)`.

Similar file names alone never produce a suggestion. `@pytest.mark.<name>` marks are read as tags, but a mark name cannot contain `-`. So a mark never equals a `TC-…` ID; put the ID in the docstring instead.

### Mapping lifecycle

- A mapping belongs to one approved version. When a test case gets a newly approved version, its existing mappings no longer apply. The case runs as manual-only until it is mapped again.
- A test case can have several mappings. Confirming the same version, script, and test twice returns `409 duplicate_mapping`. If more than one is `mapped`, execution runs only the most recently updated one.
- If a mapped script is renamed or deleted, the stored path fails re-validation at execution time, and that result is recorded as `blocked`.

## QA reports

The **Reports** page (also linked from each story on the Stories page) shows:

- **Summary:** totals across stories (requirement coverage, approved and automated cases, pass rate) and a table with coverage and the latest run per story.
- **Story report:** coverage tiles, gaps sorted by severity, the traceability matrix (requirement → test cases → review status → automated → latest result), open questions, and runs.
- **Run report:** pass rate, the result breakdown, and every result with its requirement, manual or automated, duration, and notes.

Every report downloads as Markdown, and **Print / Save as PDF** prints a clean version (navigation is hidden in print).

- `GET /api/reports/summary`
- `GET /api/reports/stories/{story_id}` and `…/markdown`
- `GET /api/reports/runs/{run_id}` and `…/markdown`

## Automated execution

`POST /api/qa-execution/runs/{run_id}/execute` runs only QA-confirmed mappings with status `mapped`, using local Playwright (`e2e/`) and pytest (`backend/tests/`) commands. Script paths come from stored mappings and are re-validated; the request never supplies a path. Manual-only cases stay `not_run`, so the run remains incomplete until those results are recorded by hand.

Evidence is written under `artifacts/qa-execution/{run_id}/{test_case_id}/` and served through:

- `GET /api/qa-execution/runs/{run_id}/results/{test_case_id}/artifacts`
- `GET /api/qa-execution/runs/{run_id}/results/{test_case_id}/artifacts/{artifact_name}`

`artifact_name` may contain only letters, digits, `.`, `_`, and `-`, and must resolve to a file inside that case's evidence folder. Anything else, including `..`, is rejected with `invalid_artifact_name`. Evidence is never deleted automatically and has no size limit.

A second execute call for a run that is already executing returns `409 execution_in_progress`.

## Final QA assessment

`POST /api/qa-assessment/stories/{story_id}/generate` creates an immutable Final QA Assessment snapshot from approved test cases, automation mappings, and recorded manual/automated execution evidence. Final status is deterministic (`qa-assessment-rules-v1`: FAIL > BLOCKED > INCOMPLETE > PASS) and is never invented by an LLM.

`GET /api/qa-assessment/stories/{story_id}` lists prior reports. `GET /api/qa-assessment/reports/{assessment_id}` returns one snapshot. The frontend **Final QA Report** page generates assessments and inspects history.

## Verify health

```bash
curl http://127.0.0.1:8000/health
```

Expected:

```json
{
  "status": "ok",
  "service": "AI QA Agent POC",
  "environment": "development",
  "version": "0.1.0"
}
```

Backend tests (each run uses a temporary database, never `qa_agent.db`):

```bash
cd backend
source .venv/bin/activate
pytest
```

End-to-end tests (Playwright):

```bash
npm install                      # repo root
npx playwright install chromium  # once
npm run test:e2e
```

Playwright starts its own backend on `:8001` with a temporary database, its own frontend on `:5174`, and a fake Jira on `:8099`, so you do not need the app running and your `qa_agent.db` is not touched. The test backend always uses the mock LLM and the fake Jira, even if `backend/.env` configures real ones. The backend venv (`backend/.venv`) and `frontend/node_modules` must exist. Ports `8001`, `5174`, and `8099` must be free.

## Database notes

The schema is managed by Alembic migrations in `backend/migrations/`. The backend applies them automatically at startup. A database created before migrations existed is marked as the baseline (`0001`) and keeps its data.

After changing a model in `backend/app/models/`, create a migration and review it before committing:

```bash
cd backend
source .venv/bin/activate
alembic revision --autogenerate -m "describe the change"
```

`tests/test_migrations.py` fails if the models and migrations disagree.


- Local POC uses **SQLite** (file created on first startup).
- To migrate later, set `DATABASE_URL` to PostgreSQL and install a driver such as `psycopg2-binary` or `psycopg`. Application code is written against SQLAlchemy and does not hardcode SQLite beyond connection helpers, but the PostgreSQL path has not been tested.

## What is intentionally not included yet

- Azure / Git / SonarQube integrations (Jira import is built and read-only)
- PR validation, PR webhooks and automatic PR merging
- AI-generated test scripts and autonomous bug fixing
- Auto-approval of test cases or assessments
- Authentication. Run the backend on `127.0.0.1` only (see [Constraints and known risks](docs/architecture.md#constraints-and-known-risks))

See [docs/development-roadmap.md](docs/development-roadmap.md) for the staged plan.
