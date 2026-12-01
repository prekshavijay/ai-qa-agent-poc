import { test, expect } from '@playwright/test'
import { API_BASE, apiPost } from './helpers'

const STORY_ID = `E2E-STORY-${Date.now()}`

const story = (criteria: string[]) => ({
  story_id: STORY_ID,
  project_id: 'E2E',
  title: 'Export monthly report',
  description: 'As a manager, I want to export the monthly report as CSV.',
  acceptance_criteria: criteria,
})

test('Stories page shows every analysis version of a stored story', async ({ page, request }) => {
  const v1 = await apiPost(request, `${API_BASE}/api/requirements/analyze`,
    story(['The export contains one row per order.']))
  expect(v1.status).toBe(200)
  expect((v1.body as { analysis_version: number }).analysis_version).toBe(1)

  const v2 = await apiPost(request, `${API_BASE}/api/requirements/analyze`,
    story(['The export contains one row per order.', 'The file name includes the month.']))
  expect((v2.body as { analysis_version: number }).analysis_version).toBe(2)

  await page.goto('/')
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('button', { name: 'Stories' }).click()
  await expect(page.getByRole('heading', { name: 'Stories', level: 1 })).toBeVisible()

  await page.getByRole('list', { name: 'Stored stories' })
    .getByRole('button', { name: new RegExp(STORY_ID) }).click()

  const versions = page.getByRole('list', { name: 'Analysis versions' })
  await expect(versions.getByRole('button', { name: /^v2 / })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByText('The file name includes the month.').first()).toBeVisible()

  await versions.getByRole('button', { name: /^v1 / }).click()
  await expect(page.getByText('Story text analyzed in v1')).toBeVisible()
  await expect(page.getByText('The file name includes the month.')).toHaveCount(0)

  // No test cases yet, so the story can be deleted.
  page.once('dialog', (dialog) => void dialog.accept())
  await page.getByRole('button', { name: 'Delete story' }).click()
  await expect(page.getByRole('button', { name: new RegExp(STORY_ID) })).toHaveCount(0)
})
