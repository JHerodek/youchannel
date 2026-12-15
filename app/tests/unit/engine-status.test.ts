import { describe, expect, it, vi } from 'vitest'
import { EngineStatusStore } from '../../src/main/engine/status'

describe('RNF-03: estado do motor no main', () => {
  it('começa em starting e avisa as inscrições a cada mudança', () => {
    const store = new EngineStatusStore()
    const listener = vi.fn()
    store.subscribe(listener)

    expect(store.get()).toEqual({ state: 'starting' })

    store.set({ state: 'ready' })

    expect(store.get()).toEqual({ state: 'ready' })
    expect(listener).toHaveBeenCalledWith({ state: 'ready' })
  })

  it('para de avisar depois de cancelar a inscrição', () => {
    const store = new EngineStatusStore()
    const listener = vi.fn()
    const cancelar = store.subscribe(listener)

    cancelar()
    store.set({ state: 'failed' })

    expect(listener).not.toHaveBeenCalled()
    expect(store.get()).toEqual({ state: 'failed' })
  })
})
