import type { LembreteVencido } from '../../shared/ipc'
import { TEXTOS_MAIN } from '../textos'

export interface AvisoDeLembrete {
  titulo: string
  mensagem: string
}

/** Texto do aviso de um lembrete de compromisso (RF-30). O horário sai no fuso do sistema. */
export function avisoDoLembrete(lembrete: LembreteVencido): AvisoDeLembrete {
  const horario = new Date(lembrete.startsAt).toLocaleTimeString('pt-BR', {
    hour: '2-digit',
    minute: '2-digit',
  })
  return {
    titulo: TEXTOS_MAIN.lembreteCompromisso.titulo(lembrete.title),
    mensagem: TEXTOS_MAIN.lembreteCompromisso.mensagem(horario),
  }
}

export interface OpcoesDoMonitorDeLembretes {
  /** Busca os lembretes vencidos no motor. Pode falhar se o motor ainda não estiver pronto. */
  buscar: () => Promise<readonly LembreteVencido[]>
  notificar: (aviso: AvisoDeLembrete) => void
  registrar: (mensagem: string) => void
  intervaloMs?: number
}

const INTERVALO_PADRAO_MS = 60_000

/** Consulta o motor a cada minuto e mostra um aviso por lembrete vencido (RF-30). */
export class MonitorDeLembretes {
  private timer: ReturnType<typeof setInterval> | null = null
  private verificando = false

  constructor(private readonly opcoes: OpcoesDoMonitorDeLembretes) {}

  async verificar(): Promise<void> {
    if (this.verificando) return
    this.verificando = true
    try {
      for (const lembrete of await this.opcoes.buscar()) {
        this.opcoes.notificar(avisoDoLembrete(lembrete))
      }
    } catch (erro) {
      this.opcoes.registrar(`falha ao consultar lembretes: ${String(erro)}`)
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
    if (this.timer === null) return
    clearInterval(this.timer)
    this.timer = null
  }
}
