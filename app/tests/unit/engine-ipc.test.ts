import { describe, expect, it } from 'vitest'
import { type IpcMainLike, registerEngineHandlers } from '../../src/main/ipc'
import { IPC_CHANNELS } from '../../src/shared/ipc'

function fakeIpc() {
  const handlers = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
  const ipc: IpcMainLike = {
    handle: (channel, listener) => {
      handlers.set(channel, listener)
    },
  }
  return { ipc, handlers }
}

describe('RNF-06: canal IPC de status do motor validado no main', () => {
  it('devolve o estado atual do motor', () => {
    const { ipc, handlers } = fakeIpc()
    registerEngineHandlers(ipc, () => ({ state: 'ready' }))

    const listener = handlers.get(IPC_CHANNELS.engineGetStatus)

    expect(listener?.({})).toEqual({ state: 'ready' })
  })

  it('rejeita argumentos inesperados vindos do renderer', () => {
    const { ipc, handlers } = fakeIpc()
    registerEngineHandlers(ipc, () => ({ state: 'starting' }))

    const listener = handlers.get(IPC_CHANNELS.engineGetStatus)

    expect(() => listener?.({}, 'injetado')).toThrow(/takes no arguments/)
  })
})
