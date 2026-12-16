import type { PublicacaoResumo } from '../../shared/ipc'
import { type AvisoDePublicacao, avisosDasMudancas } from './avisos'

export interface OpcoesDoMonitor {
  /** Lista todas as publicações do motor. Pode falhar se o motor ainda não estiver pronto. */
  listar: () => Promise<readonly PublicacaoResumo[]>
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
      for (const aviso of avisos) this.opcoes.notificar(aviso)
    } catch (erro) {
      const motivo = erro instanceof Error ? erro.message : 'erro desconhecido'
      this.opcoes.registrar(`Não foi possível consultar as publicações: ${motivo}`)
    } finally {
      this.verificando = false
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
