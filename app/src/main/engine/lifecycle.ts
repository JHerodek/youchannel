// Ciclo de vida do motor no processo main: porta livre, token, subida, health check e encerramento.
// Lógica pura: o processo real, a porta, o token, o relógio e o health check entram por dependência.

export const ENGINE_START_TIMEOUT_MS = 15_000
export const HEALTH_POLL_INTERVAL_MS = 250

export interface EngineProcess {
  kill: () => void
  onExit: (listener: (code: number | null) => void) => void
}

export interface EngineDeps {
  findFreePort: () => Promise<number>
  createToken: () => string
  spawnEngine: (options: { port: number; token: string }) => EngineProcess
  checkHealth: (port: number, token: string) => Promise<boolean>
  sleep: (ms: number) => Promise<void>
  now: () => number
}

export interface EngineHandle {
  port: number
  token: string
  stop: () => void
}

export class EngineStartError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'EngineStartError'
  }
}

export async function startEngine(
  deps: EngineDeps,
  timeoutMs: number = ENGINE_START_TIMEOUT_MS,
): Promise<EngineHandle> {
  const port = await deps.findFreePort()
  const token = deps.createToken()
  const proc = deps.spawnEngine({ port, token })

  const exit: { code?: number | null } = {}
  proc.onExit((code) => {
    exit.code = code
  })

  const deadline = deps.now() + timeoutMs
  for (;;) {
    if ('code' in exit) {
      throw new EngineStartError(`engine exited before becoming healthy (code ${exit.code})`)
    }
    if (await deps.checkHealth(port, token)) {
      return { port, token, stop: () => proc.kill() }
    }
    if (deps.now() >= deadline) {
      proc.kill()
      throw new EngineStartError(`engine did not respond within ${timeoutMs} ms`)
    }
    await deps.sleep(HEALTH_POLL_INTERVAL_MS)
  }
}
