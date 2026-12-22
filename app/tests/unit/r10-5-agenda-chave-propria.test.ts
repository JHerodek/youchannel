import { describe, expect, it } from 'vitest'
import {
  agendaConectadaNoCofre,
  CALENDAR_APP_CREATED_SCOPE,
  GoogleOAuth,
  migrarChaveDaAgenda,
  VAULT_KEY_AGENDA,
  VAULT_KEY_GOOGLE,
  YOUTUBE_UPLOAD_SCOPE,
  type FetchLike,
} from '../../src/main/oauth/google'
import { chaveDaConta, cofreDaConta, TokensPorConta } from '../../src/main/conta/tokensPorConta'
import type { VaultLike } from '../../src/main/vault/vault'
import type { ContaDaRede } from '../../src/shared/ipc'

const ESCOPO_AGENDA = `${YOUTUBE_UPLOAD_SCOPE} ${CALENDAR_APP_CREATED_SCOPE}`

function cofreEmMemoria(): VaultLike & { mapa: Map<string, string> } {
  const mapa = new Map<string, string>()
  return {
    mapa,
    get: (k) => mapa.get(k),
    set: (k, v) => void mapa.set(k, v),
    delete: (k) => void mapa.delete(k),
  }
}

/** OAuth real com navegador e Google falsos: o consentimento devolve a conta indicada. */
function oauthDe(conta: string, escopo: string, vault: VaultLike, chaveDoCofre?: string) {
  const urls: string[] = []
  const fetch: FetchLike = async (url) => {
    urls.push(url)
    return {
      ok: true,
      status: 200,
      json: async () => ({
        access_token: `access-${conta}`,
        refresh_token: `refresh-${conta}`,
        expires_in: 3600,
        scope: escopo,
      }),
    }
  }
  const oauth = new GoogleOAuth({
    clientId: 'c',
    vault,
    fetch,
    chaveDoCofre,
    timeoutMs: 2000,
    openExternal: (u) => {
      const url = new URL(u)
      const retorno = new URL(url.searchParams.get('redirect_uri') as string)
      retorno.searchParams.set('code', 'c')
      retorno.searchParams.set('state', url.searchParams.get('state') as string)
      void globalThis.fetch(retorno)
    },
  })
  return { oauth, urls }
}

const conta = (id: number): ContaDaRede => ({
  id,
  network: 'youtube',
  displayName: `Canal ${id}`,
  externalId: `ext-${id}`,
  state: 'conectada',
})

const guardado = (nome: string, scope: string) =>
  JSON.stringify({
    accessToken: `access-${nome}`,
    refreshToken: `refresh-${nome}`,
    expiresAt: Date.now() + 3_600_000,
    scope,
  })

describe('R10-5: a Agenda tem chave própria no cofre', () => {
  it('test_r10_5_conectar_conta_b_nao_altera_o_token_da_agenda', async () => {
    const cofre = cofreEmMemoria()
    const agenda = oauthDe('A', ESCOPO_AGENDA, cofre, VAULT_KEY_AGENDA).oauth
    await agenda.connect()
    const antes = cofre.get(VAULT_KEY_AGENDA)

    await oauthDe('B', YOUTUBE_UPLOAD_SCOPE, cofre).oauth.connect()
    new TokensPorConta({
      cofre: () => cofre,
      redes: {
        youtube: {
          chaveDoCofre: VAULT_KEY_GOOGLE,
          criar: () => oauthDe('B', YOUTUBE_UPLOAD_SCOPE, cofre).oauth,
        },
      },
    }).adotar(conta(2))

    expect(cofre.get(VAULT_KEY_AGENDA)).toBe(antes)
    expect(await agenda.getAccessToken()).toBe('access-A')
    expect(agendaConectadaNoCofre(cofre)).toBe(true)
  })

  it('test_r10_5_desconectar_o_canal_b_nao_revoga_com_a_agenda_de_a', async () => {
    const cofre = cofreEmMemoria()
    await oauthDe('A', ESCOPO_AGENDA, cofre, VAULT_KEY_AGENDA).oauth.connect()
    await oauthDe('B', YOUTUBE_UPLOAD_SCOPE, cofre).oauth.connect()
    cofre.set(chaveDaConta(2, VAULT_KEY_GOOGLE), guardado('B', YOUTUBE_UPLOAD_SCOPE))

    const urls: string[] = []
    const canalB = new GoogleOAuth({
      clientId: 'c',
      vault: cofreDaConta(cofre, 2),
      openExternal: () => undefined,
      fetch: async (url) => {
        urls.push(url)
        return { ok: true, status: 200, json: async () => ({}) }
      },
      concessaoEmUso: () => agendaConectadaNoCofre(cofre),
    })
    await canalB.disconnect()

    expect(urls).toEqual([])
    expect(cofre.get(VAULT_KEY_AGENDA)).toContain('refresh-A')
  })

  it('test_r10_5_migracao_preserva_o_token_da_agenda', async () => {
    const cofre = cofreEmMemoria()
    const atual = guardado('A', ESCOPO_AGENDA)
    cofre.set(VAULT_KEY_GOOGLE, atual)

    migrarChaveDaAgenda(cofre)
    await oauthDe('B', YOUTUBE_UPLOAD_SCOPE, cofre).oauth.connect()

    expect(cofre.get(VAULT_KEY_AGENDA)).toBe(atual)
    const agenda = oauthDe('A', ESCOPO_AGENDA, cofre, VAULT_KEY_AGENDA).oauth
    expect(await agenda.getAccessToken()).toBe('access-A')
  })

  it('test_r10_5_migracao_nao_sobrescreve_nem_copia_token_sem_agenda', () => {
    const cofre = cofreEmMemoria()
    cofre.set(VAULT_KEY_GOOGLE, guardado('B', YOUTUBE_UPLOAD_SCOPE))
    migrarChaveDaAgenda(cofre)
    expect(cofre.get(VAULT_KEY_AGENDA)).toBeUndefined()

    cofre.set(VAULT_KEY_AGENDA, guardado('A', ESCOPO_AGENDA))
    cofre.set(VAULT_KEY_GOOGLE, guardado('B', ESCOPO_AGENDA))
    migrarChaveDaAgenda(cofre)
    expect(cofre.get(VAULT_KEY_AGENDA)).toContain('refresh-A')
  })

  it('test_r10_5_migracao_sem_cofre_do_sistema_nao_derruba_o_app', () => {
    const semCofre: VaultLike = {
      get: () => {
        throw new Error('cofre indisponível')
      },
      set: () => undefined,
      delete: () => undefined,
    }
    expect(() => migrarChaveDaAgenda(semCofre)).not.toThrow()
  })
})
