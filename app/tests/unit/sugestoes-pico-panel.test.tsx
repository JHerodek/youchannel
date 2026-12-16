// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ListaDeSugestoesPico, SugestaoDePico, YouChannelApi } from '../../src/shared/ipc'
import { SugestoesDePicoPanel } from '../../src/renderer/src/features/settings/SugestoesDePicoPanel'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const sugestao: SugestaoDePico = {
  id: 4,
  dia: 3,
  hora: 18,
  mediaSlot: 1000,
  mediaCanal: 400,
  amostras: 3,
}

function instalar(lista: ListaDeSugestoesPico, overrides: Partial<YouChannelApi> = {}) {
  const api = {
    listarSugestoesPico: vi.fn().mockResolvedValue(lista),
    decidirSugestaoPico: vi.fn().mockResolvedValue(sugestao),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

describe('rf28_sugestoes: painel de sugestões de pico', () => {
  it('mostra a sugestão com o motivo e o horário', async () => {
    instalar({ items: [sugestao] })
    render(<SugestoesDePicoPanel />)
    expect(await screen.findByText('quinta, 18:00')).toBeTruthy()
    expect(
      screen.getByText('Média de 1000 visualizações contra 400 do canal, em 3 publicações.'),
    ).toBeTruthy()
  })

  it('aceitar envia a decisão e tira a sugestão da lista', async () => {
    const api = instalar({ items: [sugestao] })
    render(<SugestoesDePicoPanel />)
    fireEvent.click(await screen.findByRole('button', { name: TEXTOS.sugestoesPico.aceitar }))
    await waitFor(() => expect(api.decidirSugestaoPico).toHaveBeenCalledWith(4, true))
    expect(await screen.findByText(TEXTOS.sugestoesPico.vazio)).toBeTruthy()
  })

  it('recusar envia a decisão de recusa', async () => {
    const api = instalar({ items: [sugestao] })
    render(<SugestoesDePicoPanel />)
    fireEvent.click(await screen.findByRole('button', { name: TEXTOS.sugestoesPico.recusar }))
    await waitFor(() => expect(api.decidirSugestaoPico).toHaveBeenCalledWith(4, false))
  })

  it('mostra erro quando a decisão falha e mantém a sugestão', async () => {
    instalar(
      { items: [sugestao] },
      { decidirSugestaoPico: vi.fn().mockRejectedValue(new Error('motor fora')) },
    )
    render(<SugestoesDePicoPanel />)
    fireEvent.click(await screen.findByRole('button', { name: TEXTOS.sugestoesPico.aceitar }))
    expect(await screen.findByText(TEXTOS.sugestoesPico.erroDecisao)).toBeTruthy()
    expect(screen.getByText('quinta, 18:00')).toBeTruthy()
  })
})
