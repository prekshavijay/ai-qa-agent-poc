# Stage 5: Initial Zoom Out Review

- **Target:** `docs/architecture.md` (lines 1–82; no implementation-plan section, so FeatureRange = whole file, DetailedRange = N/A)
- **Goldfish context:** `README.md`
- **Reviewers:** `egm-zoom-out` (standard: `zoom-out-standard`), `egm-inventive-catalyst` (Mode: REVIEW)
- **Failed reviewers:** none

**Zoom-out verdict: Needs revision.** The layering is sound. The problem is that the document no longer describes the system that exists. Its scope statement contradicts its own content and the code. Line 45 packs feature-level rules into one bullet, and there is still no data-flow view.

The orchestrator checked these claims against the code:
- `backend/app/api/routes/qa_execution.py:116` is `async def execute_run`. It calls a synchronous service that ends in `subprocess.run` (`backend/app/services/test_execution_runner.py:85`), with a timeout of `DEFAULT_TIMEOUT_SECONDS = 180` (line 22).
- `app/integrations/` contains only `llm/`.
- `app/database/` contains only `session.py`.

## Consolidated findings (deduplicated)

| # | Severity | Finding | Lines | Source |
|---|---|---|---|---|
| C1 | 🔴 Blocker | The scope statement ("only the foundation in Stage 1") contradicts line 45 and the code: five domain areas already exist. The README contradicts itself the same way (lines 5, 122, 173 vs 132). | 15–16, 45 | ZO-1, IC (out-of-lens note) |
| C2 | 🟡 Major | Automated execution runs blocking subprocesses (up to 180 s per script) inside an `async` FastAPI route. This freezes the event loop. The document presents in-process execution as settled and never says whether the request waits for the run. | 45 | ZO-4, IC-1 |
| C3 | 🟡 Major | Line 45 drops to implementation detail (argument lists, paths, status strings) and stands in for the missing pipeline/data-flow view and entity list. | 45 | ZO-2 |
| C4 | 🟡 Major | The test case management / approval and versioning module is missing, though QA execution and mapping depend on it. The persisted models are never named. | 27–53 | ZO-3 |
| C5 | 🟡 Major | The roles of the Agents layer and the LLM are unclear. Only two routes use agents. The LLM checks a deterministic draft and is effectively optional today, but the document never says so. | 34, 42–43, 55–63 | ZO-6 |
| C6 | 🟡 Major | Error handling only reports failures and never mitigates them. `is_available()` exists but nothing uses it, there is no fallback or circuit breaker for the LLM or test runners, and line 63 treats mock vs real vendor as either/or. | 59–63, 77–82 | IC-2 |
| C7 | 🟢 Nit | The test runner lives in `services/`, while line 35 puts external tools in `integrations/`. Mark it as a deliberate exception or widen the definition. | 35, 45 | ZO-5 |
| C8 | 🟢 Nit | Speculative items are listed as if they exist: Jira/Git/SonarQube integrations and the "migrations hook points". | 35, 38 | ZO-7 |
| C9 | 🟢 Nit | The document never says it assumes a local, single-user deployment without authentication. The system runs local processes and serves evidence files over HTTP. | 45, whole doc | ZO-8 |
| C10 | 🟢 Nit | Automation discovery matches only on explicit IDs/tags, which gives up recall even though the QA-confirmation step already protects precision. Unmatched scripts are not recorded anywhere. | 45 | IC-3 |
| C11 | 🟢 Nit | The database and LLM are abstracted, but evidence storage is hard-wired to the local path `artifacts/qa-execution/`. | 45, 48–53 | IC-4 |

### Reviewer disagreement on C2
- **Zoom-out:** a job queue is premature for a POC. Simplest fix: make the route a plain `def` so FastAPI runs it in its threadpool, and state in the document that execution is synchronous and bounded by timeouts.
- **Inventive catalyst:** have `execute` add a job to a DB-backed queue and return immediately, with a separate worker and throwaway run directories. Downsides: an extra process, status polling, and SQLite write contention.
- The two proposals do not conflict. The `def` change is the minimum. The queue is the next step if runs grow long or concurrent. The document should say which one is intended.

---

## Reviewer 1: egm-zoom-out (raw findings)

**ZO-1 · Blocker · Context sufficiency (lines 15–16 vs 45; README 5, 122, 169–173).** Lines 15–16 say only the foundation exists. Line 45 and the code (`app/agents/` has two agents and `app/services/` has seven modules, including `test_execution_runner.py`) show five domain areas are built. The README says "No agents … test runners" (line 5) and "not implemented yet" (line 122), yet documents `POST .../execute` (line 132). Fix: replace the "Stage 1 only" statement with a short list of current modules and their roles, and correct the README in the same change.

**ZO-2 · Major · Anti-weeds (line 45).** One bullet holds every service's rules plus low-level details: subprocess argument lists, timeouts, the `artifacts/qa-execution/` path, the `mapped` status, and "explicit IDs or tags only". The README already covers these (lines 106–137). The missing piece is the pipeline: story → requirements → test cases → approved version → run → mapping → automated execution → evidence. The document should also say which entities link these steps and which steps keep state. Fix: replace the bullet with a flow description or diagram plus a list of entities.

