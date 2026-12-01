# Stage 7: Critic Review, Round 1

- **Target:** `docs/architecture.md`, FeatureRange lines 1–82 (`full file`)
- **Goldfish context:** `README.md`
- **Reviewers:**
  - `egm-design` (`feature-spec-standard`): completed
  - `egm-structural` (`feature-spec-standard`): completed
  - `egm-style` (no standard): completed
- **Failed reviewers:** none
- **Round status:** Not clean. There are unresolved Blocker and Major findings.

**Verdict:** The document fails the feature-spec standard. It describes where code lives, not a design. Two problems are serious:

- Sections the standard requires are missing: Problem Statement, Goals and Non-Goals, Alternatives, and Risks.
- The document contradicts itself about what is already built.

Raw findings: design 3🔴 9🟡 5🟢, structural 2🔴 5🟡 5🟢, style 0🔴 6🟡 11🟢. After merging duplicates there are 21 consolidated items.

## Consolidated findings

Raw finding IDs use the format `<reviewer>-<round>-<n>`. Prefixes: `design` = design critic, `struct` = structural, `style` = style. Earlier-stage tags: `ZO`/`IC` = Stage 5 (zoom-out / inventive catalyst), `CMP` = Stage 6 (comprehension).

### 🔴 Blockers

| ID | Finding | Lines | Raw findings | Earlier stages |
|---|---|---|---|---|
| K1 | **No Alternatives Considered section.** The standard requires one. Decisions such as SQLite-first, local subprocess execution, ID/tag-only matching, the home-grown `LLMClient` and the Agents/Services split are presented with no rejected options. | whole doc | design-1-B1, struct-1-1 | none |
| K2 | **No Risks & Mitigations section.** It should cover: <br>• subprocess code execution <br>• serving files from disk over HTTP <br>• no authentication <br>• SQLite concurrency <br>• LLM failure and hallucination <br>• artifact disk growth | whole doc | design-1-B2, struct-1-2 | ZO-8 |
| K3 | **No Problem Statement or Goals / Non-Goals.** The document doesn't name the users or the problem being solved. PR validation and final QA reporting (lines 11, 13) have no architecture and no stated status. | 3–16 | design-1-B3, struct-1-3 | CMP-2 |

### 🟡 Majors

| ID | Finding | Lines | Raw findings | Earlier stages |
|---|---|---|---|---|
| K4 | **Scope statement contradicts content.** Lines 15–16 say "foundation only", but line 45 and the code show five domain features are built. The README has the same contradiction (lines 5, 122, 171, 173 vs 130–137). | 15–16, 42, 45 | design-1-M1, struct-1-4, style-1-M1 | ZO-1, CMP-1 |
| K5 | **No data flow or domain model.** The pipeline (story → … → evidence), the entities (snapshot/version, run, result, mapping, artifact) and their state transitions (approval, mapping status, run status) are all missing. | 18–46 | design-1-M2, struct-1-6 | ZO-2, ZO-3, CMP-4, CMP-5 |
| K6 | **Line 45 holds five services' rules in one paragraph of roughly 110–120 words.** It can't be scanned, and the owner of "Automated execution" is not named. | 45 | struct-1-5, style-1-M2, design-1-N1 | ZO-2 |
| K7 | **The routing rule covers only two of five areas.** The document doesn't say whether QA execution and automation mapping routes call agents or services. | 31, 42–43 | style-1-M4, design-1-M2 (part) | ZO-6, CMP-3 |
| K8 | **Subprocess execution is an unexamined security and operations risk.** <br>• Any file under `backend/tests/` or `e2e/` can be mapped and run with API privileges. <br>• There is no auth, and the README binds to `0.0.0.0`. <br>• Timeout values, sync vs async, concurrency, duplicate execute calls and process-tree cleanup are all unspecified. | 45 | design-1-M3 | ZO-4, IC-1 (verified: `async def` route calls blocking `subprocess.run`) |
| K9 | **The artifact download endpoint has no stated controls.** There is no path-traversal rule, file-type allow-list, size cap or retention policy. | 45 | design-1-M4 | IC-4 |
| K10 | **Test isolation and SQLite contention are unaddressed.** <br>• It isn't stated whether pytest runs share `qa_agent.db`. <br>• SQLite allows one writer at a time, so locking risk is unaddressed. <br>• It isn't stated when PostgreSQL becomes required. | 45, 50–53 | design-1-M5 | IC-1 (liability) |
| K11 | **LLM contract and claims are weak.** <br>• `complete` / `is_available` don't cover schema validation, retries, timeouts or cost. <br>• The "no invented requirements" guarantee has no stated enforcement. <br>• The line 63 swap claim is unverified and names only one consumer; test-case generation also uses the LLM (README line 112). | 55–63, 45 | design-1-M6, style-1-M5 | IC-2, ZO-6, CMP-8 |
| K12 | **"Approved" and "QA-confirmed" are trust boundaries with no actor identity, auth or audit trail.** | 45 | design-1-M7 | CMP-6 |
| K13 | **Schema evolution is unexplained.** "Migrations hook points" is undefined, schema creation today is not described, and moving data from SQLite to PostgreSQL is not addressed. | 37/38, 48–53 | design-1-M8, style-1-N5 | ZO-7, CMP-10 |
| K14 | **The mapping convention is undefined.** The ID/tag marker syntax and location, the cardinality, and invalidation on rename, delete or new version are all missing. | 45 | design-1-M9 | IC-3, CMP-4 |
| K15 | **The layout tree leaves out `e2e/` and `artifacts/`.** The document doesn't say whether artifacts are generated or git-ignored. | 20–25, 45 | struct-1-7, style-1-M3 | CMP-9 |
| K16 | **Terms that can't be tested.** "decides what is a requirement", "does not invent unsupported behaviour" and "current approved snapshot" are vague. "snapshot", "version" and "version id" appear to mean one thing; pick one term ("approved version"). | 45 | style-1-M6 | CMP-4 |

