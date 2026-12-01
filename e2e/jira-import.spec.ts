import { test, expect } from '@playwright/test'

test('Import stories from Jira and open one without typing it', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('button', { name: 'Requirement Analysis' }).click()
  await page.getByRole('tab', { name: 'Import from Jira' }).click()

  await expect(page.getByLabel('JQL')).toHaveValue('project = SHOP ORDER BY key')
  await page.getByRole('button', { name: 'Search Jira' }).click()

  const issues = page.getByRole('list', { name: 'Jira issues' })
  await expect(issues.getByRole('listitem')).toHaveCount(2)
  await expect(issues).toContainText('2 criteria (from description)')

  await page.getByRole('checkbox', { name: 'Select SHOP-101' }).check()
  await page.getByRole('button', { name: /Import and analyze 1 selected/ }).click()

  const results = page.getByRole('list', { name: 'Import results' })
  await expect(results).toContainText('SHOP-101 imported as v1')
  await expect(issues).toContainText('imported · v1')

  await results.getByRole('button', { name: 'Open analysis' }).click()
  await expect(page.getByText('Saved as version 1 of story SHOP-101')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Story refinement' })).toBeVisible()

  // The imported text is in the form too, so switching tabs shows it.
  await page.getByRole('tab', { name: 'Write a story' }).click()
  await expect(page.getByLabel('Story title')).toHaveValue('Save a card at checkout')
  await expect(page.getByLabel('Story ID (optional)')).toHaveValue('SHOP-101')
})
