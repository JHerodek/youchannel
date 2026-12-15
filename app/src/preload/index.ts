import { contextBridge, ipcRenderer } from 'electron'
import { type AppVersionResult, IPC_CHANNELS, type YouChannelApi } from '../shared/ipc'

// Única ponte entre renderer e main: só os métodos tipados em shared/ipc.ts.
const api: YouChannelApi = {
  getVersion: (): Promise<AppVersionResult> => ipcRenderer.invoke(IPC_CHANNELS.getVersion),
}

contextBridge.exposeInMainWorld('youchannel', api)
