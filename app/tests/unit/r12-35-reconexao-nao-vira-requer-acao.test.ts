import { describe, expect, it, vi } from 'vitest'
import type { ContaDaRede } from '../../src/shared/ipc'
import { ContaTikTok } from '../../src/main/conta/contaTikTok'
import { ContaYoutube } from '../../src/main/conta/contaYoutube'
import { EntregadorDeTokens } from '../../src/main/conta/entregaDeTokens'
import { chaveDaConta, TokensPorConta } from '../../src/main/conta/tokensPorConta'
import { GoogleOAuth, VAULT_KEY_GOOGLE, type FetchLike } from '../../src/main/oauth/google'
import { TikTokOAuth, VAULT_KEY_TIKTOK, type FetchLikeTikTok } from '../../src/main/oauth/tiktok'
import type { Vault } from '../../src/main/vault/vault'

const AGORA = 1_000_000_000
type Rede = 'youtube' | 'tiktok'

const tokens = (refreshToken: string, accessToken: string, expiresAt: number) =>
  JSON.stringify({
    accessToken,
    refreshToken,
    expiresAt,
    refreshExpiresAt: AGORA + 1e9,
    openId: 'externo-1',
    scope: 'escopo',
  })

/** A renovação do token antigo é sempre recusada; só responde quando o teste liberar. */
function ambiente(rede: Rede, estadoInicial: ContaDaRede['state']) {
  const chave = rede === 'youtube' ? VAULT_KEY_GOOGLE : VAULT_KEY_TIKTOK
  const dados = new Map<string, string>()
  const cofre = {
    get: (c: string) => dados.get(c),
    set: (c: string, valor: string) => void dados.set(c, valor),
    delete: (c: string) => void dados.delete(c),
  }
  cofre.set(chaveDaConta(1, chave), tokens('ANTIGO', 'acesso-antigo', AGORA + 1000))
  const novo = tokens('NOVO', 'acesso-novo', AGORA + 3600_000)

  let liberar!: () => void
  const porta = new Promise<void>((resolve) => (liberar = resolve))
  const fetchGoogle: FetchLike = async () => {
    await porta
    return { ok: false, status: 400, json: async () => ({ error: 'invalid_grant' }) }
  }
  const fetchTikTok: FetchLikeTikTok = async () => {
    await porta
    return { ok: false, status: 401, json: async () => ({}) }
  }
  const comum = { openExternal: vi.fn(), now: () => AGORA }
  const porConta = new TokensPorConta({
    cofre: () => cofre,
    redes: {
      [rede]: {
        chaveDoCofre: chave,
        criar: (vault) =>
          rede === 'youtube'
            ? new GoogleOAuth({
                ...comum,
                clientId: 'x',
                vault: vault as Vault,
                fetch: fetchGoogle,
              })
            : new TikTokOAuth({
                ...comum,
                clientKey: 'x',
                callbackUrl: 'https://callback.invalid',
                vault: vault as Vault,
                fetch: fetchTikTok,
              }),
      },
    },
  })

  const conta: ContaDaRede = {
    id: 1,
    network: rede,
    displayName: 'Conta',
    externalId: 'externo-1',
    state: estadoInicial,
  }
  const definirTokenDaConta = vi.fn().mockResolvedValue(undefined)
  const marcarContaRequerAcao = vi.fn(async () => {
    conta.state = 'requer_acao'
  })
  const motorDaEntrega = {
    listarContas: async () => [{ ...conta }],
    definirTokenDaConta,
    marcarContaRequerAcao,
  }
  const entregador = new EntregadorDeTokens({
    motor: () => motorDaEntrega,
    fontes: { [rede]: porConta },
    registrar: vi.fn(),
    agora: () => AGORA,
  })

  return { dados, chave, novo, conta, porConta, entregador, liberar, cofre, motorDaEntrega }
}

/** Reconecta a conta; `aoMarcarConectada` roda entre o motor marcar `conectada` e a resposta. */
async function reconectar(
  rede: Rede,
  a: ReturnType<typeof ambiente>,
  aoMarcarConectada: () => Promise<unknown>,
) {
  const oauth = {
    connect: async () => a.cofre.set(a.chave, a.novo),
    disconnect: async () => {},
    getAccessToken: async () => 'acesso-novo',
    getOpenId: async () => 'externo-1',
  }
  const motor = () => ({
    listarContas: a.motorDaEntrega.listarContas,
    conectarConta: async () => {
      a.conta.state = 'conectada'
      await aoMarcarConectada()
      return { ...a.conta }
    },
    desconectarConta: async () => {},
  })
  const fetch: FetchLike = async () => ({
    ok: true,
    status: 200,
    json: async () => ({ items: [{ id: 'externo-1', snippet: { title: 'Conta' } }] }),
  })
  const servico =
    rede === 'youtube'
      ? new ContaYoutube({ oauth, fetch, motor, porConta: a.porConta })
      : new ContaTikTok({ oauth, motor, porConta: a.porConta })
  await servico.conectar()
}

async function conferirEntregaDoTokenNovo(a: ReturnType<typeof ambiente>) {
  expect(a.motorDaEntrega.marcarContaRequerAcao).not.toHaveBeenCalled()
  expect(a.conta.state).toBe('conectada')
  expect(a.dados.get(chaveDaConta(1, a.chave))).toBe(a.novo)
  a.motorDaEntrega.definirTokenDaConta.mockClear()
  expect(await a.entregador.ciclo()).toBe(1)
  expect(a.motorDaEntrega.definirTokenDaConta).toHaveBeenCalledWith(
    1,
    'acesso-novo',
    expect.any(String),
  )
}

describe.each(['youtube', 'tiktok'] as const)(
  'R12-35 reconexão do %s não vira requer_acao',
  (rede) => {
    it(`r12-35-${rede}-renovacao_antiga_recusada_depois_de_conectada_e_antes_de_adotar`, async () => {
      const a = ambiente(rede, 'conectada')
      const ciclo = a.entregador.ciclo()
      await reconectar(rede, a, async () => {
        a.liberar()
        await ciclo
      })
      await conferirEntregaDoTokenNovo(a)
    })

    it(`r12-35-${rede}-ciclo_iniciado_na_reconexao_de_conta_requer_acao_usa_o_token_novo`, async () => {
      const a = ambiente(rede, 'requer_acao')
      a.liberar()
      await reconectar(rede, a, () => a.entregador.ciclo())
      await conferirEntregaDoTokenNovo(a)
    })

    it(`r12-35-${rede}-sem_reconexao_invalid_grant_continua_requer_acao`, async () => {
      const a = ambiente(rede, 'conectada')
      a.liberar()
      expect(await a.entregador.ciclo()).toBe(0)
      expect(a.motorDaEntrega.marcarContaRequerAcao).toHaveBeenCalledWith(1)
      expect(a.conta.state).toBe('requer_acao')
    })
  },
)
