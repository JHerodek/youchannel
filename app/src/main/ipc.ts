import {
  type AppVersionResult,
  type EngineStatus,
  hasNoArguments,
  type ImportacaoAceita,
  IPC_CHANNELS,
  type JobResumo,
  type ListaDeJobs,
  validaAcaoNaFila,
  validaCaminhos,
  validaJobId,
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

export interface ImportHandlers {
  importar: (caminhos: string[]) => Promise<ImportacaoAceita>
  buscarJob: (jobId: number) => Promise<JobResumo>
  escolherItens: () => Promise<string[]>
}

/** Canais da importação (RF-01). A entrada é validada aqui, antes de chegar ao motor. */
export function registerImportHandlers(ipc: IpcMainLike, handlers: ImportHandlers): void {
  ipc.handle(IPC_CHANNELS.importarCaminhos, (_event, ...args) =>
    handlers.importar(validaCaminhos(args)),
  )
  ipc.handle(IPC_CHANNELS.buscarJob, (_event, ...args) => handlers.buscarJob(validaJobId(args)))
  ipc.handle(IPC_CHANNELS.escolherItensParaImportar, (_event, ...args) => {
    if (!hasNoArguments(args)) throw new Error('videos:choose-items não recebe argumentos')
    return handlers.escolherItens()
  })
}

export interface QueueHandlers {
  listar: () => Promise<ListaDeJobs>
  acao: (jobId: number, acao: ReturnType<typeof validaAcaoNaFila>['acao']) => Promise<JobResumo>
}

/** Canais da tela Fila (RF-02). A ação é validada aqui antes de chegar ao motor. */
export function registerQueueHandlers(ipc: IpcMainLike, handlers: QueueHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.listarJobs, () => handlers.listar())
  ipc.handle(IPC_CHANNELS.acaoNoJob, (_event, ...args) => {
    const { jobId, acao } = validaAcaoNaFila(args)
    return handlers.acao(jobId, acao)
  })
}
