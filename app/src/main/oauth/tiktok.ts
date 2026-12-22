// OAuth do TikTok pelo serviço de callback (RF-07, RN-15). A troca do código e a renovação exigem o
// `client_secret`, que fica só no Worker: o app chama `POST {callback}/refresh/tiktok` para renovar.
// O refresh token rotaciona a cada renovação, então só uma renovação roda por vez (ver `renovacao`).
import { randomBytes } from 'node:crypto'
import { createServer } from 'node:http'
import type { VaultLike } from '../vault/vault'
import { ErroDeRetorno, esperarRetornoDoWorker, ouvir } from './callbackWorker'

export const TIKTOK_AUTH_URL = 'https://www.tiktok.com/v2/auth/authorize/'
export const VAULT_KEY_TIKTOK = 'oauth.tiktok'
/** Escopos: `video.publish` (Direct Post) e `user.info.basic` (identidade), ambos na doc. */
export const TIKTOK_SCOPES = ['user.info.basic', 'video.publish']
const TEMPO_MAXIMO_CONSENTIMENTO_MS = 5 * 60_000
const PAUSA_FINAL_MS = 2_000
/** Renova com esta antecedência para não usar um token prestes a vencer. */
const MARGEM_RENOVACAO_MS = 5 * 60_000

export type FetchLikeTikTok = (
  url: string,
  init: { method: string; headers: Record<string, string>; body: string },
) => Promise<{ ok: boolean; status: number; json(): Promise<unknown> }>

export interface TikTokOAuthDeps {
  clientKey: string
  /** URL pública do serviço de callback, sem barra final. */
  callbackUrl: string
  vault: VaultLike
  openExternal: (url: string) => Promise<void> | void
  fetch: FetchLikeTikTok
  timeoutMs?: number
  pausaFinalMs?: number
  now?: () => number
}

export type CodigoErroTikTok =
  'negado' | 'estado_invalido' | 'troca_falhou' | 'tempo_esgotado' | 'sem_conta' | 'expirado'

export class TikTokOAuthError extends ErroDeRetorno {
  constructor(
    message: string,
    readonly codigoTikTok: CodigoErroTikTok,
  ) {
    super(message, codigoTikTok as never)
    this.name = 'TikTokOAuthError'
  }
}

/** Par de tokens guardado no cofre; o refresh token é trocado a cada renovação. */
export interface TokensTikTok {
  accessToken: string
  refreshToken: string
  expiresAt: number
  refreshExpiresAt: number
  openId: string
}

interface RespostaRenovacao {
  access_token?: unknown
  refresh_token?: unknown
  expires_in?: unknown
  refresh_expires_in?: unknown
  open_id?: unknown
}

export class TikTokOAuth {
  private readonly now: () => number
  /** Renovação em voo: chamadas concorrentes esperam a mesma (o refresh token só vale uma vez). */
  private renovacao: Promise<TokensTikTok> | undefined

