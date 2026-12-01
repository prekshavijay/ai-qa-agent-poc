import { test, expect } from '@playwright/test'
import { API_BASE, apiPost } from './helpers'

const shotDir = process.env.REPORT_SHOT_DIR

test('Reports show coverage, traceability, and run results, with Markdown export', async ({ page, request }) => {
  const storyId = `E2E-RPT-${Date.now()}`
  const analysis = await apiPost(request, `${API_BASE}/api/requirements/analyze`, {
    story_id: storyId,
    title: 'Reset a forgotten password',
    description: 'As a registered user, I want to reset my password by email.',
    acceptance_criteria: [
      'Given a registered email, when the user submits the reset form, then the system sends a reset link to that email.',
      'The reset link expires after 30 minutes.',
    ],
  })
  await apiPost(request, `${API_BASE}/api/test-cases/generate`, analysis.body)
  const listed = await request.get(`${API_BASE}/api/test-case-management/stories/${storyId}`)
  const cases = ((await listed.json()) as { test_cases: Array<{ test_case_id: string; needs_clarification: boolean }> })
    .test_cases.filter((c) => !c.needs_clarification).slice(0, 2)
  for (const c of cases) {
    await apiPost(request, `${API_BASE}/api/test-case-management/${c.test_case_id}/approve?story_id=${storyId}`, { comments: 'ok' })
  }
  const run = await apiPost(request, `${API_BASE}/api/qa-execution/runs`, {
    story_id: storyId, test_case_ids: cases.map((c) => c.test_case_id), trigger_source: 'manual',
  })
  const runId = (run.body as { run_id: string }).run_id
  await apiPost(request, `${API_BASE}/api/qa-execution/runs/${runId}/results`, {
    test_case_id: cases[0].test_case_id, status: 'passed', actual_result: 'Reset email received.', evidence: { source: 'manual' },
  })
  await apiPost(request, `${API_BASE}/api/qa-execution/runs/${runId}/results`, {
    test_case_id: cases[1].test_case_id, status: 'failed', actual_result: 'Link did not expire.', evidence: { source: 'manual' },
  })

  await page.setViewportSize({ width: 1360, height: 1000 })
  await page.goto('/')
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('button', { name: 'Reports' }).click()
  await expect(page.getByRole('heading', { name: 'QA Reports', level: 1 })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Totals' })).toContainText('Requirement coverage')
  if (shotDir) await page.screenshot({ path: `${shotDir}/reports-summary.png`, fullPage: true })

  await page.getByRole('button', { name: new RegExp(storyId) }).click()
  await expect(page.getByRole('heading', { name: 'Reset a forgotten password', level: 2 })).toBeVisible()
  await expect(page.getByText('Failing', { exact: false }).first()).toBeVisible()
  await expect(page.locator('table').filter({ hasText: cases[0].test_case_id })).toContainText('✓ Passed')
  if (shotDir) await page.screenshot({ path: `${shotDir}/reports-story.png`, fullPage: true })

  const download = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Download Markdown' }).click()
  expect((await download).suggestedFilename()).toBe(`qa-report-${storyId}.md`)

  await page.getByRole('button', { name: runId }).click()
  await expect(page.getByRole('heading', { name: runId, level: 2 })).toBeVisible()
  await expect(page.getByRole('list', { name: 'Result counts' }).first()).toContainText('Passed 1')
  await expect(page.getByRole('list', { name: 'Result counts' }).first()).toContainText('Failed 1')
  if (shotDir) await page.screenshot({ path: `${shotDir}/reports-run.png`, fullPage: true })
})
