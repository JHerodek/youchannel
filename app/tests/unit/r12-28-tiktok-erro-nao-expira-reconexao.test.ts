import { describe, expect, it, vi } from 'vitest'
import { renovacaoPerdida } from '../../src/main/conta/renovacaoPerdida'
import { TikTokOAuth, VAULT_KEY_TIKTOK, type FetchLikeTikTok } from '../../src/main/oauth/tiktok'
import type { Vault } from '../../src/main/vault/vault'

const AGORA = 1_000_000_000

const tokens = (refreshToken: string, accessToken: string, expiresAt: number) =>
  JSON.stringify({
    accessToken,
    refreshToken,
    expiresAt,
    refreshExpiresAt: AGORA + 86400_000,
    openId: 'open-id',
  })

/** A renovação só responde (401 `invalid_grant`) quando o teste liberar. */
function ambiente() {
  const dados = new Map<string, string>()
  const cofre = {
    get: (chave: string) => dados.get(chave),
    set: vi.fn((chave: string, valor: string) => void dados.set(chave, valor)),
    delete: (chave: string) => void dados.delete(chave),
  }
  cofre.set(VAULT_KEY_TIKTOK, tokens('ANTIGO', 'acesso-antigo', AGORA + 1000))
  cofre.set.mockClear()
  let liberar!: () => void
  const porta = new Promise<void>((resolve) => (liberar = resolve))
  const fetch: FetchLikeTikTok = async () => {
    await porta
    return { ok: false, status: 401, json: async () => ({ error: 'invalid_grant' }) }
  }
  const oauth = new TikTokOAuth({
    clientKey: 'k',
    callbackUrl: 'https://oauth.example.workers.dev',
    vault: cofre as unknown as Vault,
    openExternal: vi.fn(),
    fetch,
    now: () => AGORA,
  })
  return { dados, cofre, oauth, liberar }
}

describe('R12-28 erro da renovação do TikTok não expira conta reconectada', () => {
  it('r12-28-reconexao_durante_a_renovacao_que_falha_nao_marca_expirado', async () => {
    const { dados, cofre, oauth, liberar } = ambiente()
    const pedido = oauth.getAccessToken()
    const novo = tokens('NOVO', 'acesso-reconectado', AGORA + 3600_000)
    cofre.set(VAULT_KEY_TIKTOK, novo)
    cofre.set.mockClear()
    liberar()

    expect(await pedido).toBe('acesso-reconectado')
    expect(dados.get(VAULT_KEY_TIKTOK)).toBe(novo)
    expect(cofre.set).not.toHaveBeenCalled()
  })

  it('r12-28-desconexao_durante_a_renovacao_que_falha_sai_como_sem_conta', async () => {
    const { dados, cofre, oauth, liberar } = ambiente()
    const pedido = oauth.getAccessToken()
    await oauth.disconnect()
    liberar()

    const erro = await pedido.catch((e: unknown) => e)
    expect(erro).toMatchObject({ codigoTikTok: 'sem_conta' })
    expect(renovacaoPerdida(erro)).toBe(false)
    expect(dados.has(VAULT_KEY_TIKTOK)).toBe(false)
    expect(cofre.set).not.toHaveBeenCalled()
  })

  it('r12-28-sem_reconexao_invalid_grant_continua_expirado', async () => {
    const { oauth, liberar } = ambiente()
    liberar()

    const erro = await oauth.getAccessToken().catch((e: unknown) => e)
    expect(erro).toMatchObject({ codigoTikTok: 'expirado' })
    expect(renovacaoPerdida(erro)).toBe(true)
  })
})
