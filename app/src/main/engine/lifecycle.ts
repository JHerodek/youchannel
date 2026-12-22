// Ciclo de vida do motor no processo main: porta livre, token, subida, health check e encerramento.
// Lógica pura: o processo real, a porta, o token, o relógio e o health check entram por dependência.

export const ENGINE_START_TIMEOUT_MS = 15_000
export const HEALTH_POLL_INTERVAL_MS = 250
export const MAX_ENGINE_RESTARTS = 3
/** Motor de pé por este tempo zera o contador: o limite é contra laço de queda, não vitalício. */
export const ENGINE_STABILITY_WINDOW_MS = 60 * 60_000

export interface EngineProcess {
  kill: () => void | Promise<void>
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
  stop: () => void | Promise<void>
  /** Avisa quando o processo encerra (queda depois de pronto). */
  onExit: (listener: (code: number | null) => void) => void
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
      return { port, token, stop: () => proc.kill(), onExit: (listener) => proc.onExit(listener) }
    }
    if (deps.now() >= deadline) {
      await proc.kill()
      throw new EngineStartError(`engine did not respond within ${timeoutMs} ms`)
    }
    await deps.sleep(HEALTH_POLL_INTERVAL_MS)
  }
}

export interface SupervisorHooks {
  onReady: (handle: EngineHandle) => void | Promise<void>
  onRestarting: (attempt: number) => void
  onFailed: (reason: string) => void
}

export interface EngineSupervisor {
  stop: () => Promise<void>
}

// Sobe o motor e, se ele cair depois de pronto, reinicia até `maxRestarts` vezes (contadas até o
// motor ficar estável por `ENGINE_STABILITY_WINDOW_MS`); depois disso
// avisa `onFailed`. Falha na primeira subida é lançada (EngineStartError), como em `startEngine`.
export async function superviseEngine(
  deps: EngineDeps,
  hooks: SupervisorHooks,
  maxRestarts: number = MAX_ENGINE_RESTARTS,
): Promise<EngineSupervisor> {
  let stopped = false
  let restarts = 0
  let current: EngineHandle | undefined

  const watch = (handle: EngineHandle): void => {
    const readyAt = deps.now()
    handle.onExit((code) => {
      if (stopped) return
      if (deps.now() - readyAt >= ENGINE_STABILITY_WINDOW_MS) restarts = 0
      if (restarts >= maxRestarts) {
        hooks.onFailed(`engine exited unexpectedly (code ${code}); restart limit reached`)
        return
      }
      restarts += 1
      hooks.onRestarting(restarts)
      void restart()
    })
  }

  const restart = async (): Promise<void> => {
    try {
      current = await startEngine(deps)
    } catch (error) {
      if (stopped) return
      if (restarts >= maxRestarts) {
        hooks.onFailed(String(error))
        return
      }
      restarts += 1
      hooks.onRestarting(restarts)
      await restart()
      return
    }
    // stop() chamado enquanto o motor subia só alcançou o processo antigo.
    if (stopped) {
      await current.stop()
      return
    }
    watch(current)
    await hooks.onReady(current)
  }

  current = await startEngine(deps)
  watch(current)
  await hooks.onReady(current)

  return {
    stop: async () => {
      stopped = true
      await current?.stop()
    },
  }
}
