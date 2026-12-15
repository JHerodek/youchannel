import { app, BrowserWindow, dialog, ipcMain } from 'electron'
import { join } from 'node:path'
import { IPC_CHANNELS } from '../shared/ipc'
import { type EngineHandle, startEngine } from './engine/lifecycle'
import { EngineStatusStore } from './engine/status'
import { createSystemEngineDeps } from './engine/system'
import { registerEngineHandlers, registerIpcHandlers } from './ipc'
import { TEXTOS_MAIN } from './textos'
import { buildSecureWebPreferences } from './window-options'

const engineStatus = new EngineStatusStore()
let engine: EngineHandle | undefined

function createWindow(): void {
  const window = new BrowserWindow({
    width: 1000,
    height: 700,
    show: false,
    icon: join(app.getAppPath(), 'resources', 'icon.png'),
    webPreferences: buildSecureWebPreferences(join(__dirname, '../preload/index.js')),
  })
  window.once('ready-to-show', () => window.show())

  const rendererUrl = process.env['ELECTRON_RENDERER_URL']
  if (rendererUrl) {
    void window.loadURL(rendererUrl)
  } else {
    void window.loadFile(join(__dirname, '../renderer/index.html'))
  }
}

async function startMotor(): Promise<void> {
  // Em dev, o app fica em app/ e o motor em ../engine; o empacotamento muda isso em F1-3-T01.
  const engineDir = join(app.getAppPath(), '..', 'engine')
  try {
    engine = await startEngine(createSystemEngineDeps(engineDir))
    engineStatus.set({ state: 'ready' })
  } catch (error) {
    console.error(error)
    engineStatus.set({ state: 'failed' })
    dialog.showErrorBox(TEXTOS_MAIN.motorFalhouTitulo, TEXTOS_MAIN.motorFalhouMensagem)
  }
}

engineStatus.subscribe((status) => {
  for (const window of BrowserWindow.getAllWindows()) {
    window.webContents.send(IPC_CHANNELS.engineStatusChanged, status)
  }
})

void app.whenReady().then(() => {
  registerIpcHandlers(ipcMain, () => app.getVersion())
  registerEngineHandlers(ipcMain, () => engineStatus.get())
  createWindow()
  void startMotor()
})

app.on('window-all-closed', () => {
  app.quit()
})

app.on('will-quit', () => {
  engine?.stop()
})
