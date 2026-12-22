// Conta do YouTube (RF-07): OAuth pelo navegador, canal lido da API e registro no motor.
// O token fica no cofre do main; o motor recebe só a conta (RN-08).
import type { ContaDaRede } from '../../shared/ipc'
import type { FetchLike } from '../oauth/google'
import { adotarAntesDeConectar, type TokensPorConta } from './tokensPorConta'

export const URL_CANAL_YOUTUBE =
  'https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true'

/** Parte do `GoogleOAuth` que a conta usa. */
export interface OAuthDaConta {
  connect(): Promise<unknown>
  disconnect(): Promise<void>
  getAccessToken(): Promise<string>
}

/** Parte do cliente do motor que a conta usa. */
export interface MotorDaConta {
  listarContas(): Promise<ContaDaRede[]>
  conectarConta(dados: {
    network?: 'youtube' | 'instagram' | 'tiktok'
    display_name: string
    external_id: string
  }): Promise<ContaDaRede>
  desconectarConta(id: number): Promise<void>
}

export class ErroDeCanal extends Error {
  constructor() {
    super('Não foi possível ler o canal do YouTube desta conta.')
    this.name = 'ErroDeCanal'
  }
}

export interface CanalYoutube {
  id: string
  titulo: string
}

/** Lê o canal da conta conectada. Só o ID e o nome vão ao motor. */
export async function buscarCanal(fetch: FetchLike, token: string): Promise<CanalYoutube> {
  // GET sem corpo: o fetch do Node recusa `body` nesse método (ver contaInstagram).
  const resposta = await fetch(URL_CANAL_YOUTUBE, {
    method: 'GET',
    headers: { Authorization: `Bearer ${token}` },
  })
  if (!resposta.ok) throw new ErroDeCanal()
  const dados = (await resposta.json()) as {
    items?: Array<{ id?: unknown; snippet?: { title?: unknown } }>
  }
  const canal = dados.items?.[0]
  if (!canal || typeof canal.id !== 'string' || typeof canal.snippet?.title !== 'string') {
    throw new ErroDeCanal()
  }
  return { id: canal.id, titulo: canal.snippet.title }
}

export class ContaYoutube {
  constructor(
    private readonly deps: {
      oauth: OAuthDaConta
      fetch: FetchLike
      motor: () => MotorDaConta
      porConta?: TokensPorConta
    },
  ) {}

  async conectar(): Promise<ContaDaRede> {
    await this.deps.oauth.connect()
    const token = await this.deps.oauth.getAccessToken()
    const canal = await buscarCanal(this.deps.fetch, token)
    if (this.deps.porConta) {
      await adotarAntesDeConectar(this.deps.porConta, this.deps.motor(), 'youtube', canal.id)
    }
    const conta = await this.deps
      .motor()
      .conectarConta({ display_name: canal.titulo, external_id: canal.id })
    this.deps.porConta?.adotar(conta)
    return conta
  }

  /** Access token válido para o motor publicar (RN-08); renova se preciso. */
  getAccessToken(): Promise<string> {
    return this.deps.oauth.getAccessToken()
  }

  async desconectar(id: number): Promise<void> {
    const motor = this.deps.motor()
    const conta = (await motor.listarContas()).find((c) => c.id === id)
    if (!conta) throw new Error('conta não encontrada')
    // O motor primeiro: se ele falhar, o token continua no cofre e a conta segue utilizável.
    await motor.desconectarConta(id)
    if (conta.network === 'youtube') {
      await (this.deps.porConta
        ? this.deps.porConta.desconectar(conta)
        : this.deps.oauth.disconnect())
    }
  }
}
