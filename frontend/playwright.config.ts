import { defineConfig } from 'playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 300000,
  workers: 1,
  reporter: [['list']],
  outputDir: './test-results',
  use: {
    baseURL: 'http://127.0.0.1:5173',
    viewport: { width: 1600, height: 1000 },
    video: { mode: 'on', size: { width: 1600, height: 1000 } },
    screenshot: 'off',
    trace: 'off',
    actionTimeout: 20000,
  },
})
