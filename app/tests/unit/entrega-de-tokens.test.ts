import { describe, expect, it, vi } from 'vitest'
import { ContaYoutube } from '../../src/main/conta/contaYoutube'
import { ContaInstagram } from '../../src/main/conta/contaInstagram'
import { ContaTikTok } from '../../src/main/conta/contaTikTok'
import {
  EntregadorDeTokens,
  VALIDADE_DO_TOKEN_MS,
  type MotorDaEntrega,
} from '../../src/main/conta/entregaDeTokens'

const AGORA = Date.UTC(2026, 11, 21, 12, 0, 0)

function motorFalso(): MotorDaEntrega & { definirTokenDaConta: ReturnType<typeof vi.fn> } {
  return {
    listarContas: vi.fn().mockResolvedValue([
      { id: 1, network: 'youtube', displayName: 'Canal', externalId: 'UC1', state: 'conectada' },
      { id: 2, network: 'tiktok', displayName: 'TT', externalId: 'o1', state: 'desconectada' },
      { id: 3, network: 'instagram', displayName: 'IG', externalId: 'i1', state: 'conectada' },
    ]),
    definirTokenDaConta: vi.fn().mockResolvedValue(undefined),
  }
}

describe('Entrega de tokens ao motor (FC1-T01, RN-08)', () => {
  it('fc1_t01_empurra_o_token_das_contas_conectadas_com_validade', async () => {
    const motor = motorFalso()
    const registrar = vi.fn()
    const entregador = new EntregadorDeTokens({
      motor: () => motor,
      fontes: {
        youtube: { getAccessToken: async () => 'tok-yt' },
        tiktok: { getAccessToken: async () => 'tok-tt' },
        instagram: {
          getAccessToken: async () => {
            throw new Error('expirou')
          },
        },
      },
      registrar,
      agora: () => AGORA,
    })

    expect(await entregador.ciclo()).toBe(1)
    expect(motor.definirTokenDaConta).toHaveBeenCalledTimes(1)
    expect(motor.definirTokenDaConta).toHaveBeenCalledWith(
      1,
      'tok-yt',
      new Date(AGORA + VALIDADE_DO_TOKEN_MS).toISOString(),
    )
    expect(registrar).toHaveBeenCalledWith(expect.stringContaining('instagram'))
    expect(registrar).not.toHaveBeenCalledWith(expect.stringContaining('tok-'))
  })

  it('fc1_t01_contas_entregam_o_token_do_oauth', async () => {
    const oauth = {
      connect: vi.fn(),
      disconnect: vi.fn(),
      getAccessToken: async () => 'tok',
      getOpenId: async () => 'o',
    }
    const motor = () => ({}) as never
    const fetch = vi.fn() as never
    expect(await new ContaYoutube({ oauth, fetch, motor }).getAccessToken()).toBe('tok')
    expect(await new ContaInstagram({ oauth, fetch, motor }).getAccessToken()).toBe('tok')
    expect(await new ContaTikTok({ oauth, motor }).getAccessToken()).toBe('tok')
  })

  it('fc1_t01_ciclo_nao_reentra_e_o_timer_repete_ate_parar', async () => {
    vi.useFakeTimers()
    const motor = motorFalso()
    const entregador = new EntregadorDeTokens({
      motor: () => motor,
      fontes: { youtube: { getAccessToken: async () => 'tok' } },
      registrar: vi.fn(),
      intervaloMs: 1000,
    })
    entregador.iniciar()
    entregador.iniciar()
    await vi.advanceTimersByTimeAsync(2500)
    entregador.parar()
    entregador.parar()
    const chamadas = motor.definirTokenDaConta.mock.calls.length
    await vi.advanceTimersByTimeAsync(5000)
    expect(chamadas).toBeGreaterThanOrEqual(3)
    expect(motor.definirTokenDaConta.mock.calls.length).toBe(chamadas)
    vi.useRealTimers()
  })
})
