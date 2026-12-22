import { describe, expect, it, vi } from 'vitest'
import { GoogleOAuth, VAULT_KEY_GOOGLE, type FetchLike } from '../../src/main/oauth/google'
import { TikTokOAuth, VAULT_KEY_TIKTOK, type FetchLikeTikTok } from '../../src/main/oauth/tiktok'
import type { Vault } from '../../src/main/vault/vault'

const AGORA = 1_000_000_000

function cofreEmMemoria() {
  const dados = new Map<string, string>()
  return {
    dados,
    get: (chave: string) => dados.get(chave),
    set: (chave: string, valor: string) => void dados.set(chave, valor),
    delete: (chave: string) => void dados.delete(chave),
  }
}

/** Rede presa: a renovação só responde quando o teste liberar. */
function redePresa(corpo: unknown) {
  let liberar!: () => void
  const porta = new Promise<void>((resolve) => (liberar = resolve))
  const fetch = async (url: string) => {
    if (!url.endsWith('/revoke')) await porta
    return { ok: true, status: 200, json: async () => corpo }
  }
  return { fetch, liberar }
}

const google = (refreshToken: string, accessToken: string, expiresAt: number) =>
  JSON.stringify({ accessToken, refreshToken, expiresAt, scope: `escopo-${refreshToken}` })

function ambienteGoogle() {
  const cofre = cofreEmMemoria()
  cofre.set(VAULT_KEY_GOOGLE, google('ANTIGO', 'acesso-antigo', AGORA + 1000))
  const rede = redePresa({ access_token: 'acesso-renovado', expires_in: 3600 })
  const oauth = new GoogleOAuth({
    clientId: 'x',
    vault: cofre as unknown as Vault,
    openExternal: vi.fn(),
    fetch: rede.fetch as FetchLike,
    now: () => AGORA,
  })
  return { cofre, oauth, liberar: rede.liberar }
}

const tiktok = (refreshToken: string, accessToken: string, expiresAt: number) =>
  JSON.stringify({
    accessToken,
    refreshToken,
    expiresAt,
    refreshExpiresAt: AGORA + 86400_000,
    openId: `open-id-${refreshToken}`,
  })

function ambienteTikTok() {
  const cofre = cofreEmMemoria()
  cofre.set(VAULT_KEY_TIKTOK, tiktok('ANTIGO', 'acesso-antigo', AGORA + 1000))
  const rede = redePresa({
    access_token: 'acesso-renovado',
    refresh_token: 'ANTIGO-2',
    expires_in: 7200,
    refresh_expires_in: 15552000,
  })
  const oauth = new TikTokOAuth({
    clientKey: 'k',
    callbackUrl: 'https://oauth.example.workers.dev',
    vault: cofre as unknown as Vault,
    openExternal: vi.fn(),
    fetch: rede.fetch as FetchLikeTikTok,
    now: () => AGORA,
  })
  return { cofre, oauth, liberar: rede.liberar }
}

describe('R12-25 renovação do Google não desfaz reconexão nem desconexão', () => {
  it('r12-25-google_reconexao_durante_a_renovacao_e_mantida', async () => {
    const { cofre, oauth, liberar } = ambienteGoogle()
    const pedido = oauth.getAccessToken()
    const novo = google('NOVO', 'acesso-reconectado', AGORA + 3600_000)
    cofre.set(VAULT_KEY_GOOGLE, novo)
    liberar()

    expect(await pedido).toBe('acesso-reconectado')
    expect(cofre.dados.get(VAULT_KEY_GOOGLE)).toBe(novo)
  })

  it('r12-25-google_desconexao_durante_a_renovacao_nao_devolve_o_token_ao_cofre', async () => {
    const { cofre, oauth, liberar } = ambienteGoogle()
    const pedido = oauth.getAccessToken()
    await oauth.disconnect()
    liberar()

    await expect(pedido).rejects.toMatchObject({ codigo: 'sem_conta' })
    expect(cofre.dados.has(VAULT_KEY_GOOGLE)).toBe(false)
  })

  it('r12-25-google_sem_mudanca_no_cofre_a_renovacao_grava', async () => {
    const { cofre, oauth, liberar } = ambienteGoogle()
    liberar()

    expect(await oauth.getAccessToken()).toBe('acesso-renovado')
    expect(JSON.parse(cofre.dados.get(VAULT_KEY_GOOGLE)!)).toMatchObject({
      accessToken: 'acesso-renovado',
      refreshToken: 'ANTIGO',
      scope: 'escopo-ANTIGO',
    })
  })
})

describe('R12-25 renovação do TikTok não desfaz reconexão nem desconexão', () => {
  it('r12-25-tiktok_reconexao_durante_a_renovacao_e_mantida', async () => {
    const { cofre, oauth, liberar } = ambienteTikTok()
    const pedido = oauth.getAccessToken()
    const novo = tiktok('NOVO', 'acesso-reconectado', AGORA + 3600_000)
    cofre.set(VAULT_KEY_TIKTOK, novo)
    liberar()

    expect(await pedido).toBe('acesso-reconectado')
    expect(cofre.dados.get(VAULT_KEY_TIKTOK)).toBe(novo)
  })

  it('r12-25-tiktok_desconexao_durante_a_renovacao_nao_devolve_o_token_ao_cofre', async () => {
    const { cofre, oauth, liberar } = ambienteTikTok()
    const pedido = oauth.getAccessToken()
    await oauth.disconnect()
    liberar()

    await expect(pedido).rejects.toMatchObject({ codigoTikTok: 'sem_conta' })
    expect(cofre.dados.has(VAULT_KEY_TIKTOK)).toBe(false)
  })

  it('r12-25-tiktok_sem_mudanca_no_cofre_a_renovacao_grava', async () => {
    const { cofre, oauth, liberar } = ambienteTikTok()
    liberar()

    expect(await oauth.getAccessToken()).toBe('acesso-renovado')
    expect(JSON.parse(cofre.dados.get(VAULT_KEY_TIKTOK)!)).toMatchObject({
      accessToken: 'acesso-renovado',
      refreshToken: 'ANTIGO-2',
    })
  })
})
