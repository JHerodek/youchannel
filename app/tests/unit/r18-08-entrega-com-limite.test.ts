// R18-08 (D4): uma renovação travada não segura a entrega das outras contas.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { EntregadorDeTokens } from '../../src/main/conta/entregaDeTokens'

function cenario(renovar: () => Promise<string>) {
  const motor = {
    listarContas: vi.fn().mockResolvedValue([
      { id: 1, network: 'youtube', displayName: 'a', externalId: 'a', state: 'conectada' },
      { id: 2, network: 'instagram', displayName: 'b', externalId: 'b', state: 'conectada' },
    ]),
    definirTokenDaConta: vi.fn().mockResolvedValue(undefined),
    marcarContaRequerAcao: vi.fn().mockResolvedValue(undefined),
  }
  const travada = vi.fn(renovar)
  const registrar = vi.fn()
  const entregador = new EntregadorDeTokens({
    motor: () => motor,
    fontes: {
      youtube: { getAccessToken: travada },
      instagram: { getAccessToken: async () => 'tok-ig' },
    },
    registrar,
  })
  return { motor, travada, registrar, entregador }
}

describe('R18-08: limite de tempo por conta na entrega', () => {
  beforeEach(() => void vi.useFakeTimers())
  afterEach(() => void vi.useRealTimers())

  it('r18_08_renovacao_travada_nao_bloqueia_as_outras_contas', async () => {
    const s = cenario(() => new Promise<string>(() => undefined))

    const ciclo = s.entregador.ciclo()
    await vi.advanceTimersByTimeAsync(60_000)

    expect(s.motor.definirTokenDaConta).toHaveBeenCalledWith(2, 'tok-ig', expect.any(String))
    await expect(ciclo).resolves.toBe(1)
    expect(s.motor.marcarContaRequerAcao).not.toHaveBeenCalled()
    expect(s.registrar).toHaveBeenCalledWith(expect.stringContaining('youtube'))
    // A validade conta a partir da entrega, não do começo do ciclo que ficou esperando.
    const expiraEm = s.motor.definirTokenDaConta.mock.calls[0][2] as string
    expect(Date.parse(expiraEm)).toBeGreaterThan(Date.now() - 60_000 + 50_000)
  })

  it('r18_08_proximo_ciclo_nao_abre_outra_renovacao_enquanto_a_travada_nao_termina', async () => {
    let soltar: (token: string) => void = () => undefined
    const s = cenario(() => new Promise<string>((resolve) => (soltar = resolve)))

    const primeiro = s.entregador.ciclo()
    await vi.advanceTimersByTimeAsync(60_000)
    await primeiro
    const segundo = s.entregador.ciclo()
    await vi.advanceTimersByTimeAsync(0)
    soltar('tok-yt')
    await segundo

    expect(s.travada).toHaveBeenCalledTimes(1)
    expect(s.motor.definirTokenDaConta).toHaveBeenCalledWith(1, 'tok-yt', expect.any(String))

    // Terminada a anterior, o ciclo seguinte renova de novo.
    const terceiro = s.entregador.ciclo()
    await vi.advanceTimersByTimeAsync(0)
    soltar('tok-yt-2')
    await terceiro
    expect(s.travada).toHaveBeenCalledTimes(2)
  })
})
