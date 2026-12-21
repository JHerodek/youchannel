import { describe, expect, it, vi } from 'vitest'
import {
  type EngineDeps,
  type EngineProcess,
  ENGINE_START_TIMEOUT_MS,
  EngineStartError,
  startEngine,
  superviseEngine,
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

describe('FC1-T16 motor que cai depois de pronto', () => {
  function supervised() {
    // Um processo falso por subida; derrubar o processo avisa todos os ouvintes dele.
    const exits: Array<(code: number | null) => void> = []
    let spawns = 0
    const deps: EngineDeps = {
      findFreePort: () => Promise.resolve(41234),
      createToken: () => 'token-de-teste',
      spawnEngine: () => {
        spawns += 1
        const listeners: Array<(code: number | null) => void> = []
        exits.push((code) => listeners.forEach((l) => l(code)))
        return {
          kill: () => undefined,
          onExit: (listener) => {
            listeners.push(listener)
          },
        }
      },
      checkHealth: () => Promise.resolve(true),
      sleep: () => Promise.resolve(),
      now: () => 0,
    }
    const events: string[] = []
    const hooks = {
      onReady: () => {
        events.push('ready')
      },
      onRestarting: (attempt: number) => {
        events.push(`restarting-${attempt}`)
      },
      onFailed: () => {
        events.push('failed')
      },
    }
    return { deps, hooks, events, exits, spawns: () => spawns }
  }

  it('fc1_t16_queda_depois_de_pronto_reinicia_o_motor', async () => {
    const s = supervised()
    await superviseEngine(s.deps, s.hooks, 2)
    s.exits[0]?.(1)
    await vi.waitFor(() => expect(s.events).toEqual(['ready', 'restarting-1', 'ready']))
    expect(s.spawns()).toBe(2)
  })

  it('fc1_t16_reinicio_limitado_termina_em_failed', async () => {
    const s = supervised()
    await superviseEngine(s.deps, s.hooks, 1)
    s.exits[0]?.(1)
    await vi.waitFor(() => expect(s.exits).toHaveLength(2))
    s.exits[1]?.(1)
    await vi.waitFor(() => expect(s.events.at(-1)).toBe('failed'))
    expect(s.spawns()).toBe(2)
  })

  it('fc1_t16_parar_nao_conta_como_queda', async () => {
    const s = supervised()
    const supervisor = await superviseEngine(s.deps, s.hooks, 2)
    supervisor.stop()
    s.exits[0]?.(0)
    await Promise.resolve()
    expect(s.events).toEqual(['ready'])
  })
})
