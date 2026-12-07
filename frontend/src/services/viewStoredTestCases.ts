import type { TestCase, TestCaseGenerationResponse } from '../types/testCases'
import type { ManagedTestCase, StoryTestCaseSummary } from '../types/testCaseManagement'
import { fetchStoryTestCases } from './testCaseManagement'

function toTestCase(item: ManagedTestCase): TestCase {
  return {
    test_case_id: item.test_case_id,
    title: item.title,
    objective: item.objective,
    requirement_id: item.requirement_id,
    acceptance_criterion_id: item.acceptance_criterion_id,
    test_type: item.test_type,
    priority: item.priority,
    preconditions: item.preconditions,
    test_data: item.test_data,
    steps: item.steps,
    expected_result: item.expected_result,
    automation_suitability: item.automation_suitability,
    assumptions: item.assumptions,
    needs_clarification: item.needs_clarification,
  }
}

export function summaryToGenerationView(
  summary: StoryTestCaseSummary,
  storySummary?: string,
): TestCaseGenerationResponse {
  const total = summary.total
  return {
    story_id: summary.story_id,
    story_summary:
      storySummary ?? `Previously generated test cases for ${summary.story_id}.`,
    test_cases: summary.test_cases.map(toTestCase),
    skipped_requirements: [],
    generation_status: total > 0 ? 'complete' : 'no_test_cases',
    provider: 'stored',
    provider_note:
      'Showing previously generated test cases. Open QA Review to approve, reject, or edit them.',
    summary: `Loaded ${total} saved test case(s) for story ${summary.story_id} (${summary.pending_review} pending review, ${summary.approved} approved).`,
    persistence: {
      status: 'saved',
      saved_count: total,
      skipped_duplicates: 0,
      warning: null,
      error: null,
    },
  }
}

export async function loadStoredTestCases(
  storyId: string,
  storySummary?: string,
): Promise<TestCaseGenerationResponse> {
  const summary = await fetchStoryTestCases(storyId)
  return summaryToGenerationView(summary, storySummary)
}
