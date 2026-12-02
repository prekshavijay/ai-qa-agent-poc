import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// API_PROXY_TARGET lets Playwright point an isolated dev server at its own
// backend (see playwright.servers.ts). Default: the local backend on :8000.
const apiProxyTarget = process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/health': apiProxyTarget,
      '/api': apiProxyTarget,
    },
  },
})
