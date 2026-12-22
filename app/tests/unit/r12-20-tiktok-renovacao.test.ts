import { describe, expect, it, vi } from 'vitest'
import { renovacaoPerdida } from '../../src/main/conta/renovacaoPerdida'
import { TikTokOAuth, VAULT_KEY_TIKTOK, type FetchLikeTikTok } from '../../src/main/oauth/tiktok'
import type { Vault } from '../../src/main/vault/vault'

const AGORA = 1_000_000_000

function oauthCom(fetch: FetchLikeTikTok) {
  const dados = new Map<string, string>([
    [
      VAULT_KEY_TIKTOK,
      JSON.stringify({
        accessToken: 'acesso',
        refreshToken: 'renovacao',
        expiresAt: AGORA + 1000,
        refreshExpiresAt: AGORA + 86400_000,
        openId: 'open-id-teste',
      }),
    ],
  ])
  const vault = {
    get: (chave: string) => dados.get(chave),
    set: (chave: string, valor: string) => void dados.set(chave, valor),
    delete: (chave: string) => void dados.delete(chave),
  }
  return new TikTokOAuth({
    clientKey: 'k',
    callbackUrl: 'https://oauth.example.workers.dev',
    vault: vault as unknown as Vault,
    openExternal: vi.fn(),
    fetch,
    now: () => AGORA,
  })
}

function falha(status: number): FetchLikeTikTok {
  return async () => ({
    ok: false,
    status,
    json: async () => {
      throw new SyntaxError('não é JSON')
    },
  })
}

const erroDe = (oauth: TikTokOAuth) => oauth.getAccessToken().catch((e: unknown) => e)

describe('R12-20 renovação do TikTok: só invalid_grant expira a conta', () => {
  it.each([400, 429, 500, 502, 503])(
    'r12-20-falha_%i_na_renovacao_e_retentavel',
    async (status) => {
      const erro = await erroDe(oauthCom(falha(status)))
      expect(erro).toMatchObject({ codigoTikTok: 'troca_falhou' })
      expect(renovacaoPerdida(erro)).toBe(false)
    },
  )

  it('r12-20-falha_de_rede_na_renovacao_nao_perde_a_conta', async () => {
    const erro = await erroDe(oauthCom(async () => Promise.reject(new TypeError('fetch failed'))))
    expect(renovacaoPerdida(erro)).toBe(false)
  })

  it('r12-20-resposta_inesperada_na_renovacao_e_retentavel', async () => {
    const erro = await erroDe(
      oauthCom(async () => ({ ok: true, status: 200, json: async () => ({ outro: 1 }) })),
    )
    expect(erro).toMatchObject({ codigoTikTok: 'troca_falhou' })
    expect(renovacaoPerdida(erro)).toBe(false)
  })

  it('r12-20-invalid_grant_401_do_callback_vira_expirado', async () => {
    const erro = await erroDe(oauthCom(falha(401)))
    expect(erro).toMatchObject({ codigoTikTok: 'expirado' })
    expect(renovacaoPerdida(erro)).toBe(true)
  })
})
