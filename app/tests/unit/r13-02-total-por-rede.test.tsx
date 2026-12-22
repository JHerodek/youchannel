// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ListaDeMetricas, YouChannelApi } from '../../src/shared/ipc'
import { EngineHttp } from '../../src/main/engine/http'
import { MetricsPage } from '../../src/renderer/src/features/metrics/MetricsPage'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

function publicacao(id: number, views: number) {
  return {
    publicacaoId: id,
    videoId: `vid${id}`,
    titulo: `Corte ${id}`,
    inicio: '2026-11-15',
    fim: '2026-12-14',
    coletadoEm: '2026-12-15T12:00:00Z',
    valores: { views },
  }
}

function instalar(lista: ListaDeMetricas): void {
  window.youchannel = {
    listarMetricas: vi.fn().mockResolvedValue(lista),
  } as unknown as YouChannelApi
}

describe('r13_02 rf26: total por rede na tela de métricas', () => {
  it('mostra as visualizações e o engajamento somados da rede, com o nome dela', async () => {
    instalar({
      ultimaColeta: '2026-12-15T12:00:00Z',
      items: [publicacao(1, 120), publicacao(2, 30)],
      totais: [{ rede: 'youtube', visualizacoes: 150, engajamento: 15 }],
    })
    render(<MetricsPage />)

    const total = await screen.findByRole('group', { name: 'Total no YouTube' })
    expect(within(total).getByText('150')).toBeTruthy()
    expect(within(total).getByText('15')).toBeTruthy()
    expect(within(total).getByText('Visualizações')).toBeTruthy()
    expect(within(total).getByText('Engajamento')).toBeTruthy()
  })

  it('mostra sem dados quando a rede não tem número para somar', async () => {
    instalar({
      ultimaColeta: '2026-12-15T12:00:00Z',
      items: [publicacao(1, 120)],
      totais: [{ rede: 'youtube', visualizacoes: null, engajamento: null }],
    })
    render(<MetricsPage />)

    const total = await screen.findByRole('group', { name: 'Total no YouTube' })
    expect(within(total).getAllByText(TEXTOS.metricas.semDados)).toHaveLength(2)
  })

  it('o cliente do motor repassa os totais da resposta', async () => {
    const totais = [{ rede: 'youtube', visualizacoes: 150, engajamento: 15 }]
    const fetchFalso = vi
      .fn()
      .mockResolvedValue(Response.json({ ultima_coleta: null, itens: [], totais }))
    const cliente = new EngineHttp({ baseUrl: 'http://x', token: 't', fetch: fetchFalso })

    expect((await cliente.listarMetricas()).totais).toEqual(totais)
  })
})
