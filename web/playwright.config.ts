/**
 * Playwright E2E（决策 #13）：六条关键路径，全量 route 拦截 /api/**，
 * 脱离后端独立运行（webServer 只起 vite dev）。
 */
import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'tests/e2e',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  retries: process.env.CI ? 2 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL: 'http://localhost:9998',
    trace: 'retain-on-failure',
  },
  webServer: {
    command: 'npm run dev -- --port 9998 --strictPort',
    url: 'http://localhost:9998',
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
})
