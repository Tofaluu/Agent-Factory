import { defineConfig } from '@playwright/test'

/** Needs the online demo in dist/: npm run online, then python -m factory demo --answers web/dist/answers.json */
export default defineConfig({
  testDir: 'browser',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  use: { baseURL: 'http://127.0.0.1:8341/', channel: process.env.BROWSER_CHANNEL },
  webServer: {
    command: 'npx vite preview --outDir dist --port 8341 --strictPort',
    url: 'http://127.0.0.1:8341/',
  },
})
