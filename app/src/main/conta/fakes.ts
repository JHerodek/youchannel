// Modo de teste das contas (e2e): sem navegador nem rede. Ligado só com YOUCHANNEL_FAKE_OAUTH=1.
import type { FetchLike } from '../oauth/google'
import type { OAuthDaConta } from './contaYoutube'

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
