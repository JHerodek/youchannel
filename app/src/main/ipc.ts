import { type AppVersionResult, hasNoArguments, IPC_CHANNELS } from '../shared/ipc'

// Subconjunto de ipcMain usado aqui; permite testar sem o Electron.
export interface IpcMainLike {
  handle: (channel: string, listener: (event: unknown, ...args: unknown[]) => unknown) => void
}

export function registerIpcHandlers(ipc: IpcMainLike, getVersion: () => string): void {
  ipc.handle(IPC_CHANNELS.getVersion, (_event, ...args) => {
    if (!hasNoArguments(args)) {
      throw new Error(`IPC ${IPC_CHANNELS.getVersion} takes no arguments`)
    }
    const result: AppVersionResult = { version: getVersion() }
    return result
  })
}
