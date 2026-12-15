import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  test: {
    include: ['tests/unit/**/*.test.{ts,tsx}'],
    environment: 'node',
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      // Pontos de entrada do Electron e do React, e o wiring real com processo, porta e HTTP:
      // quem cobre são o e2e (app/tests/e2e) e o smoke, não a unidade.
      exclude: [
        'src/main/index.ts',
        'src/main/engine/system.ts',
        'src/preload/index.ts',
        'src/renderer/src/main.tsx',
        'src/renderer/src/env.d.ts',
      ],
      thresholds: {
        lines: 80,
        functions: 80,
        branches: 80,
        statements: 80,
      },
    },
  },
})
