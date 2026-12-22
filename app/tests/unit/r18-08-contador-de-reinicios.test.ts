// R18-08 (D3): o contador de reinícios zera depois de uma janela de motor estável.
import { describe, expect, it, vi } from 'vitest'
import { type EngineDeps, superviseEngine } from '../../src/main/engine/lifecycle'

const HORA_MS = 60 * 60_000

function supervised() {
  let clock = 0
  const exits: Array<(code: number | null) => void> = []
  const deps: EngineDeps = {
    findFreePort: () => Promise.resolve(41234),
    createToken: () => 'token-de-teste',
    spawnEngine: () => {
      const listeners: Array<(code: number | null) => void> = []
      exits.push((code) => listeners.forEach((l) => l(code)))
      return { kill: () => undefined, onExit: (listener) => void listeners.push(listener) }
    },
    checkHealth: () => Promise.resolve(true),
    sleep: () => Promise.resolve(),
    now: () => clock,
  }
  const hooks = { onReady: vi.fn(), onRestarting: vi.fn(), onFailed: vi.fn() }
  const cair = async (depoisDeMs: number) => {
    clock += depoisDeMs
    const prontos = hooks.onReady.mock.calls.length
    const falhas = hooks.onFailed.mock.calls.length
    exits.at(-1)?.(1)
    await vi.waitFor(() =>
      expect(hooks.onReady.mock.calls.length + hooks.onFailed.mock.calls.length).toBe(
        prontos + falhas + 1,
      ),
    )
  }
  return { deps, hooks, cair }
}

describe('R18-08: janela de estabilidade do motor', () => {
  it('r18_08_quedas_espacadas_por_uma_hora_nao_esgotam_as_tentativas', async () => {
    const s = supervised()
    await superviseEngine(s.deps, s.hooks)

    for (let i = 0; i < 5; i += 1) await s.cair(HORA_MS)

    expect(s.hooks.onFailed).not.toHaveBeenCalled()
    expect(s.hooks.onRestarting.mock.calls).toEqual([[1], [1], [1], [1], [1]])
  })

  it('r18_08_laco_de_quedas_dentro_da_janela_continua_limitado', async () => {
    const s = supervised()
    await superviseEngine(s.deps, s.hooks)

    for (let i = 0; i < 4; i += 1) await s.cair(HORA_MS - 1)

    expect(s.hooks.onRestarting.mock.calls).toEqual([[1], [2], [3]])
    expect(s.hooks.onFailed).toHaveBeenCalledTimes(1)
  })
})
