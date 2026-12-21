import { describe, expect, it } from 'vitest'
import {
  agendaConectadaNoCofre,
  CALENDAR_APP_CREATED_SCOPE,
  GoogleOAuth,
  VAULT_KEY_GOOGLE,
  YOUTUBE_UPLOAD_SCOPE,
  type FetchLike,
} from '../../src/main/oauth/google'
import { chaveDaConta, cofreDaConta } from '../../src/main/conta/tokensPorConta'
import type { VaultLike } from '../../src/main/vault/vault'

function cofreEmMemoria(): VaultLike & { mapa: Map<string, string> } {
  const mapa = new Map<string, string>()
  return {
    mapa,
    get: (k) => mapa.get(k),
    set: (k, v) => void mapa.set(k, v),
    delete: (k) => void mapa.delete(k),
  }
}

const tokens = (scope: string) =>
  JSON.stringify({ accessToken: 'a', refreshToken: 'r', expiresAt: 1, scope })

function montar(escopoGlobal: string | undefined) {
  const cofre = cofreEmMemoria()
  if (escopoGlobal) cofre.set(VAULT_KEY_GOOGLE, tokens(escopoGlobal))
  cofre.set(chaveDaConta(7, VAULT_KEY_GOOGLE), tokens(YOUTUBE_UPLOAD_SCOPE))
  const urls: string[] = []
  const fetch: FetchLike = async (url) => {
    urls.push(url)
    return { ok: true, status: 200, json: async () => ({}) }
  }
  const oauth = new GoogleOAuth({
    clientId: 'c',
    vault: cofreDaConta(cofre, 7),
    openExternal: () => undefined,
    fetch,
    concessaoEmUso: () => agendaConectadaNoCofre(cofre),
  })
  return { cofre, urls, oauth }
}

describe('R5-B2: desconectar o YouTube não derruba a Agenda', () => {
  it('test_r5_b2_nao_revoga_com_agenda_conectada', async () => {
    const { cofre, urls, oauth } = montar(`${YOUTUBE_UPLOAD_SCOPE} ${CALENDAR_APP_CREATED_SCOPE}`)
    await oauth.disconnect()
    expect(urls).toEqual([])
    expect(cofre.get(chaveDaConta(7, VAULT_KEY_GOOGLE))).toBeUndefined()
    expect(cofre.get(VAULT_KEY_GOOGLE)).toBeDefined()
  })

  it('test_r5_b2_revoga_sem_agenda', async () => {
    const { urls, oauth } = montar(YOUTUBE_UPLOAD_SCOPE)
    await oauth.disconnect()
    expect(urls).toHaveLength(1)
    expect(urls[0]).toMatch(/revoke$/)
  })
})
