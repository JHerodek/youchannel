// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { validaRedeDoPico, type YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

async function abrir(state: string) {
  const item = {
    id: 7,
    sourcePath: 'C:/videos/aula.mp4',
    state,
    durationMs: 2000,
    approvedAt: null,
    scheduledFor: null,
  }
  const lerProximoPico = vi.fn().mockResolvedValue({
    rede: 'youtube',
    fuso: 'America/Sao_Paulo',
    momentoUtc: '2026-12-22T22:00:00Z',
  })
  window.youchannel = {
    listarVideos: vi.fn().mockResolvedValue({ items: [item], total: 1 }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    lerRevisao: vi
      .fn()
      .mockResolvedValue({ item, transcript: null, metadata: [], redesDaRegra: ['youtube'] }),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    lerProximoPico,
  } as unknown as YouChannelApi
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await waitFor(() => expect(lerProximoPico).toHaveBeenCalled())
  return lerProximoPico
}

describe('R12-11: sugestão de horário do item', () => {
  it('r12-11-item-aprovado-manda-o-id-e-mostra-o-rotulo-novo', async () => {
    const lerProximoPico = await abrir('aprovado')

    expect(lerProximoPico).toHaveBeenCalledWith('youtube', 7)
    const sugestao = await screen.findByText(/^Próximo horário sugerido: /)
    expect(sugestao.textContent).toContain('22/12/2026')
  })

  it('r12-11-item-em-revisao-nao-manda-o-id', async () => {
    const lerProximoPico = await abrir('transcrito')

    expect(lerProximoPico).toHaveBeenCalledWith('youtube')
  })

  it('r12-11-canal-ipc-aceita-o-id-do-item-e-recusa-id-invalido', () => {
    expect(validaRedeDoPico(['youtube'])).toEqual({ rede: 'youtube' })
    expect(validaRedeDoPico(['youtube', 7])).toEqual({ rede: 'youtube', itemId: 7 })
    expect(() => validaRedeDoPico(['youtube', -1])).toThrow()
    expect(() => validaRedeDoPico(['youtube', '7'])).toThrow()
    expect(() => validaRedeDoPico(['youtube', 7, 8])).toThrow()
  })

  it('r12-11-cliente-do-motor-envia-item_id', async () => {
    const fetch = vi
      .fn()
      .mockImplementation(
        async () =>
          new Response(JSON.stringify({ rede: 'youtube', fuso: 'UTC', momento_utc: null })),
      )
    const cliente = new EngineHttp({ baseUrl: 'http://127.0.0.1:9', token: 'tok', fetch })

    await cliente.lerProximoPico('youtube', 7)

    expect(fetch.mock.calls[0]?.[0]).toBe(
      'http://127.0.0.1:9/api/v1/peaks/youtube/proximo?item_id=7',
    )
  })
})
