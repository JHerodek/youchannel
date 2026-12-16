// OAuth da Meta (Instagram, Facebook Login for Business) pelo serviço de callback (RF-07, RN-15).
// O navegador vai à Meta, que devolve o código ao Worker; o Worker troca o código pelo segredo
// do app e devolve os tokens em 127.0.0.1. Aqui o loopback recebe os tokens UMA vez, guarda no
// cofre e redireciona o navegador para uma URL sem parâmetros (os tokens saem do histórico).
// Sem refresh token: a Meta usa token de curta duração; a troca por longa duração fica para F3-2.
import { randomBytes } from 'node:crypto'
import { createServer, type Server } from 'node:http'
import type { AddressInfo } from 'node:net'
import type { Vault } from '../vault/vault'

export const META_AUTH_URL = 'https://www.facebook.com/v27.0/dialog/oauth'
export const VAULT_KEY_META = 'oauth.meta'
/** Permissões do Facebook Login for Business para publicar no Instagram (docs em INTEGRACOES.md). */
export const META_SCOPES = ['instagram_basic', 'instagram_content_publish', 'pages_read_engagement']
const TEMPO_MAXIMO_CONSENTIMENTO_MS = 5 * 60_000
const PAUSA_FINAL_MS = 2_000
const ROTA_CALLBACK = '/callback'
const ROTA_CONCLUIDO = '/concluido'

export interface MetaOAuthDeps {
  appId: string
  /** URL pública do serviço de callback, sem barra final (ex.: https://…workers.dev). */
  callbackUrl: string
  vault: Vault
  openExternal: (url: string) => Promise<void> | void
  timeoutMs?: number
  pausaFinalMs?: number
  now?: () => number
}

export type CodigoErroMeta =
  'negado' | 'estado_invalido' | 'troca_falhou' | 'tempo_esgotado' | 'sem_conta' | 'expirado'

export class MetaOAuthError extends Error {
  constructor(
    message: string,
    readonly codigo: CodigoErroMeta,
  ) {
    super(message)
    this.name = 'MetaOAuthError'
  }
}

interface TokensMeta {
  accessToken: string
  tokenType?: string
  expiresAt?: number
}

/** Retorno recebido do Worker pelo loopback. Só os campos que o app usa. */
interface RetornoWorker {
  state: string
  provedor?: string
  erro?: string
  access_token?: string
  token_type?: string
  expires_in?: string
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
    const retorno = esperarRetorno(
      servidor,
      nonce,
      this.deps.timeoutMs ?? TEMPO_MAXIMO_CONSENTIMENTO_MS,
      this.deps.pausaFinalMs ?? PAUSA_FINAL_MS,
    )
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
      const tokens = await retorno
      this.gravar(tokens)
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

  /** Desconecta: apaga do cofre. A Meta não tem endpoint de revogação usado aqui (sem refresh token). */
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

function ouvir(servidor: Server): Promise<number> {
  return new Promise((resolve, reject) => {
    servidor.once('error', reject)
    servidor.listen(0, '127.0.0.1', () => resolve((servidor.address() as AddressInfo).port))
  })
}

/**
 * Espera o retorno do Worker. Aceita só o caminho de callback e um `state` com o nonce gerado.
 * Os tokens são lidos uma vez: a resposta é um 302 para `/concluido`, sem parâmetros.
 */
function esperarRetorno(
  servidor: Server,
  nonce: string,
  timeoutMs: number,
  pausaFinalMs: number,
): Promise<TokensMeta> {
  return new Promise((resolve, reject) => {
    let recebido = false
    // O loopback fecha só depois de a página final carregar (ou no timeout).
    const fechaDepois = (): void => {
      setTimeout(() => servidor.close(), pausaFinalMs).unref()
    }
    const timer = setTimeout(() => {
      servidor.close()
      reject(new MetaOAuthError('Tempo esgotado esperando o consentimento.', 'tempo_esgotado'))
    }, timeoutMs)
    servidor.on('request', (req, res) => {
      const url = new URL(req.url ?? '/', 'http://127.0.0.1')
      if (url.pathname === ROTA_CONCLUIDO) {
        res.writeHead(200, {
          'Content-Type': 'text/plain; charset=utf-8',
          'Cache-Control': 'no-store',
        })
        res.end('Pode fechar esta aba e voltar ao YouChannel.')
        return
      }
      if (url.pathname !== ROTA_CALLBACK || recebido) {
        res.writeHead(404, { 'Cache-Control': 'no-store' })
        res.end()
        return
      }
      recebido = true
      const dados = Object.fromEntries(url.searchParams) as unknown as RetornoWorker
      const estadoOk = typeof dados.state === 'string' && dados.state.startsWith(`${nonce}.`)
      res.writeHead(302, {
        Location: ROTA_CONCLUIDO,
        'Cache-Control': 'no-store',
        'Referrer-Policy': 'no-referrer',
      })
      res.end()
      clearTimeout(timer)
      fechaDepois()
      if (!estadoOk)
        return reject(new MetaOAuthError('Retorno da Meta inválido.', 'estado_invalido'))
      if (dados.erro) {
        return reject(
          new MetaOAuthError(
            'O consentimento não foi concluído.',
            dados.erro === 'access_denied' ? 'negado' : 'troca_falhou',
          ),
        )
      }
      if (!dados.access_token)
        return reject(new MetaOAuthError('A troca de tokens falhou.', 'troca_falhou'))
      const expiresIn = Number(dados.expires_in)
      resolve({
        accessToken: dados.access_token,
        tokenType: dados.token_type,
        expiresAt:
          Number.isFinite(expiresIn) && expiresIn > 0 ? Date.now() + expiresIn * 1000 : undefined,
      })
    })
  })
}
