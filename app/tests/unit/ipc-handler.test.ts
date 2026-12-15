import { describe, expect, it } from 'vitest'
import { type IpcMainLike, registerIpcHandlers, registerLogsHandlers } from '../../src/main/ipc'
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

describe('RNF-06: canal IPC app:get-version validado no main', () => {
  it('devolve a versão quando chamado sem argumentos', () => {
    const { ipc, handlers } = fakeIpc()
    registerIpcHandlers(ipc, () => '0.1.0')

    const listener = handlers.get(IPC_CHANNELS.getVersion)
    expect(listener).toBeDefined()
    expect(listener?.({})).toEqual({ version: '0.1.0' })
  })

  it('rejeita argumentos inesperados vindos do renderer', () => {
    const { ipc, handlers } = fakeIpc()
    registerIpcHandlers(ipc, () => '0.1.0')

    const listener = handlers.get(IPC_CHANNELS.getVersion)
    expect(() => listener?.({}, { injetado: true })).toThrow(/takes no arguments/)
  })
})

describe('RP-05: canal IPC app:open-logs-folder abre a pasta de logs no main', () => {
  it('chama a ação de abrir a pasta quando chamado sem argumentos', async () => {
    const { ipc, handlers } = fakeIpc()
    let abriu = 0
    registerLogsHandlers(ipc, async () => {
      abriu += 1
    })

    const listener = handlers.get(IPC_CHANNELS.openLogsFolder)
    await listener?.({})

    expect(abriu).toBe(1)
  })

  it('rejeita argumentos vindos do renderer sem abrir nada', () => {
    const { ipc, handlers } = fakeIpc()
    let abriu = 0
    registerLogsHandlers(ipc, async () => {
      abriu += 1
    })

    const listener = handlers.get(IPC_CHANNELS.openLogsFolder)
    expect(() => listener?.({}, '/etc')).toThrow(/takes no arguments/)
    expect(abriu).toBe(0)
  })
})
