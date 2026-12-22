// OAuth do Google para app instalado (RF-07, RN-08): navegador do sistema, retorno em
// 127.0.0.1 numa porta livre e PKCE. Os tokens ficam só no cofre; o motor recebe o access
// token a cada chamada (`getAccessToken`) e o refresh_token nunca sai do main.
import { createServer, type Server } from 'node:http'
import type { AddressInfo } from 'node:net'
import { TEXTOS_MAIN } from '../textos'
import type { VaultLike } from '../vault/vault'
import { criarPkce, criarState } from './pkce'

export const GOOGLE_ENDPOINTS = {
  auth: 'https://accounts.google.com/o/oauth2/v2/auth',
  token: 'https://oauth2.googleapis.com/token',
  revoke: 'https://oauth2.googleapis.com/revoke',
} as const

export const YOUTUBE_UPLOAD_SCOPE = 'https://www.googleapis.com/auth/youtube.upload'
/**
 * Escopos da conta do YouTube: envio (RF-08), leitura do canal (RF-07), comentários (EF-Q35) e
 * métricas do YouTube Analytics (RF-26). Quem conectou antes precisa reconectar para conceder.
 */
export const YOUTUBE_SCOPES: readonly string[] = [
  YOUTUBE_UPLOAD_SCOPE,
  'https://www.googleapis.com/auth/youtube.force-ssl',
  'https://www.googleapis.com/auth/yt-analytics.readonly',
]
/** Agenda própria do app no Google Agenda (RF-31): só eventos criados pelo YouChannel. */
export const CALENDAR_APP_CREATED_SCOPE = 'https://www.googleapis.com/auth/calendar.app.created'
export const VAULT_KEY_GOOGLE = 'oauth.google'
/** Chave só da Agenda (R10-5): conectar um canal de outra conta Google não troca o token dela. */
export const VAULT_KEY_AGENDA = 'oauth.google.agenda'
const MARGEM_RENOVACAO_MS = 60_000
const TEMPO_MAXIMO_CONSENTIMENTO_MS = 5 * 60_000

export type FetchLike = (
  url: string,
  init: { method: string; headers: Record<string, string>; body?: string },
) => Promise<{ ok: boolean; status: number; json(): Promise<unknown> }>

export interface GoogleOAuthDeps {
  clientId: string
  vault: VaultLike
  openExternal: (url: string) => Promise<void> | void
  fetch: FetchLike
  endpoints?: typeof GOOGLE_ENDPOINTS
  scopes?: string[]
  /** Chave dos tokens no cofre; o padrão é a do YouTube. */
  chaveDoCofre?: string
  now?: () => number
  timeoutMs?: number
  /** Verdadeiro quando a concessão é usada por outro recurso (Agenda): então não se revoga no Google. */
  concessaoEmUso?: () => boolean
}

interface TokensGuardados {
  accessToken: string
  refreshToken: string
  expiresAt: number
  scope: string
}

function temEscopoDaAgenda(bruto: string | undefined): boolean {
  if (!bruto) return false
  try {
    const { scope } = JSON.parse(bruto) as { scope?: string }
    return (scope ?? '').split(' ').includes(CALENDAR_APP_CREATED_SCOPE)
  } catch {
    return false
  }
}

/**
 * Versões anteriores guardavam a Agenda na chave do YouTube: copia o token para a chave própria.
 * Precisa rodar antes de qualquer conexão nova sobrescrever a chave antiga (R10-5).
 */
export function migrarChaveDaAgenda(vault: VaultLike): void {
  try {
    if (vault.get(VAULT_KEY_AGENDA) !== undefined) return
    const antigo = vault.get(VAULT_KEY_GOOGLE)
    if (antigo !== undefined && temEscopoDaAgenda(antigo)) vault.set(VAULT_KEY_AGENDA, antigo)
  } catch {
    // Sem cofre do sistema o app segue abrindo; o erro aparece na operação que usar o token.
  }
}

