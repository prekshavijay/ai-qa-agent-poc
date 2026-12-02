# Stage 6: Comprehension Test

- **Target:** `docs/architecture.md` (FeatureRange: lines 1–82; DetailedRange: N/A)
- **Reviewer:** `egm-comprehension`, dispatched directly, with no document standard and no Goldfish context. It read only the target document.
- **Failed reviewers:** none

## FeatureRange paraphrase (lines 1-82)

**What this proposes**
The document describes the architecture of a proof-of-concept "AI QA Agent". The agent is meant to help with six parts of QA work: writing user stories, generating test cases, supporting manual QA, validating PRs, running automated tests, and producing final QA reports. The backend is a layered FastAPI app with API, Schemas, Services, Agents, Integrations, Models, Database and Core layers. The frontend is a React, TypeScript and Vite app. The database is SQLite for now, and switching to PostgreSQL later should only need a different `DATABASE_URL`. LLM access goes through a provider-agnostic `LLMClient`. Today the only provider is a deterministic mock, and a real vendor adapter can be registered later.

**How the existing system works, per this document**
The document says only the foundation exists so far: the API shell, the database setup, the frontend shell and the LLM abstraction ("Stage 1", line 15). Line 45 then describes several domain services that seem to exist already:
- A requirement analysis service pulls requirements out of a story.
- A test case generation service turns requirement IDs into test cases.
- A QA execution service creates runs from an approved snapshot.
- An automation mapping service finds Playwright and pytest scripts and links them to test cases. Only links that QA has confirmed count as automated.
- An automated execution step runs the mapped scripts locally and saves evidence under `artifacts/qa-execution/`.

I cannot tell from the document how these services connect into one flow, what data they share, or which of the six lifecycle steps they cover.

## DetailedRange paraphrase

N/A. The document has no implementation-plan section.

## Findings

**1. Major: the document contradicts itself on what is built (lines 15-16 vs. line 45)**
Lines 15-16 say only the foundation exists in Stage 1 and that "domain features will be added incrementally". Line 45 describes five domain services as if they already exist, in the present tense. A new reader cannot tell whether those services are built, partly built or planned. "Stage 1" is also never defined, and there is no list of later stages, even though line 24 says the roadmap lives in `docs/`.

**2. Major: the six lifecycle steps are not mapped to any components (lines 8-13)**
Six capabilities are listed. Only some match the services named on line 45:
- User story creation: no component handles it. Line 45 only consumes a "story".
- Test case generation: the test case generation service.
- Manual QA support: probably the QA execution service, but this is not stated.
- PR validation: no component.
- Automated testing: automation mapping plus automated execution.
- Final QA reporting: no component.

The reader cannot see which capabilities are covered and which are still gaps.

**3. Major: "Agent" is not defined, and its line with Services is unclear (lines 34, 42-43, 45)**
Line 34 says Agents do "agent orchestration (separate from business logic)". Line 43 says agents "orchestrate validation, services, and integrations". The document does not say:
- what an agent is in this project (an LLM-driven loop, or just a workflow coordinator);
- what the agents validate;
- which agents exist. Line 42 only says requirement analysis and test case generation routes "call their agents", without naming the agents or describing what they do.

The project's central concept, given its name, is left undefined.

**4. Major: line 45 packs too many undefined terms into one paragraph**
These project-specific terms appear without a definition:
- "story": a user story, but from where? Jira, user input, or the user story creation step?
- "requirement IDs": who assigns them, and in what format?
- "runs": the unit of QA execution, never described.
- "current approved snapshot": a snapshot of what (test cases?), approved by whom, and through what process?
- "version id": the version of what?
- "QA-confirmed `mapped` links": `mapped` looks like a status value, but the other statuses and the confirmation step are not described.
- "tags": where tags are declared in Playwright and pytest scripts, and how they are written.
- "evidence": what is captured (logs, screenshots, exit codes?).

The paragraph describes a full workflow (requirements, then test cases, then approved snapshot, then runs, then mapping, then automated execution) but writes it as a list of rules, so the reader has to reconstruct the order. A short step-by-step flow, or a diagram, would fix this.

**5. Major: there is no data model**
Line 36 lists a Models layer (SQLAlchemy entities), but the document never names the entities or how they relate. Line 45 implies several: stories, requirements, test cases, snapshots, runs, results, script mappings. Without a data model, the reader cannot follow how the services share state.

**6. Major: roles, approval and authentication are missing**
The words "approved" and "QA-confirmed" (line 45) imply human roles and approval actions. The document never says who the users are, whether there is any authentication, or how an approval is recorded.

**7. Major: the integrations are listed but not described (line 35)**
Jira, Git and SonarQube are named as integrations, but nothing explains what each is used for or whether it exists yet. Only the LLM integration is described (lines 55-63). PR validation (line 11) probably depends on Git and SonarQube, but the document does not say so.

**8. Nit: it is unclear what the LLM is used for (lines 61-63)**
Line 63 says only the requirement analysis service is unaffected by swapping providers. It does not say whether test case generation or the agents also call the LLM. The document also does not say:
- which `LLM_PROVIDER` values exist besides empty or `mock`;
- where the mock "records that no external model was called" (line 61): a database field, a log, or a response field?
- which environment variables hold the credentials (line 62).

**9. Nit: the layout and paths are incomplete (lines 20-25, 31-38, 45)**
- The layout diagram leaves out `e2e/` and `artifacts/qa-execution/`, which line 45 refers to.
- The paths in the table (`app/api/` and so on) are presumably relative to `backend/`, but the document does not say so.
- Line 45 does not say which directory `artifacts/` is relative to.

**10. Nit: the migration approach is unstated (line 37)**
"Migrations hook points" does not say whether Alembic or another tool is used, or how the schema gets created today.

**11. Nit: the configuration section depends on another file (lines 74-75)**
The settings are only listed in `backend/.env.example`, which is outside this document. The document mentions `DATABASE_URL`, `LLM_PROVIDER`, `LOG_LEVEL` and `DEBUG` in passing, but has no table of settings. Line 75 does not say which directory the `.env` file goes in.

**12. Nit: the runtime connection and error types are undefined (lines 67-70, 80)**
- The document never explains how the frontend reaches the backend: base URL, CORS, or the shape of the API.
- "Domain" errors (line 80) are not defined. There is no list of domain exception types or error `code` values.

---

## Overlap with Stage 5 (orchestrator note)

Comprehension findings 1, 3, 4 and 5 match Stage 5 items C1, C5, C3 and C4 in `zoom_out_report.md`. This reviewer reached them independently, without the README or the code, which confirms the document alone does not answer these questions.

New in this stage:
- #2: the lifecycle steps are not mapped to components.
- #6: roles and approval are not described.
- #7: the purpose of each integration is not described.
- #8–#12: smaller gaps that keep the document from standing on its own.