### 🟢 Nits

| ID | Finding | Lines | Raw findings |
|---|---|---|---|
| K17 | Jira, Git and SonarQube are listed as existing integrations; mark them as planned. Say which layer owns the subprocess runner. Drop the "…". | 35 | design-1-N2, style-1-N4 (ZO-5, ZO-7, CMP-7) |
| K18 | Path roots are inconsistent: the table is relative to `backend/`, line 45 to the repo root. Line 75 `.env` also drops the `backend/` prefix. | 31–38, 45, 75 | struct-1-8, style-1-N7, style-1-N11 |
| K19 | Wording: <br>• "foundational" (5) <br>• "full" (6) <br>• repeated thin-routes rule (31/34/42) <br>• "stable interfaces" (44) <br>• "engine-agnostic" claimed but not exercised (52) <br>• where the mock records "no external model" (61) <br>• "All runtime settings" also covers frontend `VITE_*` (74) <br>• `LOG_LEVEL` / `DEBUG` precedence (81) | various | style-1-N1, N2, N3, N6, N9, N10, N11 |
| K20 | Formatting: <br>• the code fence has no language tag (20) <br>• bullet punctuation is mixed (59–63) <br>• double blank line (46–47) <br>• roadmap and README are not linked (16, 24, 74) | various | struct-1-9, 10, 11, 12; style-1-N8 |
| K21 | Gaps: <br>• relative SQLite path creates a new database depending on the working directory (50) <br>• the frontend has no page/flow list <br>• there is no configuration variable table <br>• no mapping of subprocess/LLM failures to error codes or result statuses | 50, 65–81 | design-1-N3, N4, N5 (CMP-11, CMP-12) |

---

## Raw findings: egm-design (design critic)

**Verdict: FAIL** (3 Blocker, 9 Major, 5 Nit).

- **design-1-B1 (Blocker, whole doc):** No Alternatives section. Options never weighed: SQLite-first vs PostgreSQL; local subprocess vs CI/queue/container; ID/tag vs heuristic/LLM matching; custom `LLMClient` vs a multi-provider library; the Agents/Services split.
- **design-1-B2 (Blocker, whole doc):** No Risks & Mitigations section. Should cover subprocess security, serving artifacts, no auth, SQLite concurrency, LLM failure/hallucination, artifact disk growth.
- **design-1-B3 (Blocker, 3–16):** No Problem Statement or Goals/Non-Goals. Users are not named. PR validation and final reporting have no architecture or stated status.
- **design-1-M1 (Major, 15–16 vs 42, 45, 63):** The document contradicts itself on what is built, and the README does too. Fix: add a current-state table (capability / implemented / stage).
- **design-1-M2 (Major, 40–45):** No entity list, flow diagram, or state machines for approval, mapping and run. Only two agents are named.
- **design-1-M3 (Major, 45):** Arbitrary code under `backend/tests/` or `e2e/` can run with API privileges, with no auth and a `0.0.0.0` bind. Timeouts, sync/async, concurrency, duplicate calls, process-group kill and host prerequisites are all unstated.
- **design-1-M4 (Major, 45):** No path sanitisation, type allow-list, size cap or retention for the artifact endpoint.
- **design-1-M5 (Major, 45, 50–53):** pytest isolation from the live DB is not stated. SQLite allows one writer at a time; mitigations (WAL, short transactions) and the point where PostgreSQL becomes required are missing.
- **design-1-M6 (Major, 55–63):** The `LLMClient` contract lacks schema validation, malformed-output handling, retries, timeouts, rate limits and cost. The mock hides these failure modes. The grounding mechanism for "no invented requirements" is not described.
- **design-1-M7 (Major, 45):** Approve and confirm actions have no identity or audit trail. Either declare that as a non-goal and risk, or specify it.
- **design-1-M8 (Major, 37, 48–53):** How the schema is created is not stated. There are no migrations before Alembic, and data migration from SQLite to PostgreSQL is not addressed.
- **design-1-M9 (Major, 45):** The marker convention, cardinality, and invalidation on script rename or new version are undefined.
- **design-1-N1 (Nit, 45):** Split the five-service bullet.
- **design-1-N2 (Nit, 35):** Mark Jira, Git and SonarQube as planned.
- **design-1-N3 (Nit, 50):** The relative SQLite path depends on the working directory.
- **design-1-N4 (Nit, 65–75):** No page/flow list; no configuration variable table.
- **design-1-N5 (Nit, 77–81):** Failures are not mapped to error codes or result statuses.

