// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ListaDeMetricas, YouChannelApi } from '../../src/shared/ipc'
import { MetricsPage } from '../../src/renderer/src/features/metrics/MetricsPage'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

function instalar(lista: ListaDeMetricas, overrides: Partial<YouChannelApi> = {}) {
  const api = {
    listarMetricas: vi.fn().mockResolvedValue(lista),
    coletarMetricas: vi.fn().mockResolvedValue({ jobId: 7 }),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

describe('rf26_painel: tela de métricas', () => {
  it('mostra as métricas do último resultado coletado', async () => {
    instalar({
      ultimaColeta: '2026-12-15T12:00:00Z',
      items: [
        {
          publicacaoId: 1,
          videoId: 'vid1',
          titulo: 'Meu corte',
          inicio: '2026-11-15',
          fim: '2026-12-14',
          coletadoEm: '2026-12-15T12:00:00Z',
          valores: { views: 120, likes: 9 },
        },
      ],
    })
    render(<MetricsPage />)
    expect(await screen.findByText('Meu corte')).toBeTruthy()
    expect(screen.getByText('Visualizações')).toBeTruthy()
    expect(screen.getByText('120')).toBeTruthy()
  })

  it('mostra o estado vazio quando não há publicações com métricas', async () => {
    instalar({ ultimaColeta: null, items: [] })
    render(<MetricsPage />)
    expect(await screen.findByText(TEXTOS.metricas.vazio)).toBeTruthy()
    expect(screen.getByText(TEXTOS.metricas.semColeta)).toBeTruthy()
  })

  it('enfileira a coleta ao clicar em Atualizar métricas', async () => {
    const api = instalar({ ultimaColeta: null, items: [] })
    render(<MetricsPage />)
    fireEvent.click(await screen.findByRole('button', { name: TEXTOS.metricas.atualizar }))
    await waitFor(() => expect(api.coletarMetricas).toHaveBeenCalledTimes(1))
    expect(await screen.findByText(TEXTOS.metricas.coletaEnfileirada)).toBeTruthy()
  })

  it('mostra erro quando a lista não carrega', async () => {
    instalar(
      { ultimaColeta: null, items: [] },
      { listarMetricas: vi.fn().mockRejectedValue(new Error('motor fora')) },
    )
    render(<MetricsPage />)
    expect(await screen.findByText(TEXTOS.metricas.erroLista)).toBeTruthy()
  })
})
