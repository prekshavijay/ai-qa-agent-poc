# Review Fix Plan: `docs/architecture.md` review (Stages 5–8)

Sources: `zoom_out_report.md`, `comprehension_report.md`, `critic_report.md`, `intermediate_zoom_out_report.md`.
Baseline: Stage 8's minimal set (A1–A8) plus its decline/move list. Code facts below were checked on 2026-12-01.

## 1. Where things stand

The doc rewrite and the `execute_run` fix (both uncommitted) already close most findings. Five pieces of work remain, plus verification and commit.

| Status | Count | Findings |
|---|---|---|
| ✅ Done (uncommitted) | 30+ | C1/K4/N1/CMP-1 status contradiction (all three docs); C2 blocking route; C3/K6 line 45 split; C4/K5/CMP-4/CMP-5 flow and entities; C5/K7/CMP-3 agent role; C7 runner placement; C8/K13/K17/CMP-10 planned items and `create_all`; C9/K2/K8/K12 constraints section; K1 key decisions; K3/CMP-2/A6 goals and capability table; K15/K18/CMP-9 layout and paths; K16 single term ("approved version"); K11 (line 63 wording only); CMP-6 auth as a non-goal; CMP-7 integrations marked planned; K20 formatting and links; K21 relative SQLite path and frontend page list; N2/N3 doc responsibilities; README `0.0.0.0` changed to `127.0.0.1` |
| 🔧 Open: code | 1 | K10 shared database plus fresh-clone test failure (P1) |
| 📝 Open: docs | 3 | K14 mapping convention (P2), K9 artifact controls (P3), K19 `LOG_LEVEL`/`DEBUG` (P4) |
| ✔️ Verify and ship | 2 | One re-audit (P5), commit (P6) |
| ⏭️ Deferred to roadmap | 6 | See section 3 |
| ❌ Declined | 6 | See section 4 |

### Correction already applied

My doc edit after the route fix said "nothing prevents two execute calls for the same run". That was wrong. `qa_execution_service.execute_run` takes a per-run lock and returns `409 execution_in_progress`. `architecture.md` now says this and notes that the lock lives in process memory.

## 2. Open work, in order

### P1. Isolate the test database (K10 + a new finding) · 🔧 code · do first

**Problem:**
- `backend/tests/` uses `TestClient(app)` against the real `DATABASE_URL`. Every `pytest` run writes to the developer's `qa_agent.db`.
- On a fresh clone, 41 of 72 tests fail with `no such table`. The tables are only created at app startup, and the test client never runs startup.
- Automated execution runs mapped pytest scripts with `cwd=backend/` and the backend's own environment (`test_execution_runner.py:274–275`). So an execution run also writes test data into the live app database.

**Fix:** add `backend/tests/conftest.py`. It must:
1. Set `DATABASE_URL` to a temporary SQLite file **unconditionally**, before `app` is imported. It must override the inherited value, because the runner passes the backend's environment through.
2. Call `init_db()` once per session.
3. Optionally, clear `get_settings` / engine caches if they are cached at import time. Check `app/core/config.py` and `app/database/session.py` first.

**Docs:** in `architecture.md` "Constraints and known risks", change the "Shared database" bullet to say that pytest runs, including those started by execution, use their own temporary database.

**Verify:**
- Delete `backend/qa_agent.db`, run `pytest`, and expect 72 passed with `qa_agent.db` not recreated.
- Run one automated execution through the API against a mapped pytest test, and confirm the row counts in `qa_agent.db` don't change.

### P2. Document the automation mapping convention (K14, CMP-4) · 📝 README

Add this to README "Automation mapping". Facts come from `services/automation_discovery.py`:
- **Markers:**
  - a test case ID matching `TC-\d{3,}` anywhere in the test
  - `test_case_id = "TC-…"`
  - `@pytest.mark.<tag>` (pytest)
  - `tag: '<tag>'` (Playwright)