  constructor(private readonly deps: TikTokOAuthDeps) {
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
      (m, c) => new TikTokOAuthError(m, c),
    )
    // Se o navegador não abrir, ninguém espera `retorno`: sem tratador ele ficaria órfão (R13-12).
    retorno.catch(() => undefined)
    try {
      const url = new URL(TIKTOK_AUTH_URL)
      url.search = new URLSearchParams({
        client_key: this.deps.clientKey,
        scope: TIKTOK_SCOPES.join(','),
        response_type: 'code',
        redirect_uri: `${this.deps.callbackUrl}/callback/tiktok`,
        state: `${nonce}.${porta}`,
      }).toString()
      await this.deps.openExternal(url.toString())
      const dados = await retorno
      if (!dados.access_token || !dados.refresh_token || !dados.open_id) {
        throw new TikTokOAuthError('A troca de tokens falhou.', 'troca_falhou')
      }
      this.gravar(this.montar(dados))
      return this.status()
    } catch (erro) {
      servidor.close()
      throw erro
    }
  }

  /** Access token válido; renova pelo Worker perto de vencer, ou já se `forcarRenovacao`. */
  async getAccessToken(forcarRenovacao = false): Promise<string> {
    const tokens = this.ler()
    if (!tokens) throw new TikTokOAuthError('Nenhuma conta do TikTok conectada.', 'sem_conta')
    if (!forcarRenovacao && tokens.expiresAt - this.now() > MARGEM_RENOVACAO_MS) {
      return tokens.accessToken
    }
    return (await this.renovar(tokens)).accessToken
  }

  /** Conta do TikTok (`open_id`), sem token. */
  async getOpenId(): Promise<string> {
    const tokens = this.ler()
    if (!tokens) throw new TikTokOAuthError('Nenhuma conta do TikTok conectada.', 'sem_conta')
    return tokens.openId
  }

  /** Desconecta: apaga do cofre. */
  async disconnect(): Promise<void> {
    this.deps.vault.delete(VAULT_KEY_TIKTOK)
  }

  private renovar(atuais: TokensTikTok): Promise<TokensTikTok> {
    if (!this.renovacao) {
      this.renovacao = this.executarRenovacao(atuais).finally(() => {
        this.renovacao = undefined
      })
    }
    return this.renovacao
  }

  private async executarRenovacao(atuais: TokensTikTok): Promise<TokensTikTok> {
    if (atuais.refreshExpiresAt <= this.now()) {
      throw new TikTokOAuthError('A conexão do TikTok expirou. Conecte de novo.', 'expirado')
    }
    const resposta = await this.deps.fetch(`${this.deps.callbackUrl}/refresh/tiktok`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ refresh_token: atuais.refreshToken }).toString(),
    })
    const dados = resposta.ok ? ((await resposta.json()) as RespostaRenovacao) : undefined
    // O cofre pode ter mudado durante a espera (reconexão ou desconexão): vale o que está lá agora,
    // tanto no sucesso quanto na falha da renovação antiga (R12-28).
    const noCofre = this.ler()
    if (!noCofre) throw new TikTokOAuthError('Nenhuma conta do TikTok conectada.', 'sem_conta')
    if (noCofre.refreshToken !== atuais.refreshToken) return noCofre
    // O callback responde 401 só para `invalid_grant`; qualquer outra falha é temporária.
    if (resposta.status === 401) {
      throw new TikTokOAuthError('A conexão do TikTok expirou. Conecte de novo.', 'expirado')
    }
    if (
      !dados ||
      typeof dados.access_token !== 'string' ||
      typeof dados.refresh_token !== 'string'
    ) {
      throw new TikTokOAuthError('A renovação do TikTok falhou. Tente de novo.', 'troca_falhou')
    }
    const novos = this.montar({
      access_token: dados.access_token,
      refresh_token: dados.refresh_token,
      expires_in: String(dados.expires_in),
      refresh_expires_in: String(dados.refresh_expires_in),
      open_id: typeof dados.open_id === 'string' ? dados.open_id : atuais.openId,
    })
    this.gravar(novos)
    return novos
  }

  private montar(dados: Record<string, unknown> | Record<string, string>): TokensTikTok {
    const agora = this.now()
    const vidaAcesso = Number(dados.expires_in)
    const vidaRenovacao = Number(dados.refresh_expires_in)
    return {
      accessToken: String(dados.access_token),
      refreshToken: String(dados.refresh_token),
      expiresAt: agora + (Number.isFinite(vidaAcesso) && vidaAcesso > 0 ? vidaAcesso : 7200) * 1000,
      refreshExpiresAt:
        agora +
        (Number.isFinite(vidaRenovacao) && vidaRenovacao > 0 ? vidaRenovacao : 15552000) * 1000,
      openId: String(dados.open_id),
    }
  }

  private ler(): TokensTikTok | undefined {
    const bruto = this.deps.vault.get(VAULT_KEY_TIKTOK)
    return bruto ? (JSON.parse(bruto) as TokensTikTok) : undefined
  }

  private gravar(tokens: TokensTikTok): void {
    this.deps.vault.set(VAULT_KEY_TIKTOK, JSON.stringify(tokens))
  }
}
