import { describe, expect, it, vi } from 'vitest'
import { type EngineDeps, superviseEngine } from '../../src/main/engine/lifecycle'

describe('R14-04: stop durante o reinício não deixa o processo novo vivo', () => {
  it('r14_04_reinicio_que_sobe_depois_do_stop_e_encerrado_sem_onReady', async () => {
    const kills: Array<ReturnType<typeof vi.fn>> = []
    const exits: Array<(code: number | null) => void> = []
    let finishHealth: (healthy: boolean) => void = () => undefined
    const deps: EngineDeps = {
      findFreePort: () => Promise.resolve(41234),
      createToken: () => 'token-de-teste',
      spawnEngine: () => {
        const listeners: Array<(code: number | null) => void> = []
        const kill = vi.fn()
        kills.push(kill)
        exits.push((code) => listeners.forEach((l) => l(code)))
        return { kill, onExit: (listener) => listeners.push(listener) }
      },
      // A primeira subida responde na hora; a do reinício fica pendente até o teste liberar.
      checkHealth: () =>
        kills.length === 1
          ? Promise.resolve(true)
          : new Promise<boolean>((resolve) => {
              finishHealth = resolve
            }),
      sleep: () => Promise.resolve(),
      now: () => 0,
    }
    const hooks = { onReady: vi.fn(), onRestarting: vi.fn(), onFailed: vi.fn() }

    const supervisor = await superviseEngine(deps, hooks)
    exits[0]?.(1)
    await vi.waitFor(() => expect(kills).toHaveLength(2))
    await supervisor.stop()
    finishHealth(true)
    for (let i = 0; i < 50; i += 1) await Promise.resolve()

    expect(kills[1]).toHaveBeenCalledTimes(1)
    expect(hooks.onReady).toHaveBeenCalledTimes(1)
    expect(hooks.onFailed).not.toHaveBeenCalled()
  })
})
