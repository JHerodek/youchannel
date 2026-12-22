import { describe, expect, it, vi } from 'vitest'
import { type EngineDeps, superviseEngine } from '../../src/main/engine/lifecycle'

// Cada subida do motor segue o roteiro: responde ao health, nunca responde (estoura o
// tempo limite) ou sai antes de responder. Derrubar o processo avisa os ouvintes dele.
type Boot = 'healthy' | 'timeout' | 'exits'

function supervised(boot: (spawn: number) => Boot) {
  let clock = 0
  let spawns = 0
  const exits: Array<(code: number | null) => void> = []
  const deps: EngineDeps = {
    findFreePort: () => Promise.resolve(41234),
    createToken: () => 'token-de-teste',
    spawnEngine: () => {
      spawns += 1
      const listeners: Array<(code: number | null) => void> = []
      const exit = (code: number | null) => listeners.forEach((l) => l(code))
      exits.push(exit)
      const exitsEarly = boot(spawns) === 'exits'
      return {
        kill: () => undefined,
        onExit: (listener) => {
          listeners.push(listener)
          if (exitsEarly) listener(3)
        },
      }
    },
    checkHealth: () => Promise.resolve(boot(spawns) === 'healthy'),
    sleep: (ms) => {
      clock += ms
      return Promise.resolve()
    },
    now: () => clock,
  }
  const events: string[] = []
  const reasons: string[] = []
  const hooks = {
    onReady: () => {
      events.push('ready')
    },
    onRestarting: (attempt: number) => {
      events.push(`restarting-${attempt}`)
    },
    onFailed: (reason: string) => {
      events.push('failed')
      reasons.push(reason)
    },
  }
  return { deps, hooks, events, reasons, exits, spawns: () => spawns }
}

describe('R13-08: subida do reinício que falha é tentada de novo', () => {
  it.each<Boot>(['timeout', 'exits'])(
    'r13_08_falha_na_primeira_subida_de_reinicio_gera_a_segunda_tentativa (%s)',
    async (failure) => {
      const s = supervised((spawn) => (spawn === 2 ? failure : 'healthy'))
      await superviseEngine(s.deps, s.hooks)
      s.exits[0]?.(1)
      await vi.waitFor(() =>
        expect(s.events).toEqual(['ready', 'restarting-1', 'restarting-2', 'ready']),
      )
      expect(s.spawns()).toBe(3)
    },
  )

  it('r13_08_so_chama_onFailed_depois_de_esgotar_as_tentativas', async () => {
    const s = supervised((spawn) => (spawn === 1 ? 'healthy' : 'timeout'))
    await superviseEngine(s.deps, s.hooks)
    s.exits[0]?.(1)
    await vi.waitFor(() => expect(s.events).toContain('failed'))
    expect(s.events).toEqual(['ready', 'restarting-1', 'restarting-2', 'restarting-3', 'failed'])
    expect(s.spawns()).toBe(4)
    expect(s.reasons[0]).toContain('did not respond within 15000 ms')
  })

  it('r13_08_parar_durante_o_reinicio_nao_tenta_de_novo', async () => {
    const s = supervised((spawn) => (spawn === 1 ? 'healthy' : 'timeout'))
    const supervisor = await superviseEngine(s.deps, s.hooks)
    s.exits[0]?.(1)
    await supervisor.stop()
    for (let i = 0; i < 500; i += 1) await Promise.resolve()
    expect(s.events).toEqual(['ready', 'restarting-1'])
    expect(s.spawns()).toBe(2)
  })
})
