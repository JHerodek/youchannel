// Modo de teste das contas (e2e): sem navegador nem rede. Ligado só com YOUCHANNEL_FAKE_OAUTH=1.
import type { FetchLike } from '../oauth/google'
import type { OAuthDaConta } from './contaYoutube'
import type { OAuthDoTikTok } from './contaTikTok'

export const CANAL_FALSO = { id: 'UC-canal-de-teste', titulo: 'Canal de teste' }
export const PERFIL_META_FALSO = { id: '17841-perfil-de-teste', nome: 'Perfil de teste' }

export function ativoModoDeTesteOAuth(env: NodeJS.ProcessEnv): boolean {
  return env.YOUCHANNEL_FAKE_OAUTH === '1'
}

export function oauthFalso(): OAuthDaConta & { conectado: boolean } {
  const estado = { conectado: false }
  return {
    get conectado() {
      return estado.conectado
    },
    async connect() {
      estado.conectado = true
    },
    async disconnect() {
      estado.conectado = false
    },
    async getAccessToken() {
      return 'token-de-teste'
    },
  }
}

/** OAuth do TikTok no modo de teste (e2e): conta fictícia, sem rede. */
export const OPEN_ID_TIKTOK_FALSO = 'open-id-tiktok-falso'

export function oauthTikTokFalso(): OAuthDoTikTok {
  const estado = { conectado: false }
  return {
    async connect() {
      estado.conectado = true
      return { connected: true }
    },
    async disconnect() {
      estado.conectado = false
    },
    async getAccessToken() {
      return 'token-de-teste'
    },
    async getOpenId() {
      return OPEN_ID_TIKTOK_FALSO
    },
  }
}

export const fetchCanalFalso: FetchLike = async () => ({
  ok: true,
  status: 200,
  json: async () => ({ items: [{ id: CANAL_FALSO.id, snippet: { title: CANAL_FALSO.titulo } }] }),
})

/** Perfil da Graph API no modo de teste (e2e): mesma forma de `buscarPerfilMeta`. */
export const fetchPerfilMetaFalso: FetchLike = async () => ({
  ok: true,
  status: 200,
  json: async () => ({ id: PERFIL_META_FALSO.id, name: PERFIL_META_FALSO.nome }),
})
