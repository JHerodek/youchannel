// Auto-update com electron-updater (RP-02): checa ao abrir e a cada 6 h, baixa em
// segundo plano, instala ao fechar e avisa quando a versão nova está baixada.
// Função de testes: recebe o updater por parâmetro, então roda sem Electron nem rede.

export const INTERVALO_CHECAGEM_MS = 6 * 60 * 60 * 1000

export type UpdaterEvent = 'update-available' | 'update-downloaded' | 'error'

/** Subconjunto do `autoUpdater` do electron-updater usado aqui. */
export interface UpdaterLike {
  autoDownload: boolean
  autoInstallOnAppQuit: boolean
  on(event: UpdaterEvent, listener: (payload?: unknown) => void): unknown
  checkForUpdates(): Promise<unknown>
}

export interface UpdaterOptions {
  avisarVersaoBaixada: (versao: string) => void
  registrar: (mensagem: string) => void
}

function versaoDe(info: unknown): string {
  if (typeof info === 'object' && info !== null && 'version' in info) {
    const versao = (info as { version: unknown }).version
    if (typeof versao === 'string') return versao
  }
  return 'desconhecida'
}

export class UpdaterController {
  private readonly updater: UpdaterLike
  private readonly opcoes: UpdaterOptions
  private timer: ReturnType<typeof setInterval> | undefined

  constructor(updater: UpdaterLike, opcoes: UpdaterOptions) {
    this.updater = updater
    this.opcoes = opcoes
  }

  /** Liga os eventos, faz a primeira checagem e agenda as seguintes a cada 6 h. */
  iniciar(): void {
    if (this.timer !== undefined) return

    this.updater.autoDownload = true
    this.updater.autoInstallOnAppQuit = true
    this.updater.on('update-available', (info) => {
      this.opcoes.registrar(`atualização ${versaoDe(info)} disponível`)
    })
    this.updater.on('update-downloaded', (info) => {
      this.opcoes.avisarVersaoBaixada(versaoDe(info))
    })
    this.updater.on('error', (erro) => {
      this.opcoes.registrar(`erro no auto-update: ${String(erro)}`)
    })

    this.checar()
    this.timer = setInterval(() => this.checar(), INTERVALO_CHECAGEM_MS)
  }

  parar(): void {
    if (this.timer !== undefined) clearInterval(this.timer)
    this.timer = undefined
  }

  checar(): void {
    this.updater.checkForUpdates().catch((erro: unknown) => {
      this.opcoes.registrar(`falha ao checar atualizações: ${String(erro)}`)
    })
  }
}
