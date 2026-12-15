import { app, BrowserWindow, ipcMain } from 'electron'
import { join } from 'node:path'
import { registerIpcHandlers } from './ipc'
import { buildSecureWebPreferences } from './window-options'

function createWindow(): void {
  const window = new BrowserWindow({
    width: 1000,
    height: 700,
    show: false,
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

void app.whenReady().then(() => {
  registerIpcHandlers(ipcMain, () => app.getVersion())
  createWindow()
})

app.on('window-all-closed', () => {
  app.quit()
})
