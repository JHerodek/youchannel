// Contratos dos canais IPC, usados por main, preload e renderer.
// Este arquivo não pode importar nada de Node nem de Electron.

export const IPC_CHANNELS = {
  getVersion: 'app:get-version',
  engineGetStatus: 'engine:get-status',
  engineStatusChanged: 'engine:status-changed',
  openLogsFolder: 'app:open-logs-folder',
  importarCaminhos: 'videos:import',
  escolherItensParaImportar: 'videos:choose-items',
  buscarJob: 'jobs:get',
  listarJobs: 'jobs:list',
  acaoNoJob: 'jobs:action',
} as const

export interface AppVersionResult {
  version: string
}

// Estado do motor local visto pelo renderer. "starting" até o health check responder.
export type EngineStatus = { state: 'starting' } | { state: 'ready' } | { state: 'failed' }

/** Limite de caminhos por importação, o mesmo do motor (`ImportarRequest`). */
export const MAX_CAMINHOS_POR_IMPORTACAO = 500

export interface ImportacaoAceita {
  jobId: number
}

/** Arquivo que a importação deixou de fora, com o motivo mostrado ao usuário (RF-01). */
export interface IgnoradoNaImportacao {
  path: string
  reason: string
}

export interface ResultadoDeImportacao {
  imported: number
  ignored: IgnoradoNaImportacao[]
}

/** Visão de um job da fila, sem os campos internos que o renderer não usa. */
export interface JobResumo {
  id: number
  itemId: number | null
  kind: string
  state: string
  progress: number
  attempts: number
  error: string | null
  result: ResultadoDeImportacao | null
}

export interface ListaDeJobs {
  items: JobResumo[]
  total: number
}

/** Ações que a tela Fila pode pedir ao motor (RF-02). */
export const ACOES_DA_FILA = ['pausar', 'retomar', 'cancelar', 'repetir'] as const
export type AcaoDaFila = (typeof ACOES_DA_FILA)[number]

// API exposta ao renderer pelo preload (contextBridge). Nada de Node aqui.
export interface YouChannelApi {
  getVersion: () => Promise<AppVersionResult>
  getEngineStatus: () => Promise<EngineStatus>
  onEngineStatusChanged: (listener: (status: EngineStatus) => void) => () => void
  openLogsFolder: () => Promise<void>
  importarCaminhos: (caminhos: string[]) => Promise<ImportacaoAceita>
  escolherItensParaImportar: () => Promise<string[]>
  buscarJob: (jobId: number) => Promise<JobResumo>
  listarJobs: () => Promise<ListaDeJobs>
  acaoNoJob: (jobId: number, acao: AcaoDaFila) => Promise<JobResumo>
  /** Caminho real de um arquivo ou pasta arrastado (Electron `webUtils`; não passa pelo IPC). */
  caminhoDoArquivo: (arquivo: File) => string
}

/** Os canais de consulta não recebem argumentos; qualquer argumento é rejeitado no main. */
export function hasNoArguments(args: readonly unknown[]): boolean {
  return args.length === 0
}

/**
 * Valida a entrada de `videos:import` no main: uma lista de caminhos não vazia, com texto em
 * cada item e no máximo `MAX_CAMINHOS_POR_IMPORTACAO`. Qualquer outra forma é rejeitada.
 */
export function validaCaminhos(args: readonly unknown[]): string[] {
  if (args.length !== 1) throw new Error('videos:import espera uma lista de caminhos')
  const [caminhos] = args
  const valida =
    Array.isArray(caminhos) &&
    caminhos.length > 0 &&
    caminhos.length <= MAX_CAMINHOS_POR_IMPORTACAO &&
    caminhos.every((c) => typeof c === 'string' && c.trim() !== '')
  if (!valida) throw new Error('lista de caminhos inválida')
  return caminhos as string[]
}

/** Valida o ID do job em `jobs:get`: inteiro positivo. */
export function validaJobId(args: readonly unknown[]): number {
  if (args.length !== 1) throw new Error('jobs:get espera o ID do job')
  const [id] = args
  if (typeof id !== 'number' || !Number.isSafeInteger(id) || id <= 0) {
    throw new Error('ID de job inválido')
  }
  return id
}

/** Valida `jobs:action`: ID do job e uma ação conhecida da fila. */
export function validaAcaoNaFila(args: readonly unknown[]): { jobId: number; acao: AcaoDaFila } {
  if (args.length !== 2) throw new Error('jobs:action espera o ID do job e a ação')
  const [jobId, acao] = args
  if (typeof jobId !== 'number' || !Number.isSafeInteger(jobId) || jobId <= 0) {
    throw new Error('ID de job inválido')
  }
  if (typeof acao !== 'string' || !(ACOES_DA_FILA as readonly string[]).includes(acao)) {
    throw new Error('ação de fila inválida')
  }
  return { jobId, acao: acao as AcaoDaFila }
}
