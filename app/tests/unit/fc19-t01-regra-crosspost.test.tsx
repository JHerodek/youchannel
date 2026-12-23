// @vitest-environment jsdom
// R19-V1 (RF-12, RN-10): a regra de cross-posting é escolhida em Configurações e chega ao motor.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { type IpcMainLike, registerCrosspostHandlers } from '../../src/main/ipc'
import { IPC_CHANNELS, validaRegraDeCrosspost, type YouChannelApi } from '../../src/shared/ipc'
import { RegraDeCrosspostPanel } from '../../src/renderer/src/features/settings/RegraDeCrosspostPanel'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const padrao = { redes: ['youtube'], intervaloMinutos: 0 }

function instalar(overrides: Partial<YouChannelApi> = {}) {
  const api = {
    lerRegraCrosspost: vi.fn().mockResolvedValue(padrao),
    gravarRegraCrosspost: vi.fn((regra: unknown) => Promise.resolve(regra)),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

describe('RF-12: regra de cross-posting no app', () => {
  it('rf12_salva_as_redes_na_ordem_marcada_com_o_intervalo', async () => {
    const api = instalar()
    render(<RegraDeCrosspostPanel />)
    fireEvent.click(await screen.findByRole('checkbox', { name: 'TikTok' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Instagram' }))
    fireEvent.change(screen.getByLabelText('Intervalo entre redes (minutos)'), {
      target: { value: '120' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar regra' }))

    await waitFor(() =>
      expect(api.gravarRegraCrosspost).toHaveBeenCalledWith({
        redes: ['youtube', 'tiktok', 'instagram'],
        intervaloMinutos: 120,
      }),
    )
    expect(await screen.findByText('Regra de cross-posting salva.')).toBeTruthy()
  })

  it('rf12_sem_rede_ou_com_intervalo_negativo_nao_salva', async () => {
    instalar()
    render(<RegraDeCrosspostPanel />)
    const youtube = await screen.findByRole('checkbox', { name: 'YouTube' })
    const salvar = screen.getByRole('button', { name: 'Salvar regra' })

    fireEvent.click(youtube)
    expect(salvar.hasAttribute('disabled')).toBe(true)
    fireEvent.click(youtube)
    fireEvent.change(screen.getByLabelText('Intervalo entre redes (minutos)'), {
      target: { value: '-1' },
    })
    expect(salvar.hasAttribute('disabled')).toBe(true)
  })

  it('rf12_erro_ao_salvar_aparece_na_tela', async () => {
    instalar({ gravarRegraCrosspost: vi.fn().mockRejectedValue(new Error('422')) })
    render(<RegraDeCrosspostPanel />)
    fireEvent.click(await screen.findByRole('button', { name: 'Salvar regra' }))
    expect((await screen.findByRole('alert')).textContent).toContain('salvar')
  })

  it('rf12_o_main_valida_a_regra_antes_de_chegar_ao_motor', async () => {
    const canais = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
    const ipc: IpcMainLike = { handle: (canal, fn) => void canais.set(canal, fn) }
    const alvo = { ler: vi.fn(), gravar: vi.fn() }
    registerCrosspostHandlers(ipc, alvo)
    const gravar = canais.get(IPC_CHANNELS.gravarRegraCrosspost)

    for (const invalida of [
      { redes: [], intervaloMinutos: 0 },
      { redes: ['facebook'], intervaloMinutos: 0 },
      { redes: ['youtube', 'youtube'], intervaloMinutos: 0 },
      { redes: ['youtube'], intervaloMinutos: -1 },
      { redes: ['youtube'], intervaloMinutos: 1.5 },
    ]) {
      expect(() => gravar?.({}, invalida)).toThrow()
    }
    expect(alvo.gravar).not.toHaveBeenCalled()
    expect(() => validaRegraDeCrosspost([])).toThrow()
    gravar?.({}, { redes: ['tiktok'], intervaloMinutos: 5 })
    expect(alvo.gravar).toHaveBeenCalledWith({ redes: ['tiktok'], intervaloMinutos: 5 })
  })

  it('rf12_o_cliente_do_motor_le_e_grava_pela_rota', async () => {
    const fetchImpl = vi.fn<typeof fetch>(() =>
      Promise.resolve(
        new Response(JSON.stringify({ networks: ['instagram'], interval_minutes: 30 })),
      ),
    )
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:1', token: 't', fetch: fetchImpl })
    const regra = { redes: ['instagram'], intervaloMinutos: 30 }

    expect(await motor.gravarRegraCrosspost(regra)).toEqual(regra)
    expect(await motor.lerRegraCrosspost()).toEqual(regra)

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      'http://127.0.0.1:1/api/v1/regras-cross-posting',
      expect.objectContaining({
        method: 'PUT',
        body: JSON.stringify({ networks: ['instagram'], interval_minutes: 30 }),
      }),
    )
  })
})
