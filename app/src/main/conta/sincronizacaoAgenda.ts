// Ciclo de sincronização com a agenda "YouChannel" (RF-31, RN-19, F6-1-T06): a cada 5 minutos,
// quando a agenda está conectada. O processo main pega o token no cofre e o passa ao motor a
// cada chamada; o motor não o grava (RN-08). Perguntas e avisos do motor viram notificações (FC4-T11).
import type { AgendaGoogle } from '../../shared/ipc'
import type { ResultadoDaSincronizacaoAgenda } from '../engine/http'
import { TEXTOS_MAIN } from '../textos'
import { renovacaoPerdida } from './renovacaoPerdida'

/** Notificação ao usuário sobre o ciclo da agenda. */
export interface AvisoDaAgenda {
  titulo: string
  mensagem: string
}

export const INTERVALO_DA_SINCRONIZACAO_MS = 5 * 60 * 1000

/** Parte do `GoogleOAuth` que o ciclo usa. */
export interface OAuthDaSincronizacao {
  getAccessToken(): Promise<string>
}

/** Parte do cliente do motor que o ciclo usa. */
export interface MotorDaSincronizacao {
  statusAgendaGoogle(): Promise<AgendaGoogle>
  sincronizarAgendaGoogle(accessToken: string): Promise<ResultadoDaSincronizacaoAgenda>
  marcarAgendaRequerAcao?(): Promise<void>
}

export interface OpcoesDoSincronizador {
  oauth: OAuthDaSincronizacao
  motor: () => MotorDaSincronizacao
  registrar: (mensagem: string) => void
  /** Mostra ao usuário as perguntas, os avisos e a agenda ausente do ciclo. */
  notificar?: (aviso: AvisoDaAgenda) => void
  intervaloMs?: number
}

export class SincronizadorDaAgenda {
  private timer: ReturnType<typeof setInterval> | null = null
  private emCurso = false
  private tokenPerdidoAvisado = false

  constructor(private readonly opcoes: OpcoesDoSincronizador) {}

  /** Um ciclo. Devolve `null` quando não há o que sincronizar ou o ciclo anterior ainda roda. */
  async ciclo(): Promise<ResultadoDaSincronizacaoAgenda | null> {
    if (this.emCurso) return null
    this.emCurso = true
    try {
      const motor = this.opcoes.motor()
      const agenda = await motor.statusAgendaGoogle()
      if (!agenda.connected) return null
      const token = await this.opcoes.oauth.getAccessToken()
      this.tokenPerdidoAvisado = false
      const resultado = await motor.sincronizarAgendaGoogle(token)
      if (resultado.agendaAusente) {
        // A agenda sumiu no Google: para até a pessoa responder se deve recriá-la.
        this.parar()
        this.opcoes.registrar('agenda "YouChannel" ausente no Google: sincronização pausada')
      }
      if (resultado.falha) {
        this.opcoes.registrar(`falha ao sincronizar a agenda: ${resultado.falha}`)
      }
      this.avisar(resultado)
      return resultado
    } catch (erro) {
      this.opcoes.registrar(`falha ao sincronizar a agenda: ${String(erro)}`)
      if (renovacaoPerdida(erro)) await this.tratarTokenPerdido()
      return null
    } finally {
      this.emCurso = false
    }
  }

  /** Só marca e avisa: nada é revogado, a concessão pode ser a mesma do YouTube (R5-B5). */
  private async tratarTokenPerdido(): Promise<void> {
    try {
      // Repete a cada ciclo: se o motor falhar agora, o próximo marca.
      await this.opcoes.motor().marcarAgendaRequerAcao?.()
    } catch (erro) {
      this.opcoes.registrar(`falha ao marcar a agenda como requer_acao: ${String(erro)}`)
    }
    if (this.tokenPerdidoAvisado) return
    this.tokenPerdidoAvisado = true
    const t = TEXTOS_MAIN.agendaGoogle
    this.opcoes.notificar?.({ titulo: t.tituloTokenPerdido, mensagem: t.mensagemTokenPerdido })
  }

  private avisar(resultado: ResultadoDaSincronizacaoAgenda): void {
    const notificar = this.opcoes.notificar
    if (!notificar) return
    const t = TEXTOS_MAIN.agendaGoogle
    if (resultado.agendaAusente) {
      notificar({ titulo: t.tituloAgendaAusente, mensagem: t.mensagemAgendaAusente })
    }
    for (const pergunta of resultado.perguntas) {
      notificar({ titulo: t.tituloPergunta, mensagem: pergunta })
    }
    for (const aviso of resultado.avisos) {
      notificar({ titulo: t.tituloAviso, mensagem: aviso })
    }
  }

  iniciar(): void {
    if (this.timer !== null) return
    this.timer = setInterval(
      () => void this.ciclo(),
      this.opcoes.intervaloMs ?? INTERVALO_DA_SINCRONIZACAO_MS,
    )
  }

  parar(): void {
    if (this.timer === null) return
    clearInterval(this.timer)
    this.timer = null
  }
}
