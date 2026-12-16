import { app, BrowserWindow, dialog, ipcMain, Notification, shell } from 'electron'
import { autoUpdater } from 'electron-updater'
import { join } from 'node:path'
import { IPC_CHANNELS } from '../shared/ipc'
import { type EngineHandle, startEngine } from './engine/lifecycle'
import { EngineStatusStore } from './engine/status'
import { createSystemEngineDeps } from './engine/system'
import { AppLog, pastaDeLogs } from './logging/app-log'
import {
  registerEngineHandlers,
  registerImportHandlers,
  registerQueueHandlers,
  registerReviewHandlers,
  registerIpcHandlers,
  registerLogsHandlers,
} from './ipc'
import { EngineHttp } from './engine/http'
import { TEXTOS_MAIN } from './textos'
import { UpdaterController } from './updater/updater'
import { buildSecureWebPreferences } from './window-options'

const engineStatus = new EngineStatusStore()
let engine: EngineHandle | undefined
let motor: EngineHttp | undefined

function motorPronto(): EngineHttp {
  if (!motor) throw new Error('o motor ainda não está pronto')
  return motor
}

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

async function startMotor(logs: AppLog): Promise<void> {
  try {
    engine = await startEngine(
      createSystemEngineDeps(
        {
          isPackaged: app.isPackaged,
          devEngineDir: join(app.getAppPath(), '..', 'engine'),
          resourcesPath: process.resourcesPath,
        },
        (linha, segredos) => logs.escrever('erro', `motor: ${linha}`, segredos),
      ),
    )
    motor = new EngineHttp({ baseUrl: `http://127.0.0.1:${engine.port}`, token: engine.token })
    engineStatus.set({ state: 'ready' })
  } catch (error) {
    console.error(error)
    logs.escrever('erro', `falha ao iniciar o motor: ${String(error)}`)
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
  const logs = new AppLog(pastaDeLogs(app.getPath('appData')))
  logs.escrever('info', `app ${app.getVersion()} iniciado`)
  registerIpcHandlers(ipcMain, () => app.getVersion())
  registerEngineHandlers(ipcMain, () => engineStatus.get())
  registerLogsHandlers(ipcMain, async () => {
    const erro = await shell.openPath(pastaDeLogs(app.getPath('appData')))
    if (erro) throw new Error(erro)
  })
  registerQueueHandlers(ipcMain, {
    listar: () => motorPronto().listarJobs(),
    acao: (jobId, acao) => motorPronto().acaoNoJob(jobId, acao),
  })
  registerReviewHandlers(ipcMain, {
    listarVideos: () => motorPronto().listarVideos(),
    lerRevisao: (videoId) => motorPronto().lerRevisao(videoId),
    editarMetadados: (videoId, rede, edicao) =>
      motorPronto().editarMetadados(videoId, rede, edicao),
    aprovar: (videoId, agendadoPara) => motorPronto().aprovarRevisao(videoId, agendadoPara),
    descartar: (videoId) => motorPronto().descartarRevisao(videoId),
  })
  registerImportHandlers(ipcMain, {
    importar: (caminhos) => motorPronto().importar(caminhos),
    buscarJob: (jobId) => motorPronto().buscarJob(jobId),
    escolherItens: async () => {
      const escolha = await dialog.showOpenDialog({
        properties: ['openFile', 'openDirectory', 'multiSelections'],
      })
      return escolha.canceled ? [] : escolha.filePaths
    },
  })
  createWindow()
  void startMotor(logs)
  iniciarAtualizacao(logs)
})

// Em desenvolvimento não há release para comparar: o auto-update só roda no app instalado.
function iniciarAtualizacao(logs: AppLog): void {
  if (!app.isPackaged) return
  const controller = new UpdaterController(autoUpdater, {
    avisarVersaoBaixada: (versao) => {
      new Notification({
        title: TEXTOS_MAIN.atualizacaoBaixadaTitulo,
        body: TEXTOS_MAIN.atualizacaoBaixadaMensagem(versao),
      }).show()
    },
    registrar: (mensagem) => logs.escrever('info', mensagem),
  })
  controller.iniciar()
  app.on('will-quit', () => controller.parar())
}

app.on('window-all-closed', () => {
  app.quit()
})

app.on('will-quit', () => {
  engine?.stop()
})