/** A Agenda está conectada (chave própria no cofre, com o escopo do calendário)? */
export function agendaConectadaNoCofre(vault: VaultLike): boolean {
  migrarChaveDaAgenda(vault)
  return temEscopoDaAgenda(vault.get(VAULT_KEY_AGENDA))
}

export class OAuthError extends Error {
  constructor(
    message: string,
    readonly codigo:
      'negado' | 'estado_invalido' | 'troca_falhou' | 'sem_conta' | 'tempo_esgotado' | 'expirado',
  ) {
    super(message)
    this.name = 'OAuthError'
  }
}

export interface ContaGoogle {
  connected: boolean
  scope?: string
}

export class GoogleOAuth {
  private readonly endpoints: typeof GOOGLE_ENDPOINTS
  private readonly now: () => number
  private readonly chave: string

  constructor(private readonly deps: GoogleOAuthDeps) {
    this.endpoints = deps.endpoints ?? GOOGLE_ENDPOINTS
    this.now = deps.now ?? Date.now
    this.chave = deps.chaveDoCofre ?? VAULT_KEY_GOOGLE
  }

  status(): ContaGoogle {
    const tokens = this.ler()
    return tokens ? { connected: true, scope: tokens.scope } : { connected: false }
  }

  /** `escopos` pede escopos adicionais; `include_granted_scopes` mantém os já concedidos (RF-31). */
  async connect(escopos?: string[]): Promise<ContaGoogle> {
    const { verifier, challenge } = criarPkce()
    const state = criarState()
    const servidor = createServer()
    const porta = await ouvir(servidor)
    const redirectUri = `http://127.0.0.1:${porta}`
    try {
      const retorno = esperarRetorno(
        servidor,
        state,
        this.deps.timeoutMs ?? TEMPO_MAXIMO_CONSENTIMENTO_MS,
      )
      // Se o navegador não abrir, ninguém espera `retorno`: sem tratador ele ficaria órfão (R13-12).
      retorno.catch(() => undefined)
      const url = new URL(this.endpoints.auth)
      url.search = new URLSearchParams({
        client_id: this.deps.clientId,
        redirect_uri: redirectUri,
        response_type: 'code',
        scope: (escopos ?? this.deps.scopes ?? YOUTUBE_SCOPES).join(' '),
        include_granted_scopes: 'true',
        code_challenge: challenge,
        code_challenge_method: 'S256',
        state,
        access_type: 'offline',
        prompt: 'consent',
      }).toString()
      await this.deps.openExternal(url.toString())
      const codigo = await retorno
      const resposta = await this.pedirToken({
        grant_type: 'authorization_code',
        code: codigo,
        code_verifier: verifier,
        redirect_uri: redirectUri,
        client_id: this.deps.clientId,
      })
      if (!resposta.refresh_token) {
        throw new OAuthError('O Google não devolveu o token de renovação.', 'troca_falhou')
      }
      this.gravar({
        accessToken: resposta.access_token,
        refreshToken: resposta.refresh_token,
        expiresAt: this.now() + resposta.expires_in * 1000,
        scope: resposta.scope,
      })
      return this.status()
    } finally {
      servidor.close()
    }
  }

  /** Access token válido para o motor; renova antes de expirar, ou já se `forcarRenovacao`. */
  async getAccessToken(forcarRenovacao = false): Promise<string> {
    const tokens = this.ler()
    if (!tokens) throw new OAuthError('Nenhuma conta Google conectada.', 'sem_conta')
    if (!forcarRenovacao && tokens.expiresAt - this.now() > MARGEM_RENOVACAO_MS) {
      return tokens.accessToken
    }
    const resposta = await this.pedirToken({
      grant_type: 'refresh_token',
      refresh_token: tokens.refreshToken,
      client_id: this.deps.clientId,
    }).catch((erro: unknown) => {
      // Recusa do Google: só vale depois de reler o cofre (R12-29).
      if (erro instanceof OAuthError) return erro
      throw erro
    })
    // O cofre pode ter mudado durante a espera (reconexão ou desconexão): vale o que está lá agora,
    // tanto no sucesso quanto na falha da renovação antiga.
    const atuais = this.ler()
    if (!atuais) throw new OAuthError('Nenhuma conta Google conectada.', 'sem_conta')
    if (atuais.refreshToken !== tokens.refreshToken) return atuais.accessToken
    if (resposta instanceof OAuthError) throw resposta
    this.gravar({
      ...tokens,
      accessToken: resposta.access_token,
      refreshToken: resposta.refresh_token ?? tokens.refreshToken,
      expiresAt: this.now() + resposta.expires_in * 1000,
      scope: resposta.scope || tokens.scope,
    })
    return resposta.access_token
  }