- **Granularity:** one discovered item per test function or Playwright test title. If a file has none, the item is the file stem.
- **Invalidation:**
  - A mapping is tied to one `approved_version_id`. When a case gets a newly approved version, its old mapping no longer applies. The case runs as manual-only until it is re-mapped.
  - If a mapped script is renamed or deleted, path re-validation fails and the result is `blocked`.

**To confirm before writing:**
- How a tag is matched to a test case. The service mentions "content or tags" at `automation_mapping_service.py:94`.
- Whether one case can have more than one `mapped` script.

Write down what the code does; do not change the behaviour.

### P3. Record the artifact controls that already exist (K9) · 📝 README

- **Already in code:** artifact names are checked against `_SAFE_ARTIFACT_NAME` in `resolve_evidence_file` (`test_execution_runner.py:141`). Traversal is rejected, and `test_artifact_endpoint_rejects_traversal` covers it.
- **Action:** add one sentence to README "Automated execution" saying that names are validated and traversal is rejected.
- **Not fixed:** retention and size limits stay an accepted risk. They are already listed in the constraints section.

### P4. `LOG_LEVEL` / `DEBUG` (K19 nit) · 📝 architecture.md

From `core/logging.py`: `LOG_LEVEL` sets the root level. `DEBUG=false` additionally quiets `uvicorn.access` to WARNING. Write that as one line in "Error handling and logging".

### P5. One re-audit · ✔️ verify

The skill caps re-audits at one. Run Stage 8 (zoom-out, `zoom-out-standard`) plus the style reviewer on the revised `architecture.md`, with `README.md` and `development-roadmap.md` as context.

- **Pass condition:** no unsettled Blocker or Major finding.
- Findings already declined in section 4 count as settled and are not re-opened.

### P6. Commit · ✔️ ship

Make three commits on a branch, not on `main`:
1. `fix(qa-execution): run execute_run in threadpool` (route change)
2. `test: isolate test database` (P1)
3. `docs: align architecture, README and roadmap with built system` (doc rewrite, P2–P4)

**Decision needed:** what to do with the review reports. Either move them to `docs/reviews/2026-12-01/` and commit them, or delete them after this plan is done.

## 3. Deferred to roadmap stages (already recorded there)

| Finding | Stage | Why not now |
|---|---|---|
| K11 / CMP-8 / IC-2: LLM contract (schema validation, retries, timeouts, cost) | 3 | Only the mock exists, so there is nothing real to harden. |
| K13: Alembic migrations | 2 | Feature work, not a review fix. |
| CMP-2 / step 1: stories not stored as records | 2 | Feature work. |
| IC-1: background execution (queue and worker) | 6 | Only needed if runs get long. The threadpool fix covers the POC. |
| Steps 4 and 6: PR validation and QA reporting | 5, 7 | Not built. |
| Artifact retention and size limits | 6 | Accepted risk, recorded in the constraints. |

## 4. Declined (settled; do not re-open on re-audit)

| Finding | Reason |
|---|---|
| K1 as a Blocker (full Alternatives section) | Comes from a feature-spec standard that doesn't fit this document (Stage 8 N2). The 4-bullet "Key decisions" list covers it. |
| K12: auth, actor identity, audit trail | Recorded as a POC non-goal and a risk. `TestCaseReview.reviewer_id` exists for later. |
| C6 / IC-2: circuit breakers and degraded mode | YAGNI while the LLM is a mock. |
| C10 / IC-3: heuristic matching tiers | Speculative; explicit-ID matching is a recorded decision. |
| C11 / IC-4: artifact-store interface | No second host exists. |
| CMP-12 / design-1-N5: error-code catalogue | Implementation detail. |

## 5. Effort

| Item | Size |
|---|---|
| P1 | ~30–45 min, including both verifications |
| P2–P4 | ~20 min |
| P5 | One reviewer round, ~2 min of agent time |
| P6 | ~5 min |
