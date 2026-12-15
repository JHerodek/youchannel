import { describe, expect, it } from 'vitest'
import { buildSecureWebPreferences } from '../../src/main/window-options'

describe('RNF-06: preferências de segurança da janela', () => {
  it('liga isolamento e sandbox e desliga nodeIntegration', () => {
    const prefs = buildSecureWebPreferences('/app/out/preload/index.js')

    expect(prefs.contextIsolation).toBe(true)
    expect(prefs.sandbox).toBe(true)
    expect(prefs.nodeIntegration).toBe(false)
    expect(prefs.preload).toBe('/app/out/preload/index.js')
  })
})
