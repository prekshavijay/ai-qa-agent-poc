/**
 * Isolated servers for Playwright runs.
 *
 * Specs drive the app through the browser, so whatever backend they reach is
 * where their data lands. Instead of the developer's live stack
 * (backend :8000 + Vite :5173 + qa_agent.db), every Playwright run starts its
 * own backend on :8001 with a throwaway SQLite database, and its own Vite dev
 * server on :5174 that proxies /api to that backend.
 *
 * Both Playwright configs import this file. Ports are strict: if :8001 or
 * :5174 is already in use the run fails instead of silently reusing a server.
 */
import type { PlaywrightTestConfig } from '@playwright/test'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

const ROOT = __dirname

export const E2E_API_PORT = 8001
export const E2E_FRONTEND_PORT = 5174
export const E2E_FAKE_JIRA_PORT = 8099
export const E2E_API_BASE = `http://127.0.0.1:${E2E_API_PORT}`
export const E2E_FRONTEND_URL = `http://127.0.0.1:${E2E_FRONTEND_PORT}`

// Playwright evaluates the config in the runner and again in each worker.
// Pin the temp DB folder in the environment on first load so all of them
// agree on one path; workers inherit it from the runner.
if (!process.env.E2E_DB_DIR) {
  process.env.E2E_DB_DIR = fs.mkdtempSync(path.join(os.tmpdir(), 'qa-agent-e2e-'))
}
export const E2E_DB_DIR = process.env.E2E_DB_DIR
process.env.E2E_API_BASE = E2E_API_BASE
process.env.E2E_FRONTEND_URL = E2E_FRONTEND_URL

// Automated execution sets QA_BACKEND_PYTHON to the backend's own interpreter.
// Manual runs fall back to the venv described in the README.
const backendPython =
  process.env.QA_BACKEND_PYTHON || path.join(ROOT, 'backend', '.venv', 'bin', 'python')

export const isolatedWebServers: PlaywrightTestConfig['webServer'] = [
  {
    // Fake Jira Cloud API so the import flow is tested without a real site.
    command: `"${backendPython}" e2e/fake_jira.py ${E2E_FAKE_JIRA_PORT}`,
    cwd: ROOT,
    url: `http://127.0.0.1:${E2E_FAKE_JIRA_PORT}/`,
    reuseExistingServer: false,
    timeout: 30_000,
  },
  {
    command: `"${backendPython}" -m uvicorn app.main:app --host 127.0.0.1 --port ${E2E_API_PORT}`,
    cwd: path.join(ROOT, 'backend'),
    url: `${E2E_API_BASE}/health`,
    reuseExistingServer: false,
    timeout: 60_000,
    // Environment variables override backend/.env, so e2e runs never call a
    // real LLM or a real Jira even when the developer has configured them.
    env: {
      DATABASE_URL: `sqlite:///${path.join(E2E_DB_DIR, 'e2e.db')}`,
      DEBUG: 'false',
      LLM_PROVIDER: 'mock',
      LLM_API_KEY: '',
      JIRA_BASE_URL: `http://127.0.0.1:${E2E_FAKE_JIRA_PORT}`,
      JIRA_EMAIL: 'e2e@example.com',
      JIRA_API_TOKEN: 'e2e-token',
      JIRA_ACCEPTANCE_CRITERIA_FIELD: '',
      JIRA_DEFAULT_JQL: 'project = SHOP ORDER BY key',
    },
  },
  {
    command: `npm run dev -- --host 127.0.0.1 --port ${E2E_FRONTEND_PORT} --strictPort`,
    cwd: path.join(ROOT, 'frontend'),
    url: E2E_FRONTEND_URL,
    reuseExistingServer: false,
    timeout: 60_000,
    env: {
      API_PROXY_TARGET: E2E_API_BASE,
      // Force same-origin requests through the proxy above.
      VITE_API_BASE_URL: '',
    },
  },
]

export const isolatedGlobalTeardown = path.join(ROOT, 'playwright.teardown.ts')
