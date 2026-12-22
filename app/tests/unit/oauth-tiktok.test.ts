import { describe, expect, it, vi } from 'vitest'
import {
  TIKTOK_AUTH_URL,
  TIKTOK_SCOPES,
  TikTokOAuth,
  TikTokOAuthError,
  VAULT_KEY_TIKTOK,
  type FetchLikeTikTok,
  type TokensTikTok,
} from '../../src/main/oauth/tiktok'
import type { Vault } from '../../src/main/vault/vault'

/** Cofre em memória com a mesma forma usada pelo OAuth. */
function cofreEmMemoria() {
  const dados = new Map<string, string>()
  return {
    dados,
    get: (chave: string) => dados.get(chave),
    set: (chave: string, valor: string) => void dados.set(chave, valor),
    delete: (chave: string) => void dados.delete(chave),
  }
}

const CALLBACK = 'https://oauth.example.workers.dev'
const AGORA = 1_000_000_000

function tokens(parcial: Partial<TokensTikTok> = {}): TokensTikTok {
  return {
    accessToken: 'acesso-antigo',
    refreshToken: 'renovacao-1',
    expiresAt: AGORA + 2 * 3600_000,
    refreshExpiresAt: AGORA + 180 * 86400_000,
    openId: 'open-id-teste',
    ...parcial,
  }
}

function respostaJson(corpo: unknown, ok = true) {
  return { ok, status: ok ? 200 : 502, json: async () => corpo }
}

