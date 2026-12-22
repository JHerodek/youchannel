// Google Agenda (RF-31): consentimento incremental na conta Google já usada pelo YouTube,
// criação da agenda "YouChannel" pelo motor. O token é lido do cofre e só segue na chamada
// ao motor; o retorno ao renderer não leva token (RN-08).
import type { AgendaGoogle } from '../../shared/ipc'
import { CALENDAR_APP_CREATED_SCOPE, YOUTUBE_UPLOAD_SCOPE } from '../oauth/google'

/** Escopos pedidos: os do YouTube continuam, e a agenda entra por consentimento incremental. */
export const ESCOPOS_DA_AGENDA = [YOUTUBE_UPLOAD_SCOPE, CALENDAR_APP_CREATED_SCOPE]

/** Parte do `GoogleOAuth` que a agenda usa. */
export interface OAuthDaAgenda {
  connect(escopos?: string[]): Promise<unknown>
  getAccessToken(): Promise<string>
}

/** Parte do cliente do motor que a agenda usa. */
export interface MotorDaAgenda {
  statusAgendaGoogle(): Promise<AgendaGoogle>
  criarAgendaGoogle(accessToken: string): Promise<AgendaGoogle>
}

export class ContaAgenda {
  constructor(
    private readonly deps: {
      oauth: OAuthDaAgenda
      motor: () => MotorDaAgenda
      /** Retoma a sincronização, pausada se a agenda tinha sido apagada. */
      aoConectar?: () => void
    },
  ) {}

  async conectar(): Promise<AgendaGoogle> {
    await this.deps.oauth.connect(ESCOPOS_DA_AGENDA)
    const token = await this.deps.oauth.getAccessToken()
    const agenda = await this.deps.motor().criarAgendaGoogle(token)
    this.deps.aoConectar?.()
    return agenda
  }
}
