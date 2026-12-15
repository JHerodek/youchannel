// Contratos dos canais IPC, usados por main, preload e renderer.
// Este arquivo não pode importar nada de Node nem de Electron.

export const IPC_CHANNELS = {
  getVersion: 'app:get-version',
  engineGetStatus: 'engine:get-status',
  engineStatusChanged: 'engine:status-changed',
  openLogsFolder: 'app:open-logs-folder',
} as const

export interface AppVersionResult {
  version: string
}

// Estado do motor local visto pelo renderer. "starting" até o health check responder.
export type EngineStatus = { state: 'starting' } | { state: 'ready' } | { state: 'failed' }

// API exposta ao renderer pelo preload (contextBridge). Nada de Node aqui.
export interface YouChannelApi {
  getVersion: () => Promise<AppVersionResult>
  getEngineStatus: () => Promise<EngineStatus>
  onEngineStatusChanged: (listener: (status: EngineStatus) => void) => () => void
  openLogsFolder: () => Promise<void>
}

/** Os canais de consulta não recebem argumentos; qualquer argumento é rejeitado no main. */
export function hasNoArguments(args: readonly unknown[]): boolean {
  return args.length === 0
}
