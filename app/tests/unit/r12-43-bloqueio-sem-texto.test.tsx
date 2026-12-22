// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const item = {
  id: 7,
  sourcePath: 'C:/videos/aula.mp4',
  state: 'transcrito',
  durationMs: 2000,
  approvedAt: null,
  scheduledFor: null,
}

function linha(network: string, title: string) {
  return {
    network,
    title,
    description: '',
    hashtags: [],
    tags: [],
    adjusted: false,
    limits: null,
  }
}

const inicial = {
  item,
  transcript: null,
  metadata: [linha('youtube', 'Manual')],
  redesDaRegra: ['youtube', 'instagram'],
  redesSemMetadados: [{ network: 'instagram', limits: null }],
}

async function abreRevisao(depoisDeSalvar: unknown): Promise<HTMLButtonElement> {
  window.youchannel = {
    listarVideos: vi.fn().mockResolvedValue({ items: [item], total: 1 }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: {} }),
    lerRevisao: vi.fn().mockResolvedValue(inicial),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    lerProximoPico: vi.fn().mockResolvedValue({ momentoUtc: null }),
    editarMetadados: vi.fn().mockResolvedValue(depoisDeSalvar),
  } as unknown as YouChannelApi
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  fireEvent.change(await screen.findByLabelText('Agendar para'), {
    target: { value: '2030-01-01T10:00' },
  })
  return screen.getByRole('button', { name: 'Aprovar e agendar' }) as HTMLButtonElement
}

function salvaYoutube(): void {
  fireEvent.click(screen.getAllByRole('button', { name: 'Salvar metadados' })[0]!)
}

describe('R12-43: aprovar só com texto em todas as redes da regra', () => {
  it('r12-43-desabilita-aprovar-e-diz-quais-redes-faltam', async () => {
    const aprovar = await abreRevisao(inicial)

    expect(aprovar.disabled).toBe(true)
    expect(
      screen.getByText('Para aprovar, escreva e salve o texto de: Instagram Reels.'),
    ).toBeTruthy()
  })

  it('r12-43-mostra-o-texto-que-chegou-do-llm-antes-de-liberar-o-aprovar', async () => {
    const aprovar = await abreRevisao({
      ...inicial,
      metadata: [linha('instagram', 'Do LLM'), linha('youtube', 'Manual')],
      redesSemMetadados: [],
    })

    salvaYoutube()

    await waitFor(() => expect(aprovar.disabled).toBe(false))
    const titulos = screen.getAllByLabelText('Título') as HTMLInputElement[]
    expect(titulos.map((campo) => campo.value).sort()).toEqual(['Do LLM', 'Manual'])
    expect(screen.queryByText(/Para aprovar, escreva/)).toBeNull()
  })
})
