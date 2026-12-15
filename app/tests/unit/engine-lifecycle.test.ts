import { describe, expect, it } from 'vitest'
import {
  type EngineDeps,
  type EngineProcess,
  ENGINE_START_TIMEOUT_MS,
  EngineStartError,
  startEngine,
} from '../../src/main/engine/lifecycle'

interface FakeOptions {
  // Resultado do health check a cada chamada (índice começa em 0).
  health: (call: number) => boolean
  // Quando o processo "morre": chamada do health em que isso acontece, e o código de saída.
  exitOnCall?: { call: number; code: number | null }
}

function fakeEngine(options: FakeOptions) {
  let clock = 0
  let calls = 0
  let exitListener: ((code: number | null) => void) | undefined
  const spawned: Array<{ port: number; token: string }> = []
  const checks: Array<{ port: number; token: string }> = []
  const killed = { count: 0 }

  const proc: EngineProcess = {
    kill: () => {
      killed.count += 1
    },
    onExit: (listener) => {
      exitListener = listener
    },
  }

  const deps: EngineDeps = {
    findFreePort: () => Promise.resolve(41234),
    createToken: () => 'token-de-teste',
    spawnEngine: (options) => {
      spawned.push(options)
      return proc
    },
    checkHealth: (port, token) => {
      checks.push({ port, token })
      const call = calls
      calls += 1
      if (options.exitOnCall?.call === call) {
        exitListener?.(options.exitOnCall.code)
      }
      return Promise.resolve(options.health(call))
    },
    sleep: (ms) => {
      clock += ms
      return Promise.resolve()
    },
    now: () => clock,
  }

  return { deps, spawned, checks, killed }
}

describe('RNF-03: ciclo de vida do motor no main', () => {
  it('sobe o motor com porta e token e devolve o handle quando o health responde', async () => {
    const fake = fakeEngine({ health: (call) => call >= 2 })

    const handle = await startEngine(fake.deps)

    expect(handle.port).toBe(41234)
    expect(fake.spawned).toEqual([{ port: 41234, token: 'token-de-teste' }])
    expect(fake.checks.every((check) => check.token === 'token-de-teste')).toBe(true)
    expect(fake.checks).toHaveLength(3)
  })

  it('stop encerra o processo do motor', async () => {
    const fake = fakeEngine({ health: () => true })

    const handle = await startEngine(fake.deps)
    handle.stop()

    expect(fake.killed.count).toBe(1)
  })

  it('falha com erro claro quando o motor não responde em 15 s, e encerra o processo', async () => {
    const fake = fakeEngine({ health: () => false })

    await expect(startEngine(fake.deps)).rejects.toBeInstanceOf(EngineStartError)
    await expect(startEngine(fake.deps)).rejects.toThrow(
      `engine did not respond within ${ENGINE_START_TIMEOUT_MS} ms`,
    )
    expect(fake.killed.count).toBe(2)
  })

  it('falha quando o processo morre antes de responder, informando o código de saída', async () => {
    const fake = fakeEngine({
      health: () => false,
      exitOnCall: { call: 0, code: 3 },
    })

    await expect(startEngine(fake.deps)).rejects.toThrow(
      'engine exited before becoming healthy (code 3)',
    )
    expect(fake.checks).toHaveLength(1)
  })
})
