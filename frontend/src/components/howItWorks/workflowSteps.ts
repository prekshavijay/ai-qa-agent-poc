import type { PageId } from '../layout/AppHeader'

export type StepId =
  | 'story'
  | 'analyze'
  | 'generate'
  | 'review'
  | 'approved'
  | 'run'
  | 'mapping'
  | 'execute'
  | 'evidence'
  | 'results'

export type WorkflowStep = {
  id: StepId
  title: string
  subtitle: string
  lane: 'manual' | 'automation'
  /** Centre of the node in the diagram's 1180 x 380 coordinate space. */
  x: number
  y: number
  summary: string
  happens: string[]
  endpoints: string[]
  stores: string[]
  statuses?: { field: string; values: string[] }
  page?: { id: PageId; label: string }
}

export type WorkflowEdge = {
  from: StepId
  to: StepId
  label?: string
}

const MAIN_Y = 90
const AUTO_Y = 290

export const STEPS: WorkflowStep[] = [
  {
    id: 'story',
    title: 'User story',
    subtitle: 'typed or from Jira',
    lane: 'manual',
    x: 85,
    y: MAIN_Y,
    summary: 'A person types a user story, or imports stories that already exist in Jira so nothing is retyped.',
    happens: [
      'Optional story_id and project_id. Without a story_id, one is made from the title (local-<slug>).',
      'Blank acceptance criteria are dropped; text is trimmed.',
      'Jira import: search with JQL, tick issues; the Jira key becomes the story ID and acceptance criteria come from the description or a custom field.',
    ],
    endpoints: ['GET /api/jira/issues?jql=…', 'POST /api/jira/import'],
    stores: [],
    page: { id: 'requirements', label: 'Requirement Analysis' },
  },
  {
    id: 'analyze',
    title: 'Requirement analysis',
    subtitle: 'agent · versioned',
    lane: 'manual',
    x: 250,
    y: MAIN_Y,
    summary:
      'The analysis agent turns the story into requirements, ambiguities, and clarification questions, then the story and result are saved as a new version.',
    happens: [
      'The service builds a deterministic draft that keeps only statements written in the story.',
      'The LLM (the mock by default, or Claude) refines it with structured output; the service checks the reply against the draft.',
      'If the provider is missing, unreachable, or the reply fails the check, the draft is returned.',
      'Re-analyzing identical text with an identical result reuses the latest version.',
      'Optional: Refine story runs four independent reviewers and a resolver; you apply the clearer text as a new version.',
    ],
    endpoints: ['POST /api/requirements/analyze', 'GET /api/stories', 'GET /api/stories/{id}'],
    stores: ['StoryRecord', 'StoryAnalysis (vN, immutable)', 'StoryRequirement rows'],
    statuses: {
      field: 'analysis_status',
      values: ['complete', 'needs_clarification', 'insufficient_input'],
    },
    page: { id: 'stories', label: 'Stories' },
  },
  {
    id: 'generate',
    title: 'Test case generation',
    subtitle: 'agent · traceable',
    lane: 'manual',
    x: 415,
    y: MAIN_Y,
    summary:
      'The generation agent writes positive, negative, boundary, edge, and integration cases, each tied to a requirement ID, and saves them for QA review.',
    happens: [
      'Same agent loop: deterministic draft, LLM refinement, validation, fallback.',
      'Requirement IDs are checked against the stored analysis version; IDs sent by the browser are ignored.',
      'Each case records source_analysis_version. Identical regenerations are skipped as duplicates.',
    ],
    endpoints: ['POST /api/test-cases/generate'],
    stores: ['TestCaseRecord', 'TestCaseVersion v1'],
    page: { id: 'test-cases', label: 'Test Case Generation' },
  },
  {
    id: 'review',
    title: 'QA review',
    subtitle: 'human approval',
    lane: 'manual',
    x: 580,
    y: MAIN_Y,
    summary:
      'A QA reviewer approves, rejects, or asks for clarification. Every edit creates a new immutable version.',
    happens: [
      'Approval is refused while a case needs clarification.',
      'Rejecting requires a comment. Every action is kept in the review history.',
    ],
    endpoints: [
      'POST /api/test-case-management/{id}/approve',
      'POST …/{id}/reject · …/{id}/clarify',
      'PUT /api/test-case-management/{id}',
    ],
    stores: ['TestCaseReview', 'TestCaseVersion vN'],
    statuses: {
      field: 'review_status',
      values: ['pending_review', 'approved', 'rejected', 'needs_clarification'],
    },
    page: { id: 'qa-review', label: 'QA Review' },
  },
  {
    id: 'approved',
    title: 'Approved version',
    subtitle: 'frozen snapshot',
    lane: 'manual',
    x: 745,
    y: MAIN_Y,
    summary:
      'Approval freezes one version of the case. Runs and automation mappings point at that exact version.',
    happens: [
      'Editing an approved case creates a new version; the approved one is unchanged.',
      'When a newer version is approved, older mappings no longer apply until the case is mapped again.',
    ],
    endpoints: ['GET /api/test-case-management/stories/{story_id}/approved'],
    stores: ['TestCaseVersion (is_approved_snapshot)'],
  },
  {
    id: 'run',
    title: 'Execution run',
    subtitle: 'manual results',
    lane: 'manual',
    x: 910,
    y: MAIN_Y,
    summary:
      'A run is created from approved cases. Each case starts as not_run and is pinned to its approved version.',
    happens: [
      'Testers record passed, failed, or blocked by hand.',
      'The run becomes completed only when no case is still not_run.',
    ],
    endpoints: ['POST /api/qa-execution/runs', 'POST /api/qa-execution/runs/{id}/results'],
    stores: ['QaExecutionRun', 'QaExecutionResult'],
    statuses: { field: 'run status', values: ['queued', 'running', 'completed', 'failed'] },
    page: { id: 'qa-execution', label: 'QA Execution' },
  },
  {
    id: 'mapping',
    title: 'Automation mapping',
    subtitle: 'discover · confirm',
    lane: 'automation',
    x: 745,
    y: AUTO_Y,
    summary:
      'Discovery scans e2e/ (Playwright) and backend/tests/ (pytest) for scripts that mention a test case ID. QA confirms each link.',
    happens: [
      'A script matches only when the ID (TC-###) appears in it, in a Playwright tag, or in the test name.',
      'Suggestions arrive as needs_review and are not saved until QA confirms them.',
      'Only mapped links count as automated.',
    ],
    endpoints: ['POST /api/automation-mapping/discover', 'POST /api/automation-mapping'],
    stores: ['AutomationMapping'],
    statuses: { field: 'mapping_status', values: ['needs_review', 'mapped', 'disabled'] },
    page: { id: 'automation-mapping', label: 'Automation Mapping' },
  },
  {
    id: 'execute',
    title: 'Automated execution',
    subtitle: 'local subprocess',
    lane: 'automation',
    x: 910,
    y: AUTO_Y,
    summary:
      'Mapped scripts run one after another as local Playwright or pytest subprocesses, each with a 180 s timeout.',
    happens: [
      'Script paths come from stored mappings and are re-validated; the request never supplies a path.',
      'A second execute call for the same run gets 409 execution_in_progress.',
      'Tests run against their own temporary database, never qa_agent.db.',
    ],
    endpoints: ['POST /api/qa-execution/runs/{id}/execute'],
    stores: ['QaExecutionResult.evidence'],
  },
  {
    id: 'evidence',
    title: 'Evidence',
    subtitle: 'logs · video · trace',
    lane: 'automation',
    x: 1075,
    y: AUTO_Y,
    summary:
      'Output, screenshots, videos, and traces are written per run and case, and served by name.',
    happens: [
      'Written under artifacts/qa-execution/{run_id}/{test_case_id}/.',
      'Artifact names are validated; paths outside the case folder are rejected.',
    ],
    endpoints: ['GET …/runs/{id}/results/{case}/artifacts', 'GET …/artifacts/{name}'],
    stores: ['files on local disk'],
  },
  {
    id: 'results',
    title: 'Results',
    subtitle: 'pass · fail · block',
    lane: 'manual',
    x: 1075,
    y: MAIN_Y,
    summary:
      'Manual and automated outcomes land on the same run. Manual-only cases stay not_run until someone records them.',
    happens: [
      'Counts of passed, failed, blocked, and not_run are recalculated on every result.',
      'Every result points back to the approved version, the test case, the requirement, and the story.',
      'The Reports page turns this into coverage, gaps, a traceability matrix, and run reports, exportable as Markdown or PDF.',
    ],
    endpoints: ['GET /api/qa-execution/runs/{id}', 'GET /api/reports/stories/{id}', 'GET /api/reports/runs/{id}'],
    stores: ['QaExecutionResult'],
    statuses: { field: 'result status', values: ['not_run', 'passed', 'failed', 'blocked'] },
    page: { id: 'reports', label: 'Reports' },
  },
]

