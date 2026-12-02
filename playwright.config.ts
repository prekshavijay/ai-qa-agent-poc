import { defineConfig, devices } from '@playwright/test'
import path from 'node:path'
import { E2E_FRONTEND_URL, isolatedGlobalTeardown, isolatedWebServers } from './playwright.servers'

const ARTIFACTS = path.join(__dirname, 'artifacts', 'test-execution')

export default defineConfig({
  webServer: isolatedWebServers,
  globalTeardown: isolatedGlobalTeardown,
  testDir: './e2e',
  testIgnore: ['**/_mapping_fixtures/**'],
  fullyParallel: false,
  workers: 1,
  timeout: 180_000,
  expect: { timeout: 30_000 },
  reporter: [['list'], ['json', { outputFile: path.join(ARTIFACTS, 'playwright-results.json') }]],
  use: {
    baseURL: E2E_FRONTEND_URL,
    headless: false,
    viewport: { width: 1440, height: 900 },
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: {
      mode: 'on',
      size: { width: 1440, height: 900 },
    },
    launchOptions: {
      slowMo: 250,
    },
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'], channel: undefined },
    },
  ],
  outputDir: path.join(ARTIFACTS, 'playwright-output'),
})
