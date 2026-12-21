import type { ContaDaRede, PublicacaoResumo } from '../../shared/ipc'
import { type AvisoDePublicacao, avisosDasMudancas } from './avisos'

export interface OpcoesDoMonitor {
  /** Lista todas as publicações do motor. Pode falhar se o motor ainda não estiver pronto. */
  listar: () => Promise<readonly PublicacaoResumo[]>
  /** Para saber por que a publicação pede ação: conta desconectada ou conexão perdida. */
  listarContas?: () => Promise<readonly ContaDaRede[]>
  notificar: (aviso: AvisoDePublicacao) => void
  registrar: (mensagem: string) => void
  intervaloMs?: number
}

const INTERVALO_PADRAO_MS = 30_000

/** Consulta o motor em intervalo e avisa as transições de estado (RF-16). */
export class MonitorDePublicacoes {
  private vistos = new Map<number, string>()
  private timer: ReturnType<typeof setInterval> | null = null
  private verificando = false

  constructor(private readonly opcoes: OpcoesDoMonitor) {}

  async verificar(): Promise<void> {
    if (this.verificando) return
    this.verificando = true
    try {
      const publicacoes = await this.opcoes.listar()
      const { avisos, estados } = avisosDasMudancas(this.vistos, publicacoes)
      this.vistos = estados
      const perdidas = await this.publicacoesComConexaoPerdida(publicacoes, avisos)
      for (const aviso of avisos)
        this.opcoes.notificar(
          perdidas.has(aviso.publicacaoId) ? { ...aviso, conexaoPerdida: true } : aviso,
        )
    } catch (erro) {
      const motivo = erro instanceof Error ? erro.message : 'erro desconhecido'
      this.opcoes.registrar(`Não foi possível consultar as publicações: ${motivo}`)
    } finally {
      this.verificando = false
    }
  }

  /** Falha ao listar as contas não pode engolir o aviso: segue com o texto padrão. */
  private async publicacoesComConexaoPerdida(
    publicacoes: readonly PublicacaoResumo[],
    avisos: readonly AvisoDePublicacao[],
  ): Promise<ReadonlySet<number>> {
    if (!this.opcoes.listarContas || !avisos.some((a) => a.tipo === 'requer_acao')) return new Set()
    try {
      const contas = await this.opcoes.listarContas()
      const perdidas = new Set(contas.filter((c) => c.state === 'requer_acao').map((c) => c.id))
      return new Set(publicacoes.filter((p) => perdidas.has(p.accountId)).map((p) => p.id))
    } catch (erro) {
      const motivo = erro instanceof Error ? erro.message : 'erro desconhecido'
      this.opcoes.registrar(`Não foi possível consultar as contas: ${motivo}`)
      return new Set()
    }
  }

  iniciar(): void {
    if (this.timer !== null) return
    this.timer = setInterval(
      () => void this.verificar(),
      this.opcoes.intervaloMs ?? INTERVALO_PADRAO_MS,
    )
  }

  parar(): void {
    if (this.timer !== null) clearInterval(this.timer)
    this.timer = null
  }
}
