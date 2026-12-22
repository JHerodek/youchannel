// @vitest-environment jsdom
// R12-52 (RN-09, RF-26, RF-34): última coleta e última análise no fuso das Configurações.
import { act, cleanup, render, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { ComentariosPage } from '../../src/renderer/src/features/comments/ComentariosPage'
import { MetricsPage } from '../../src/renderer/src/features/metrics/MetricsPage'
import { EVENTO_CONFIGURACOES_SALVAS } from '../../src/renderer/src/features/settings/eventoDeConfiguracoes'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

// 22:00 de 21/12 em São Paulo.
const INSTANTE = '2026-12-22T01:00:00Z'

function instalar(timezone?: string) {
  const api = {
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: timezone ? { timezone } : {} }),
    listarMetricas: vi.fn().mockResolvedValue({ ultimaColeta: INSTANTE, items: [] }),
    lerAnaliseComentarios: vi.fn().mockResolvedValue({
      inicio: null,
      fim: null,
      categorias: {},
      temas: [],
      videos: [],
      ultimaColeta: INSTANTE,
      ultimaAnalise: '2026-12-22T02:30:00Z',
      analiseSemanal: true,
    }),
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

describe('r12_52_rn09: datas de coleta e análise no fuso do usuário', () => {
  it('rf26: a última coleta das métricas aparece no fuso das Configurações', async () => {
    instalar('America/Sao_Paulo')
    const { container } = render(<MetricsPage />)
    await waitFor(() =>
      expect(container.textContent).toContain(TEXTOS.metricas.ultimaColeta('2026-12-21 22:00')),
    )
  })

  it('rf34: a última coleta e a última análise dos comentários usam o fuso', async () => {
    instalar() // sem fuso gravado: padrão America/Sao_Paulo
    const { container } = render(<ComentariosPage />)
    await waitFor(() =>
      expect(container.textContent).toContain(TEXTOS.comentarios.ultimaColeta('2026-12-21 22:00')),
    )
    expect(container.textContent).toContain(TEXTOS.comentarios.ultimaAnalise('2026-12-21 23:30'))
  })

  it('relê o fuso quando as Configurações são salvas', async () => {
    const api = instalar('America/Sao_Paulo')
    const { container } = render(<MetricsPage />)
    await waitFor(() => expect(container.textContent).toContain('2026-12-21 22:00'))
    api.lerConfiguracoes.mockResolvedValue({ values: { timezone: 'Asia/Tokyo' } })
    act(() => {
      window.dispatchEvent(new Event(EVENTO_CONFIGURACOES_SALVAS))
    })
    await waitFor(() => expect(container.textContent).toContain('2026-12-22 10:00'))
  })
})