describe('OAuth do TikTok pelo callback (RF-07, RN-15)', () => {
  it('rf07_tiktok_autoriza_com_escopos_e_guarda_o_par_de_tokens_no_cofre', async () => {
    const cofre = cofreEmMemoria()
    let urlAutorizacao = ''
    const oauth = new TikTokOAuth({
      clientKey: 'chave-teste',
      callbackUrl: CALLBACK,
      vault: cofre as unknown as Vault,
      pausaFinalMs: 0,
      now: () => AGORA,
      fetch: vi.fn() as unknown as FetchLikeTikTok,
      openExternal: async (url) => {
        urlAutorizacao = url
        const state = new URL(url).searchParams.get('state') ?? ''
        const porta = state.split('.').pop()
        const destino = new URL(`http://127.0.0.1:${porta}/callback`)
        destino.search = new URLSearchParams({
          state,
          provedor: 'tiktok',
          access_token: 'acesso-novo',
          refresh_token: 'renovacao-novo',
          expires_in: '7200',
          refresh_expires_in: '15552000',
          open_id: 'open-id-teste',
        }).toString()
        void fetch(destino, { redirect: 'manual' }).catch(() => undefined)
      },
    })

    expect(await oauth.connect()).toEqual({ connected: true })
    const url = new URL(urlAutorizacao)
    expect(urlAutorizacao.startsWith(TIKTOK_AUTH_URL)).toBe(true)
    expect(url.searchParams.get('client_key')).toBe('chave-teste')
    expect(url.searchParams.get('scope')).toBe(TIKTOK_SCOPES.join(','))
    expect(url.searchParams.get('response_type')).toBe('code')
    expect(url.searchParams.get('redirect_uri')).toBe(`${CALLBACK}/callback/tiktok`)
    expect(TIKTOK_SCOPES).toEqual(['user.info.basic', 'video.publish'])
    const guardado = JSON.parse(cofre.dados.get(VAULT_KEY_TIKTOK) ?? '{}') as TokensTikTok
    expect(guardado.accessToken).toBe('acesso-novo')
    expect(guardado.refreshToken).toBe('renovacao-novo')
    expect(guardado.openId).toBe('open-id-teste')
  })

  it('rf07_tiktok_nao_renova_token_que_ainda_esta_longe_do_vencimento', async () => {
    const cofre = cofreEmMemoria()
    cofre.set(VAULT_KEY_TIKTOK, JSON.stringify(tokens()))
    const fetch = vi.fn()
    const oauth = new TikTokOAuth({
      clientKey: 'k',
      callbackUrl: CALLBACK,
      vault: cofre as unknown as Vault,
      openExternal: vi.fn(),
      fetch: fetch as unknown as FetchLikeTikTok,
      now: () => AGORA,
    })

    expect(await oauth.getAccessToken()).toBe('acesso-antigo')
    expect(fetch).not.toHaveBeenCalled()
  })

  it('rf07_tiktok_renova_perto_do_vencimento_e_guarda_o_refresh_token_rotacionado', async () => {
    const cofre = cofreEmMemoria()
    cofre.set(VAULT_KEY_TIKTOK, JSON.stringify(tokens({ expiresAt: AGORA + 60_000 })))
    const fetch = vi.fn().mockResolvedValue(
      respostaJson({
        access_token: 'acesso-renovado',
        refresh_token: 'renovacao-2',
        expires_in: 7200,
        refresh_expires_in: 15552000,
        open_id: 'open-id-teste',
      }),
    )
    const oauth = new TikTokOAuth({
      clientKey: 'k',
      callbackUrl: CALLBACK,
      vault: cofre as unknown as Vault,
      openExternal: vi.fn(),
      fetch: fetch as unknown as FetchLikeTikTok,
      now: () => AGORA,
    })

    expect(await oauth.getAccessToken()).toBe('acesso-renovado')
    expect(fetch).toHaveBeenCalledWith(
      `${CALLBACK}/refresh/tiktok`,
      expect.objectContaining({ method: 'POST' }),
    )
    const corpo = (fetch.mock.calls[0]?.[1] as { body: string }).body
    expect(new URLSearchParams(corpo).get('refresh_token')).toBe('renovacao-1')
    // O refresh token antigo deixa de valer: o cofre precisa guardar o novo.
    const guardado = JSON.parse(cofre.dados.get(VAULT_KEY_TIKTOK) ?? '{}') as TokensTikTok
    expect(guardado.refreshToken).toBe('renovacao-2')
  })

  it('rf07_tiktok_renovacoes_concorrentes_usam_uma_chamada_so', async () => {
    const cofre = cofreEmMemoria()
    cofre.set(VAULT_KEY_TIKTOK, JSON.stringify(tokens({ expiresAt: AGORA + 1000 })))
    const fetch = vi.fn().mockResolvedValue(
      respostaJson({
        access_token: 'a2',
        refresh_token: 'r2',
        expires_in: 7200,
        refresh_expires_in: 1,
      }),
    )
    const oauth = new TikTokOAuth({
      clientKey: 'k',
      callbackUrl: CALLBACK,
      vault: cofre as unknown as Vault,
      openExternal: vi.fn(),
      fetch: fetch as unknown as FetchLikeTikTok,
      now: () => AGORA,
    })

    const [a, b] = await Promise.all([oauth.getAccessToken(), oauth.getAccessToken()])
    expect(a).toBe('a2')
    expect(b).toBe('a2')
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('rf07_tiktok_refresh_token_vencido_pede_nova_conexao_sem_chamar_a_rede', async () => {
    const cofre = cofreEmMemoria()
    cofre.set(
      VAULT_KEY_TIKTOK,
      JSON.stringify(tokens({ expiresAt: AGORA - 1, refreshExpiresAt: AGORA - 1 })),
    )
    const fetch = vi.fn()
    const oauth = new TikTokOAuth({
      clientKey: 'k',
      callbackUrl: CALLBACK,
      vault: cofre as unknown as Vault,
      openExternal: vi.fn(),
      fetch: fetch as unknown as FetchLikeTikTok,
      now: () => AGORA,
    })

    await expect(oauth.getAccessToken()).rejects.toMatchObject({ codigoTikTok: 'expirado' })
    expect(fetch).not.toHaveBeenCalled()
  })

  it('rf07_tiktok_falha_na_renovacao_vira_troca_falhou_sem_detalhe_da_rede', async () => {
    const cofre = cofreEmMemoria()
    cofre.set(VAULT_KEY_TIKTOK, JSON.stringify(tokens({ expiresAt: AGORA + 1000 })))
    const oauth = new TikTokOAuth({
      clientKey: 'k',
      callbackUrl: CALLBACK,
      vault: cofre as unknown as Vault,
      openExternal: vi.fn(),
      fetch: vi.fn().mockResolvedValue(respostaJson({ error: 'invalid_grant' }, false)),
      now: () => AGORA,
    })

    const erro = await oauth.getAccessToken().catch((e: unknown) => e)
    expect(erro).toBeInstanceOf(TikTokOAuthError)
    expect(JSON.stringify(erro)).not.toContain('invalid_grant')
    expect((erro as TikTokOAuthError).codigoTikTok).toBe('troca_falhou')
  })

  it('rf07_tiktok_sem_conta_nao_entrega_token_nem_open_id', async () => {
    const oauth = new TikTokOAuth({
      clientKey: 'k',
      callbackUrl: CALLBACK,
      vault: cofreEmMemoria() as unknown as Vault,
      openExternal: vi.fn(),
      fetch: vi.fn() as unknown as FetchLikeTikTok,
      now: () => AGORA,
    })

    expect(oauth.status()).toEqual({ connected: false })
    await expect(oauth.getAccessToken()).rejects.toMatchObject({ codigoTikTok: 'sem_conta' })
    await expect(oauth.getOpenId()).rejects.toMatchObject({ codigoTikTok: 'sem_conta' })
  })

  it('rf07_tiktok_desconectar_apaga_os_tokens_do_cofre', async () => {
    const cofre = cofreEmMemoria()
    cofre.set(VAULT_KEY_TIKTOK, JSON.stringify(tokens()))
    const oauth = new TikTokOAuth({
      clientKey: 'k',
      callbackUrl: CALLBACK,
      vault: cofre as unknown as Vault,
      openExternal: vi.fn(),
      fetch: vi.fn() as unknown as FetchLikeTikTok,
      now: () => AGORA,
    })

    expect(oauth.status()).toEqual({ connected: true })
    await oauth.disconnect()
    expect(cofre.dados.has(VAULT_KEY_TIKTOK)).toBe(false)
    expect(oauth.status()).toEqual({ connected: false })
  })
})
