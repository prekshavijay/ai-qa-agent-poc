import { defineConfig, devices } from '@playwright/test'
import path from 'node:path'
import { E2E_FRONTEND_URL, isolatedGlobalTeardown, isolatedWebServers } from './playwright.servers'

const outputDir =
  process.env.QA_EXECUTION_OUTPUT_DIR ||
  path.join(__dirname, 'artifacts', 'qa-execution', '_tmp')

/**
 * Headless Playwright config used by Step 5C automated execution.
 * Mirrors the main project settings but forces headless mode and writes
 * browser artifacts into the run-specific output directory.
 */
export default defineConfig({
  webServer: isolatedWebServers,
  globalTeardown: isolatedGlobalTeardown,
  testDir: './e2e',
  testIgnore: ['**/_mapping_fixtures/**'],
  fullyParallel: false,
  workers: 1,
  timeout: 120_000,
  expect: { timeout: 30_000 },
  outputDir,
  reporter: [
    ['list'],
    ['json', { outputFile: path.join(outputDir, 'playwright-results.json') }],
  ],
  use: {
    baseURL: E2E_FRONTEND_URL,
    headless: true,
    viewport: { width: 1280, height: 720 },
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    trace: 'retain-on-failure',
    screenshot: 'on',
    video: {
      mode: 'on',
      size: { width: 1280, height: 720 },
    },
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'], channel: undefined, headless: true },
    },
  ],
})
