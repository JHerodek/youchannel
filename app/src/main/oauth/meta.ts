// OAuth da Meta (Instagram, Facebook Login for Business) pelo serviço de callback (RF-07, RN-15).
// O navegador vai à Meta, que devolve o código ao Worker; o Worker troca o código pelo segredo do
// app e devolve os tokens em 127.0.0.1 (ver callbackWorker.ts). O Worker já troca o token de curta
// duração pelo de longa duração (~60 dias, RN-15); o app guarda o token e a validade no cofre e pede
// reconexão quando expira. Sem refresh token: a Meta não renova sem novo login.
import { randomBytes } from 'node:crypto'
import { createServer } from 'node:http'
import type { VaultLike } from '../vault/vault'
import {
  type CodigoDeRetorno,
  ErroDeRetorno,
  esperarRetornoDoWorker,
  ouvir,
} from './callbackWorker'

export const META_AUTH_URL = 'https://www.facebook.com/v27.0/dialog/oauth'
export const VAULT_KEY_META = 'oauth.meta'
/** Permissões do Facebook Login for Business para publicar no Instagram (docs em INTEGRACOES.md). */
export const META_SCOPES = [
  'instagram_basic',
  'instagram_content_publish',
  'instagram_manage_comments',
  'pages_read_engagement',
  // Sem este, /me/accounts não lista as páginas e a conta do Instagram não é achada.
  'pages_show_list',
]
const TEMPO_MAXIMO_CONSENTIMENTO_MS = 5 * 60_000
const PAUSA_FINAL_MS = 2_000

export interface MetaOAuthDeps {
  appId: string
  /** URL pública do serviço de callback, sem barra final (ex.: https://…workers.dev). */
  callbackUrl: string
  vault: VaultLike
  openExternal: (url: string) => Promise<void> | void
  timeoutMs?: number
  pausaFinalMs?: number
  now?: () => number
}

export type CodigoErroMeta = CodigoDeRetorno | 'sem_conta' | 'expirado'

export class MetaOAuthError extends ErroDeRetorno {
  constructor(
    message: string,
    readonly codigoMeta: CodigoErroMeta,
  ) {
    super(message, codigoMeta as CodigoDeRetorno)
    this.name = 'MetaOAuthError'
  }
}

interface TokensMeta {
  accessToken: string
  tokenType?: string
  expiresAt?: number
}

export class MetaOAuth {
  private readonly now: () => number

  constructor(private readonly deps: MetaOAuthDeps) {
    this.now = deps.now ?? Date.now
  }

  status(): { connected: boolean } {
    return { connected: this.ler() !== undefined }
  }

  async connect(): Promise<{ connected: boolean }> {
    const nonce = randomBytes(18).toString('base64url')
    const servidor = createServer()
    const porta = await ouvir(servidor)
    const retorno = esperarRetornoDoWorker(
      servidor,
      nonce,
      this.deps.timeoutMs ?? TEMPO_MAXIMO_CONSENTIMENTO_MS,
      this.deps.pausaFinalMs ?? PAUSA_FINAL_MS,
      (m, c) => new MetaOAuthError(m, c),
    )
    // Se o navegador não abrir, ninguém espera `retorno`: sem tratador ele ficaria órfão (R13-12).
    retorno.catch(() => undefined)
    try {
      const url = new URL(META_AUTH_URL)
      url.search = new URLSearchParams({
        client_id: this.deps.appId,
        redirect_uri: `${this.deps.callbackUrl}/callback/meta`,
        response_type: 'code',
        scope: META_SCOPES.join(','),
        state: `${nonce}.${porta}`,
      }).toString()
      await this.deps.openExternal(url.toString())
      const dados = await retorno
      if (!dados.access_token) throw new MetaOAuthError('A troca de tokens falhou.', 'troca_falhou')
      const expiresIn = Number(dados.expires_in)
      this.gravar({
        accessToken: dados.access_token,
        tokenType: dados.token_type,
        expiresAt:
          Number.isFinite(expiresIn) && expiresIn > 0 ? this.now() + expiresIn * 1000 : undefined,
      })
      return this.status()
    } catch (erro) {
      servidor.close()
      throw erro
    }
  }

  /** Token para as chamadas da Meta; sem renovação automática nesta fase. */
  async getAccessToken(): Promise<string> {
    const tokens = this.ler()
    if (!tokens) throw new MetaOAuthError('Nenhuma conta do Instagram conectada.', 'sem_conta')
    if (tokens.expiresAt !== undefined && tokens.expiresAt <= this.now()) {
      throw new MetaOAuthError('A conexão do Instagram expirou. Conecte de novo.', 'expirado')
    }
    return tokens.accessToken
  }

  /** Desconecta: apaga do cofre. Sem refresh token, não há revogação a fazer aqui. */
  async disconnect(): Promise<void> {
    this.deps.vault.delete(VAULT_KEY_META)
  }

  private ler(): TokensMeta | undefined {
    const bruto = this.deps.vault.get(VAULT_KEY_META)
    return bruto ? (JSON.parse(bruto) as TokensMeta) : undefined
  }

  private gravar(tokens: TokensMeta): void {
    this.deps.vault.set(VAULT_KEY_META, JSON.stringify(tokens))
  }
}
