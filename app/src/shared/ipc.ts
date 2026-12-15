// Contratos dos canais IPC, usados por main, preload e renderer.
// Este arquivo não pode importar nada de Node nem de Electron.

export const IPC_CHANNELS = {
  getVersion: 'app:get-version',
} as const

export interface AppVersionResult {
  version: string
}

// API exposta ao renderer pelo preload (contextBridge). Nada de Node aqui.
export interface YouChannelApi {
  getVersion: () => Promise<AppVersionResult>
}

/** O canal app:get-version não recebe argumentos; qualquer argumento é rejeitado no main. */
export function hasNoArguments(args: readonly unknown[]): boolean {
  return args.length === 0
}
