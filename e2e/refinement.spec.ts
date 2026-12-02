import { test, expect } from '@playwright/test'
import { fillStoryForm } from './helpers'

test('Refine a vague story, fill placeholders, and apply it as version 2', async ({ page }) => {
  const storyId = `E2E-REF-${Date.now()}`
  await page.goto('/')
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('button', { name: 'Requirement Analysis' }).click()
  await fillStoryForm(page, {
    storyId,
    title: 'Fast checkout',
    description: 'As a shopper, I want checkout to be fast so that I finish my order.',
    acceptanceCriteria: ['The checkout page should load quickly.', 'The shopper can pay with a saved card.'],
  })
  await page.getByRole('button', { name: 'Analyze Requirements' }).click()
  await expect(page.getByText(`Saved as version 1 of story ${storyId}`)).toBeVisible()

  const panel = page.getByRole('region', { name: 'Story refinement' })
  await panel.getByRole('button', { name: 'Refine story' }).click()
  await expect(panel.getByRole('list', { name: 'Reviewer results' }).getByRole('listitem')).toHaveCount(4)
  await expect(panel.getByRole('list', { name: 'Findings' })).toContainText('Ambiguity')
  await expect(panel.getByText(/Open questions for the product owner/)).toBeVisible()

  // Placeholders block applying until they are filled in or unticked.
  const apply = panel.getByRole('button', { name: 'Apply as new version' })
  await expect(apply).toBeDisabled()

  const p1 = panel.getByLabel('Criterion P1')
  await p1.fill('Given a shopper with items in the cart, when they open checkout, then the checkout page is shown.')
  const p2 = panel.getByLabel('Criterion P2')
  await p2.fill('Given a shopper with a saved card, when they pay, then the shopper can pay with a saved card.')
  // Untick every remaining criterion that still has a placeholder.
  for (const id of ['P3', 'P4']) {
    const box = panel.getByRole('checkbox', { name: new RegExp(`Keep ${id}`) })
    if (await box.count()) await box.uncheck()
  }
  await expect(apply).toBeEnabled()
  await apply.click()

  await expect(page.getByText(`Saved as version 2 of story ${storyId}`)).toBeVisible()
  await expect(page.getByLabel('Story title')).toHaveValue('Fast checkout')
})