## Raw findings: egm-structural

The heading hierarchy is clean: H1, then H2 sections with one H3 at line 40, and no skipped levels. **Verdict: does not pass the standard.**

- **struct-1-1 (Blocker):** No Alternatives Considered section.
- **struct-1-2 (Blocker):** No Risks & Mitigations section.
- **struct-1-3 (Major, 3–16):** No Problem Statement or Goals/Non-Goals. The README's "not included" list (169–175) is not repeated or linked.
- **struct-1-4 (Major, 15–16 vs 45, 35):** The scope statement contradicts the content. There is no current-vs-planned structure.
- **struct-1-5 (Major, 45):** Five domain services are packed into one bullet, while infrastructure topics each get their own H2.
- **struct-1-6 (Major, 18–46):** No data flows; the approved-version snapshot model is not described.
- **struct-1-7 (Major, 20–25):** The layout tree leaves out `e2e/` and `artifacts/qa-execution/`.
- **struct-1-8 (Nit):** Path roots are inconsistent.
- **struct-1-9 (Nit, 20):** The code fence has no language tag.
- **struct-1-10 (Nit, 59–63):** Bullet punctuation is mixed.
- **struct-1-11 (Nit, 46–47):** Double blank line.
- **struct-1-12 (Nit, 16, 24, 74):** The roadmap and README are not linked.

## Raw findings: egm-style

No style standard was supplied, so audit vector 4 was not applied.

- **style-1-M1 (Major, 15–16 vs 42–45):** The scope claim is not calibrated. Update the Stage 1 statement or mark line 45 as planned.
- **style-1-M2 (Major, 45):** The bullet is about 110 words and covers five components. Split it into a sub-list or table. Name the owner of automated execution.
- **style-1-M3 (Major, 20–25):** The layout leaves out `e2e/`, `backend/tests/` and `artifacts/`.
- **style-1-M4 (Major, 31, 42–43):** The routing rule covers two of five areas. State the rule for all routes or name the exceptions.
- **style-1-M5 (Major, 63):** The swap claim is unverified and its scope is too narrow (test-case generation also uses the mock). Suggested rewording: "Services depend only on `LLMClient`; adding an adapter requires registering it in `get_llm_client()`."
- **style-1-M6 (Major, 45):** The rules can't be tested as written. Example rewrite: "every generated case references at least one requirement ID present in the input". Unify on "approved version".
- **style-1-N1 (5):** "foundational" is filler and repeats the title.
- **style-1-N2 (6):** "full" overstates the scope.
- **style-1-N3 (31, 34, 42):** The thin-routes and separation rules are stated more than once.
- **style-1-N4 (35):** Integrations are listed as if they exist, and the "…" is open-ended. Name the layer that owns the runner.
- **style-1-N5 (38):** "migrations hook points" is jargon. Replace with "Alembic migrations (planned, Stage 2)".
- **style-1-N6 (44):** "stable interfaces" can't be measured.
- **style-1-N7 (45):** Path bases are inconsistent.
- **style-1-N8 (46–47):** Double blank line.
- **style-1-N9 (52):** The portability claim is not verified. Calibrate it.
- **style-1-N10 (61):** Doesn't say where "no external model was called" is recorded.
- **style-1-N11 (74–75, 81):** Narrow to "All backend runtime settings". The `.env` path is missing its `backend/` prefix. `LOG_LEVEL` / `DEBUG` precedence is not stated.

Lines the style reviewer marked KEEP: 50–51, 53, 57–60, 62, 67–70, 79–80.
