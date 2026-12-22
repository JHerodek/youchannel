import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig, externalizeDepsPlugin } from 'electron-vite'
import { loadEnv } from 'vite'
import { conferirIdsOAuth } from './src/shared/oauthIds'

// Layout padrão do electron-vite: src/main, src/preload e src/renderer (.claude/rules/project-structure.md).
export default defineConfig(({ mode }) => {
  // A marca só é ligada no release.yml (R15-09).
  conferirIdsOAuth(
    loadEnv(mode, process.cwd(), 'MAIN_VITE_'),
    process.env['YOUCHANNEL_REQUIRE_OAUTH_IDS'] === '1',
  )
  return {
    main: {
      plugins: [externalizeDepsPlugin()],
    },
    preload: {
      plugins: [externalizeDepsPlugin()],
    },
    renderer: {
      plugins: [react(), tailwindcss()],
    },
  }
})
