// Dependências reais do ciclo de vida do motor: processo, porta, token, HTTP e relógio.
// Fica fora da cobertura unitária; quem cobre é o e2e (app/tests/e2e).
import { spawn, spawnSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { createServer } from 'node:net'
import type { EngineDeps, EngineProcess } from './lifecycle'
import { type EngineLocation, engineLaunchSpec } from './launch'
import {
  ENGINE_STOP_GRACE_MS,
  ENGINE_STOP_POLL_MS,
  stopProcessTree,
  taskkillArgs,
} from './terminate'

export type RegistrarSaidaMotor = (linha: string, segredos: readonly string[]) => void

export function createSystemEngineDeps(
  location: EngineLocation,
  registrarSaida: RegistrarSaidaMotor,
): EngineDeps {
  return {
    findFreePort: () =>
      new Promise<number>((resolve, reject) => {
        const server = createServer()
        server.once('error', reject)
        server.listen(0, '127.0.0.1', () => {
          const address = server.address()
          const port = typeof address === 'object' && address !== null ? address.port : 0
          server.close(() => resolve(port))
        })
      }),

    createToken: () => randomBytes(32).toString('base64url'),

    spawnEngine: ({ port, token }): EngineProcess => {
      const launch = engineLaunchSpec(location, port, token, process.env)
      const child = spawn(launch.command, [...launch.args], {
        cwd: launch.cwd,
        // O stdin é o canal do pedido de saída gracioso: fechá-lo faz o motor encerrar (FC1-T22).
        env: { ...launch.env, YOUCHANNEL_EXIT_ON_STDIN_EOF: '1' },
        windowsHide: true,
        stdio: ['pipe', 'pipe', 'pipe'],
      })
      // A saída do motor vai para o log do app; o token de sessão é redigido ali.
      child.stdout.on('data', () => undefined)
      child.stderr.on('data', (chunk: Buffer) =>
        registrarSaida(chunk.toString().trimEnd(), [token]),
      )

      const listeners: Array<(code: number | null) => void> = []
      const notify = (code: number | null): void => {
        for (const listener of listeners) listener(code)
      }
      // Falha ao iniciar o executável (ex.: uv ausente) também conta como saída do processo.
      child.on('error', () => notify(null))
      child.on('exit', (code) => notify(code))
      child.stdin.on('error', () => undefined)

      return {
        kill: () =>
          stopProcessTree({
            requestExit: () => child.stdin.end(),
            hasExited: () => child.exitCode !== null || child.signalCode !== null,
            killTree: () => {
              // Último recurso: no Windows `child.kill()` não alcança o FFmpeg filho.
              if (process.platform === 'win32' && child.pid !== undefined) {
                spawnSync('taskkill', taskkillArgs(child.pid), {
                  windowsHide: true,
                  timeout: 10_000,
                })
              } else {
                child.kill('SIGKILL')
              }
            },
            graceMs: ENGINE_STOP_GRACE_MS,
            pollMs: ENGINE_STOP_POLL_MS,
            now: () => Date.now(),
            sleep: (ms) => new Promise<void>((resolve) => setTimeout(resolve, ms)),
          }),
        onExit: (listener) => {
          listeners.push(listener)
        },
      }
    },

    checkHealth: async (port, token) => {
      try {
        const response = await fetch(`http://127.0.0.1:${port}/api/v1/health`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: AbortSignal.timeout(1000),
        })
        return response.ok
      } catch {
        return false
      }
    },

    sleep: (ms) => new Promise<void>((resolve) => setTimeout(resolve, ms)),
    now: () => Date.now(),
  }
}