  /** Desconecta: revoga no Google (melhor esforço) e apaga do cofre. */
  async disconnect(): Promise<void> {
    const tokens = this.ler()
    if (!tokens) return
    // A revogação vale para a concessão inteira: com a Agenda usando o mesmo token, só apaga o local.
    if (this.deps.concessaoEmUso?.()) {
      this.deps.vault.delete(this.chave)
      return
    }
    try {
      await this.deps.fetch(this.endpoints.revoke, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ token: tokens.refreshToken }).toString(),
      })
    } catch {
      // Sem rede: o token local sai do mesmo jeito; a revogação fica a cargo do usuário no Google.
    }
    this.deps.vault.delete(this.chave)
  }

  private ler(): TokensGuardados | undefined {
    const bruto = this.deps.vault.get(this.chave)
    return bruto ? (JSON.parse(bruto) as TokensGuardados) : undefined
  }

  private gravar(tokens: TokensGuardados): void {
    this.deps.vault.set(this.chave, JSON.stringify(tokens))
  }

  private async pedirToken(corpo: Record<string, string>): Promise<RespostaToken> {
    const resposta = await this.deps.fetch(this.endpoints.token, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams(corpo).toString(),
    })
    const dados = (await resposta.json()) as Partial<RespostaToken> & { error?: string }
    if (!resposta.ok && corpo.grant_type === 'refresh_token' && dados.error === 'invalid_grant') {
      // Refresh token revogado ou vencido: não adianta tentar de novo (R5-B5).
      throw new OAuthError('A conexão com o Google expirou ou foi revogada.', 'expirado')
    }
    if (
      !resposta.ok ||
      typeof dados.access_token !== 'string' ||
      typeof dados.expires_in !== 'number'
    ) {
      throw new OAuthError(`A troca de tokens falhou (HTTP ${resposta.status}).`, 'troca_falhou')
    }
    return { scope: '', ...dados } as RespostaToken
  }
}

interface RespostaToken {
  access_token: string
  refresh_token?: string
  expires_in: number
  scope: string
}

function ouvir(servidor: Server): Promise<number> {
  return new Promise((resolve, reject) => {
    servidor.once('error', reject)
    servidor.listen(0, '127.0.0.1', () => resolve((servidor.address() as AddressInfo).port))
  })
}

function esperarRetorno(servidor: Server, state: string, timeoutMs: number): Promise<string> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(
      () => reject(new OAuthError('Tempo esgotado esperando o consentimento.', 'tempo_esgotado')),
      timeoutMs,
    )
    servidor.once('close', () => clearTimeout(timer))
    servidor.on('request', (req, res) => {
      const url = new URL(req.url ?? '/', 'http://127.0.0.1')
      const codigo = url.searchParams.get('code')
      const erro = url.searchParams.get('error')
      const estadoOk = url.searchParams.get('state') === state
      res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8' })
      res.end(TEXTOS_MAIN.oauth.paginaRetorno)
      if (url.pathname !== '/') return
      clearTimeout(timer)
      if (erro) reject(new OAuthError('O consentimento foi negado.', 'negado'))
      else if (!estadoOk || !codigo)
        reject(new OAuthError('Retorno do Google inválido.', 'estado_invalido'))
      else resolve(codigo)
    })
  })
}