export const EDGES: WorkflowEdge[] = [
  { from: 'story', to: 'analyze' },
  { from: 'analyze', to: 'generate', label: 'requirements' },
  { from: 'generate', to: 'review', label: 'cases' },
  { from: 'review', to: 'approved', label: 'approve' },
  { from: 'approved', to: 'run' },
  { from: 'approved', to: 'mapping', label: 'link scripts' },
  { from: 'run', to: 'execute', label: 'execute' },
  { from: 'mapping', to: 'execute' },
  { from: 'execute', to: 'evidence' },
  { from: 'evidence', to: 'results' },
  { from: 'run', to: 'results', label: 'manual' },
]

/** Order the tour visits the steps in. */
export const TOUR: StepId[] = [
  'story',
  'analyze',
  'generate',
  'review',
  'approved',
  'run',
  'mapping',
  'execute',
  'evidence',
  'results',
]

export const PLANNED = [
  {
    title: 'Live Claude check',
    stage: 'Stage 3',
    text: 'Run analysis, generation, and refinement against the real model and tune the prompts on its output.',
  },
  {
    title: 'PR validation',
    stage: 'Stage 5',
    text: 'Read a pull request diff, summarise its risk, and suggest which approved test cases to re-run.',
  },
  {
    title: 'Defect drafts',
    stage: 'Stage 4',
    text: 'Turn a failed result into a defect draft with steps, expected and actual results, and evidence.',
  },
]
