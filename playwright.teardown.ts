import fs from 'node:fs'

/** Delete the throwaway database created for this Playwright run. */
export default function globalTeardown(): void {
  const dir = process.env.E2E_DB_DIR
  if (dir) fs.rmSync(dir, { recursive: true, force: true })
}
