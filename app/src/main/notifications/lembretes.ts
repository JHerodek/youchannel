import type { LembreteVencido } from '../../shared/ipc'
import { TEXTOS_MAIN } from '../textos'

export interface AvisoDeLembrete {
  titulo: string
  mensagem: string
}

/** Fuso usado sem um fuso das Configurações (igual ao do Calendário). */
const FUSO_PADRAO = 'America/Sao_Paulo'

/**
 * Texto do aviso de um lembrete de compromisso (RF-30). O horário sai no fuso configurado pelo
 * usuário (RN-09), não no do sistema.
 */
export function avisoDoLembrete(
  lembrete: LembreteVencido,
  fuso: string = FUSO_PADRAO,
): AvisoDeLembrete {
  const horario = new Date(lembrete.startsAt).toLocaleTimeString('pt-BR', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: fuso,
  })
  return {
    titulo: TEXTOS_MAIN.lembreteCompromisso.titulo(lembrete.title),
    mensagem: TEXTOS_MAIN.lembreteCompromisso.mensagem(horario),
  }
}

export interface OpcoesDoMonitorDeLembretes {
  /** Busca os lembretes vencidos no motor. Pode falhar se o motor ainda não estiver pronto. */
  buscar: () => Promise<readonly LembreteVencido[]>
  /** Fuso das Configurações. Sem ele, ou se a leitura falhar, vale o padrão. */
  lerFuso?: () => Promise<string | undefined>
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
      const lembretes = await this.opcoes.buscar()
      if (lembretes.length === 0) return
      const fuso = await this.fusoDoUsuario()
      for (const lembrete of lembretes) {
        this.opcoes.notificar(avisoDoLembrete(lembrete, fuso))
      }
    } catch (erro) {
      this.opcoes.registrar(`falha ao consultar lembretes: ${String(erro)}`)
    } finally {
      this.verificando = false
    }
  }

  // O motor entrega cada lembrete uma única vez: a falha ao ler o fuso não pode perder o aviso.
  private async fusoDoUsuario(): Promise<string> {
    try {
      return (await this.opcoes.lerFuso?.()) || FUSO_PADRAO
    } catch (erro) {
      this.opcoes.registrar(`falha ao ler o fuso do usuário: ${String(erro)}`)
      return FUSO_PADRAO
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
