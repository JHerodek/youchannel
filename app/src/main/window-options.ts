// Preferências de segurança da janela (RNF-06): sem Node no renderer, com isolamento e sandbox.

export interface SecureWebPreferences {
  preload: string
  contextIsolation: true
  nodeIntegration: false
  sandbox: true
}

export function buildSecureWebPreferences(preloadPath: string): SecureWebPreferences {
  return {
    preload: preloadPath,
    contextIsolation: true,
    nodeIntegration: false,
    sandbox: true,
  }
}