**ZO-3 · Major · Missing module (lines 27–45).** `routes/test_case_management.py`, `services/test_case_management_service.py` and `models/test_case_management.py` exist but are never mentioned, even though line 45 depends on "approved snapshot" and "version id". The persisted models (`qa_execution.py`, `automation_mapping.py`) are not named either. "Database strategy" covers the engine but not what is stored.

**ZO-4 · Major · Blocking execution (line 45).** `async def execute_run` (`routes/qa_execution.py:116`) leads to `subprocess.run` (`test_execution_runner.py:85`, 180 s timeout per script). While it runs, the server stops responding. The reviewer does not recommend a queue for a POC. Simplest fix: a plain `def` route, plus a note in the document that execution is synchronous and bounded by timeouts.

**ZO-5 · Nit · Placement (lines 35, 45).** The subprocess runner is an external-tool concern but sits in `services/`. Acceptable for a POC; state it as a deliberate exception or widen the definition of Integrations.

**ZO-6 · Major · Agent/LLM role (lines 34, 42–43, 55–63).** Only two routes go through agents, and the document should say that split is intended. `requirement_analysis_agent.py:42–75` builds a deterministic draft, calls the LLM (currently the mock), checks the LLM output against the draft, and falls back to the draft if no provider is set. Add one or two sentences on what the LLM adds and on the "deterministic draft first" principle. Keeping the `LLMClient` interface and factory is reasonable.

**ZO-7 · Nit · Speculative items (lines 35, 38, 51).** Jira/Git/SonarQube do not exist under `app/integrations/`. "Migrations hook points" do not exist (`app/database/` has only `session.py`; the README defers Alembic to Stage 2). Mark these as planned. The PostgreSQL note (line 51) is fine.

**ZO-8 · Nit · Security assumptions (line 45, 77–82).** The system runs local processes, serves files from disk over HTTP (README 134–137) and has no authentication (README 175). Add one sentence stating that this is a local, single-user POC.

**What is fine:** the layer table, configuration through `pydantic-settings`, no hardcoded keys, engine-agnostic SQLAlchemy, and the brief error and logging section. No premature optimisation found.

---

## Reviewer 2: egm-inventive-catalyst (raw findings)

**Step 0:** No false compromise detected in these areas: the SQLite→PostgreSQL path (50–53), the provider-agnostic LLM contract (57–63), snapshot pinning of results (45), and the QA confirmation gate (45). Four trade-offs below are accepted without being examined.

**IC-1 · Major · In-process execution (line 45; README 132).**
- **False compromise:** the design assumes real test execution and a responsive API must share one process. Timeouts become the only control, a hung browser competes with API workers, and a restart loses runs in progress.
- **Resolution (Intermediary + Extraction):** `execute` adds a job to a table-backed queue in the existing database and returns a job id. A separate worker runs the subprocesses. Cheap Dispensables: each run gets a throwaway working directory or container.
- **Liabilities:** an extra process to supervise, status polling, retry and duplicate-run handling, SQLite lock contention, and container cold start.

**IC-2 · Major · Passive error handling (lines 35, 44, 57–63, 77–81).**
- **False compromise:** dependencies that fail in normal operation (the LLM, test runners, future Jira/Git/SonarQube) are only reported, never mitigated. `is_available` is unused. Line 63 treats real-model quality and deterministic availability as either/or.
- **Resolution (Beforehand Cushioning):** add a circuit breaker, timeouts and retries per adapter. Keep `MockLLMClient` as a labelled degraded fallback, using the "no external model called" flag already on line 61. Blessing in Disguise: repeated failures go to a visible "needs attention" state.
- **Liabilities:** degraded output may be mistaken for real output without a clear UI marker, breaker tuning, a second code path to test, and paid retries need a cap.

**IC-3 · Nit · Discovery recall (line 45; README 126).**
- **False compromise:** matching only on explicit IDs/tags gives up recall, even though the `needs_review` → `mapped` human gate already protects precision.
- **Resolution (Segmentation):** add a lower-confidence tier based on name or title similarity, still as `needs_review`, plus an "unmapped scripts" list.
- **Liabilities:** QA review fatigue, heuristic tuning, and the confidence tiers must be visible in the UI.

**IC-4 · Nit · Evidence storage (line 45 vs 48–53).**
- **False compromise:** the database and LLM are abstracted, but evidence is fixed to a local relative path. This breaks once the API and worker (or several instances) run on different hosts.
- **Resolution (Extraction):** a small artifact-store interface (`put`/`get`/`list`) under `app/integrations/`, with a local filesystem default selected by an environment variable.
- **Liabilities:** an extra interface and setting, access-control and retention questions for remote storage, and streaming large videos and traces.

**Out-of-lens note:** the scope statement (15–16) contradicts line 45, and the README contradicts itself (lines 5, 173 vs 130–137). This belongs to the consistency reviewer. It is included above as C1.
