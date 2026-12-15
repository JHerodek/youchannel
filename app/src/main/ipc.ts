import {
  type AppVersionResult,
  type EngineStatus,
  hasNoArguments,
  IPC_CHANNELS,
} from '../shared/ipc'

// Subconjunto de ipcMain usado aqui; permite testar sem o Electron.
export interface IpcMainLike {
  handle: (channel: string, listener: (event: unknown, ...args: unknown[]) => unknown) => void
}

function handleWithoutArguments(ipc: IpcMainLike, channel: string, handler: () => unknown): void {
  ipc.handle(channel, (_event, ...args) => {
    if (!hasNoArguments(args)) {
      throw new Error(`IPC ${channel} takes no arguments`)
    }
    return handler()
  })
}

export function registerIpcHandlers(ipc: IpcMainLike, getVersion: () => string): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.getVersion, (): AppVersionResult => ({
    version: getVersion(),
  }))
}

export function registerLogsHandlers(ipc: IpcMainLike, abrirPasta: () => Promise<void>): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.openLogsFolder, abrirPasta)
}

export function registerEngineHandlers(ipc: IpcMainLike, getStatus: () => EngineStatus): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.engineGetStatus, getStatus)
}
