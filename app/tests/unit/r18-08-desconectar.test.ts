// R18-08 (BH-07): o motor desconecta primeiro; o token só sai do cofre depois do sucesso.
import { describe, expect, it, vi } from 'vitest'
import { ContaInstagram } from '../../src/main/conta/contaInstagram'
import { ContaTikTok } from '../../src/main/conta/contaTikTok'
import { ContaYoutube } from '../../src/main/conta/contaYoutube'
import { chaveDaConta, TokensPorConta } from '../../src/main/conta/tokensPorConta'

const fetch = vi.fn() as never

function cenario(network: 'youtube' | 'instagram' | 'tiktok') {
  const chave = chaveDaConta(5, `oauth.${network}`)
  const dados = new Map([[chave, 'TOKEN']])
  const cofre = {
    get: (c: string) => dados.get(c),
    set: (c: string, v: string) => void dados.set(c, v),
    delete: (c: string) => void dados.delete(c),
  }
  const porConta = new TokensPorConta({
    cofre: () => cofre,
    redes: {
      [network]: {
        chaveDoCofre: `oauth.${network}`,
        criar: (daConta) => ({
          getAccessToken: async () => 'tok',
          disconnect: async () => void daConta?.delete(`oauth.${network}`),
        }),
      },
    },
  })
  const motor = {
    listarContas: vi.fn().mockResolvedValue([{ id: 5, network, state: 'conectada' }]),
    conectarConta: vi.fn(),
    desconectarConta: vi.fn(),
  }
  const oauth = {
    connect: vi.fn(),
    disconnect: vi.fn(),
    getAccessToken: vi.fn(),
    getOpenId: vi.fn(),
  }
  const deps = { oauth, fetch, motor: () => motor, porConta }
  const contas = {
    youtube: () => new ContaYoutube(deps),
    instagram: () => new ContaInstagram(deps),
    tiktok: () => new ContaTikTok(deps),
  }
  return { conta: contas[network](), motor, dados, chave }
}

describe.each(['youtube', 'instagram', 'tiktok'] as const)('R18-08: desconectar %s', (rede) => {
  it('r18_08_motor_falhou_mantem_o_token_no_cofre_e_propaga_o_erro', async () => {
    const s = cenario(rede)
    s.motor.desconectarConta.mockRejectedValue(new Error('motor fora do ar'))

    await expect(s.conta.desconectar(5)).rejects.toThrow('motor fora do ar')

    expect(s.dados.get(s.chave)).toBe('TOKEN')
  })

  it('r18_08_motor_desconectou_apaga_o_token', async () => {
    const s = cenario(rede)
    s.motor.desconectarConta.mockResolvedValue(undefined)

    await s.conta.desconectar(5)

    expect(s.dados.has(s.chave)).toBe(false)
  })
})
