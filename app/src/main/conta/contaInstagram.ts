// Conta do Instagram (RF-07): OAuth da Meta pelo callback, identidade lida da Graph API e registro
// no motor. O token fica no cofre do main; o motor recebe só a conta (RN-08).
import type { FetchLike } from '../oauth/google'
import type { MotorDaConta, OAuthDaConta } from './contaYoutube'
import { adotarAntesDeConectar, type TokensPorConta } from './tokensPorConta'

/** Identidade do usuário que autorizou o app (`id` e `name`), pela Graph API v27.0. */
export const URL_PERFIL_META = 'https://graph.facebook.com/v27.0/me'

export class ErroDePerfil extends Error {
  constructor() {
    super('Não foi possível ler a conta do Instagram desta conexão.')
    this.name = 'ErroDePerfil'
  }
}

export interface PerfilMeta {
  id: string
  nome: string
}

/** Lê o `id` e o `name` de quem autorizou. Só esses dois campos vão ao motor. */
export async function buscarPerfilMeta(fetch: FetchLike, token: string): Promise<PerfilMeta> {
  const url = new URL(URL_PERFIL_META)
  url.search = new URLSearchParams({ fields: 'id,name', access_token: token }).toString()
  // GET sem corpo: o fetch do Node recusa `body` nesse método.
  const resposta = await fetch(url.toString(), { method: 'GET', headers: {} })
  if (!resposta.ok) throw new ErroDePerfil()
  const dados = (await resposta.json()) as { id?: unknown; name?: unknown }
  if (typeof dados.id !== 'string' || typeof dados.name !== 'string') throw new ErroDePerfil()
  return { id: dados.id, nome: dados.name }
}

export class ContaInstagram {
  constructor(
    private readonly deps: {
      oauth: OAuthDaConta
      fetch: FetchLike
      motor: () => MotorDaConta
      porConta?: TokensPorConta
    },
  ) {}

  async conectar() {
    await this.deps.oauth.connect()
    const token = await this.deps.oauth.getAccessToken()
    const perfil = await buscarPerfilMeta(this.deps.fetch, token)
    if (this.deps.porConta) {
      await adotarAntesDeConectar(this.deps.porConta, this.deps.motor(), 'instagram', perfil.id)
    }
    const conta = await this.deps.motor().conectarConta({
      network: 'instagram',
      display_name: perfil.nome,
      external_id: perfil.id,
    })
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
    if (conta.network === 'instagram') {
      await (this.deps.porConta
        ? this.deps.porConta.desconectar(conta)
        : this.deps.oauth.disconnect())
    }
  }
}
