// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { JobResumo, ListaDeJobs, YouChannelApi } from '../../src/shared/ipc'
import { QueuePage } from '../../src/renderer/src/features/queue/QueuePage'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const job = (sobrescrita: Partial<JobResumo>): JobResumo => ({
  id: 1,
  itemId: null,
  kind: 'transcrever',
  state: 'na_fila',
  progress: 0,
  attempts: 0,
  error: null,
  result: null,
  ...sobrescrita,
})

function instalar(lista: ListaDeJobs, overrides: Partial<YouChannelApi> = {}) {
  const api = {
    listarJobs: vi.fn().mockResolvedValue(lista),
    acaoNoJob: vi.fn(),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

describe('tela Fila (RF-02)', () => {
  it('rf02_lista_jobs_com_estado_e_progresso', async () => {
    instalar({
      items: [job({ id: 2, state: 'pausado', progress: 40, attempts: 1 }), job({ id: 1 })],
      total: 2,
    })
    render(<QueuePage />)
    await screen.findByText(/Pausado/)
    const itens = screen.getAllByRole('listitem')
    expect(itens[0]?.textContent).toContain('Transcrição · Pausado')
    expect(itens[0]?.textContent).toContain('40% · 1 tentativa')
    expect(itens[1]?.textContent).toContain('Na fila')
  })

  it('rf02_pausar_chama_a_acao_e_atualiza_a_linha', async () => {
    const api = instalar(
      { items: [job({ id: 5 })], total: 1 },
      {
        acaoNoJob: vi.fn().mockResolvedValue(job({ id: 5, state: 'pausado' })),
      },
    )
    render(<QueuePage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Pausar job 5' }))
    await waitFor(() => expect(api.acaoNoJob).toHaveBeenCalledWith(5, 'pausar'))
    expect(await screen.findByRole('button', { name: 'Retomar job 5' })).toBeTruthy()
  })

  it('mostra erro quando a ação é recusada pelo motor', async () => {
    instalar(
      { items: [job({ id: 5, state: 'falhou' })], total: 1 },
      { acaoNoJob: vi.fn().mockRejectedValue(new Error('409')) },
    )
    render(<QueuePage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Repetir job 5' }))
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByText(TEXTOS.fila.erroAcao)).toBeTruthy()
  })

  it('mostra a fila vazia quando não há jobs', async () => {
    instalar({ items: [], total: 0 })
    render(<QueuePage />)
    expect(await screen.findByText(TEXTOS.fila.vazia)).toBeTruthy()
  })
})
