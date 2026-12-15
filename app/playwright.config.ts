import { defineConfig } from '@playwright/test'

// e2e do Electron (.claude/rules/testing.md). Exige o build do app: `pnpm e2e` roda electron-vite build antes.
export default defineConfig({
  testDir: 'tests/e2e',
  workers: 1,
  timeout: 60_000,
  reporter: [['list']],
  use: {
    trace: 'off',
  },
})
