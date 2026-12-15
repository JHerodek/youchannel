import { contextBridge, ipcRenderer, type IpcRendererEvent } from 'electron'
import {
  type AppVersionResult,
  type EngineStatus,
  IPC_CHANNELS,
  type YouChannelApi,
} from '../shared/ipc'

// Única ponte entre renderer e main: só os métodos tipados em shared/ipc.ts.
const api: YouChannelApi = {
  getVersion: (): Promise<AppVersionResult> => ipcRenderer.invoke(IPC_CHANNELS.getVersion),
  getEngineStatus: (): Promise<EngineStatus> => ipcRenderer.invoke(IPC_CHANNELS.engineGetStatus),
  openLogsFolder: (): Promise<void> => ipcRenderer.invoke(IPC_CHANNELS.openLogsFolder),
  onEngineStatusChanged: (listener) => {
    const handler = (_event: IpcRendererEvent, status: EngineStatus): void => listener(status)
    ipcRenderer.on(IPC_CHANNELS.engineStatusChanged, handler)
    return () => {
      ipcRenderer.removeListener(IPC_CHANNELS.engineStatusChanged, handler)
    }
  },
}

contextBridge.exposeInMainWorld('youchannel', api)
