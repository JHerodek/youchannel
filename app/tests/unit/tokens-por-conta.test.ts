import { describe, expect, it, vi } from 'vitest'
import { ContaYoutube } from '../../src/main/conta/contaYoutube'
import { ContaInstagram } from '../../src/main/conta/contaInstagram'
import { ContaTikTok } from '../../src/main/conta/contaTikTok'
import { EntregadorDeTokens, type MotorDaEntrega } from '../../src/main/conta/entregaDeTokens'
import {
  TokensPorConta,
  chaveDaConta,
  type OAuthDeToken,
} from '../../src/main/conta/tokensPorConta'
import type { VaultLike } from '../../src/main/vault/vault'
import type { ContaDaRede } from '../../src/shared/ipc'

const CHAVE = 'oauth.google'

function cofreEmMemoria(): VaultLike & { dados: Map<string, string> } {
  const dados = new Map<string, string>()
  return {
    dados,
    get: (chave) => dados.get(chave),
    set: (chave, valor) => void dados.set(chave, valor),
    delete: (chave) => void dados.delete(chave),
  }
}

const conta = (id: number, network: ContaDaRede['network'] = 'youtube'): ContaDaRede => ({
  id,
  network,
  displayName: `Conta ${id}`,
  externalId: `ext-${id}`,
  state: 'conectada',
})

function tokensComCofre(cofre: VaultLike): TokensPorConta {
  return new TokensPorConta({
    cofre: () => cofre,
    redes: {
      youtube: {
        chaveDoCofre: CHAVE,
        // O "OAuth" devolve o que estiver no cofre dado: se o cofre vazar, o token vaza.
        criar: (vault): OAuthDeToken => ({
          getAccessToken: async () => vault?.get(CHAVE) ?? 'sem-token',
          disconnect: async () => vault?.delete(CHAVE),
        }),
      },
    },
  })
}

describe('Token por conta no app (FC2-T10, R2-B2, RN-08)', () => {
  it('fc2_t10_cada_conta_da_mesma_rede_entrega_o_seu_token', async () => {
    const cofre = cofreEmMemoria()
    const tokens = tokensComCofre(cofre)
    cofre.set(CHAVE, 'tok-a')
    tokens.adotar(conta(1))
    cofre.set(CHAVE, 'tok-b') // segunda conta conectada depois, mesma rede
    tokens.adotar(conta(2))

    expect(await tokens.getAccessToken(conta(1))).toBe('tok-a')
    expect(await tokens.getAccessToken(conta(2))).toBe('tok-b')
    expect(cofre.get(CHAVE)).toBeUndefined()
    expect(cofre.get(chaveDaConta(1, CHAVE))).toBe('tok-a')
  })

  it('fc2_t10_desconectar_uma_conta_nao_apaga_o_token_da_outra', async () => {
    const cofre = cofreEmMemoria()
    const tokens = tokensComCofre(cofre)
    cofre.set(CHAVE, 'tok-a')
    tokens.adotar(conta(1))
    cofre.set(CHAVE, 'tok-b')
    tokens.adotar(conta(2))

    await tokens.desconectar(conta(1))
    expect(await tokens.getAccessToken(conta(1))).toBe('sem-token')
    expect(await tokens.getAccessToken(conta(2))).toBe('tok-b')
  })

  it('fc2_t10_a_entrega_ao_motor_usa_o_token_de_cada_conta', async () => {
    const cofre = cofreEmMemoria()
    const tokens = tokensComCofre(cofre)
    cofre.set(CHAVE, 'tok-a')
    tokens.adotar(conta(1))
    cofre.set(CHAVE, 'tok-b')
    tokens.adotar(conta(2))
    const motor: MotorDaEntrega & { definirTokenDaConta: ReturnType<typeof vi.fn> } = {
      listarContas: vi.fn().mockResolvedValue([conta(1), conta(2)]),
      definirTokenDaConta: vi.fn().mockResolvedValue(undefined),
    }

    await new EntregadorDeTokens({
      motor: () => motor,
      fontes: { youtube: tokens },
      registrar: vi.fn(),
      agora: () => 0,
    }).ciclo()

    const entregues = motor.definirTokenDaConta.mock.calls.map((c) => [c[0], c[1]])
    expect(entregues).toEqual([
      [1, 'tok-a'],
      [2, 'tok-b'],
    ])
  })

  it('fc2_t10_manter_a_chave_da_rede_para_o_google_da_agenda', () => {
    const cofre = cofreEmMemoria()
    const tokens = new TokensPorConta({
      cofre: () => cofre,
      redes: {
        youtube: {
          chaveDoCofre: CHAVE,
          manterChaveDaRede: true,
          criar: () => ({ getAccessToken: async () => '', disconnect: async () => {} }),
        },
      },
    })
    cofre.set(CHAVE, 'tok')
    tokens.adotar(conta(1))
    expect(cofre.get(CHAVE)).toBe('tok')
    expect(cofre.get(chaveDaConta(1, CHAVE))).toBe('tok')
  })

  it('fc2_t10_sem_cofre_no_modo_de_teste_adotar_nao_faz_nada', () => {
    const tokens = new TokensPorConta({ cofre: () => undefined, redes: {} })
    expect(() => tokens.adotar(conta(1))).not.toThrow()
  })

  it('fc2_t10_conectar_e_desconectar_usam_os_tokens_da_conta', async () => {
    const porConta = { adotar: vi.fn(), desconectar: vi.fn().mockResolvedValue(undefined) }
    const oauth = {
      connect: vi.fn().mockResolvedValue(undefined),
      disconnect: vi.fn(),
      getAccessToken: async () => 'tok',
      getOpenId: async () => 'o',
    }
    const fetch = (async () => ({
      ok: true,
      status: 200,
      json: async () => ({ id: 'x', name: 'n', items: [{ id: 'x', snippet: { title: 'n' } }] }),
    })) as never
    for (const rede of ['youtube', 'instagram', 'tiktok'] as const) {
      const registrada = conta(9, rede)
      const motor = () =>
        ({
          conectarConta: vi.fn().mockResolvedValue(registrada),
          listarContas: vi.fn().mockResolvedValue([registrada]),
          desconectarConta: vi.fn().mockResolvedValue(undefined),
        }) as never
      const deps = { oauth, fetch, motor, porConta: porConta as never }
      const servico =
        rede === 'youtube'
          ? new ContaYoutube(deps)
          : rede === 'instagram'
            ? new ContaInstagram(deps)
            : new ContaTikTok({ oauth, motor, porConta: porConta as never })
      expect(await servico.conectar()).toEqual(registrada)
      await servico.desconectar(9)
    }
    expect(porConta.adotar).toHaveBeenCalledTimes(3)
    expect(porConta.desconectar).toHaveBeenCalledTimes(3)
    expect(oauth.disconnect).not.toHaveBeenCalled()
  })
})
