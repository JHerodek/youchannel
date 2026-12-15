// Dependências reais do ciclo de vida do motor: processo, porta, token, HTTP e relógio.
// Fica fora da cobertura unitária; quem cobre é o e2e (app/tests/e2e).
import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { createServer } from 'node:net'
import type { EngineDeps, EngineProcess } from './lifecycle'
import { type EngineLocation, engineLaunchSpec } from './launch'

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
        env: launch.env,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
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

      return {
        kill: () => {
          child.kill()
        },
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
