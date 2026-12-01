import { test, expect } from '@playwright/test'

test('How it works page walks through the workflow steps', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('button', { name: 'How it works' }).click()
  await expect(page.getByRole('heading', { name: 'How it works', level: 1 })).toBeVisible()

  await page.getByRole('button', { name: 'Step 8: Automated execution' }).click()
  await expect(page.getByText('Step 8 of 10: Automated execution')).toBeVisible()
  await expect(page.getByText('POST /api/qa-execution/runs/{id}/execute')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Play tour' })).toBeVisible()

  await page.getByRole('button', { name: 'Next →' }).click()
  await expect(page.getByText('Step 9 of 10: Evidence')).toBeVisible()

  await page.getByRole('button', { name: 'Step 4: QA review' }).click()
  await page.getByRole('button', { name: 'Open QA Review →' }).click()
  await expect(page.getByRole('button', { name: 'QA Review', exact: true })).toHaveAttribute('aria-current', 'page')
})
