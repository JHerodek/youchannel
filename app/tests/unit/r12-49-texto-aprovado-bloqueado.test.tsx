// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const revisao = (state: string) => ({
  item: {
    id: 7,
    sourcePath: 'C:/videos/aula.mp4',
    state,
    durationMs: 2000,
    approvedAt: null,
    scheduledFor: null,
  },
  transcript: null,
  redesDaRegra: ['youtube'],
  metadata: [
    {
      network: 'youtube',
      title: 'Aula',
      description: 'Descrição',
      hashtags: ['#aula'],
      tags: ['aula'],
      adjusted: false,
      limits: null,
    },
  ],
})

async function abrir(state: string, overrides: Record<string, unknown> = {}) {
  const api = {
    listarVideos: vi.fn().mockResolvedValue({ items: [revisao(state).item], total: 1 }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    lerRevisao: vi.fn().mockResolvedValue(revisao(state)),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    lerProximoPico: vi.fn().mockResolvedValue({ momentoUtc: null }),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await screen.findByLabelText('Título')
  return api
}

const campos = () =>
  [/^Título$/, /^Descrição$/, /^Hashtags \(/, /^Tags \(/].map(
    (rotulo) => screen.getByLabelText(rotulo) as HTMLInputElement,
  )
const botaoSalvar = () =>
  screen.getByRole('button', { name: 'Salvar metadados' }) as HTMLButtonElement

const AVISO = /O texto aprovado não pode ser editado nesta etapa/

describe('R12-49 A1: texto só se edita antes de aprovar (RF-05)', () => {
  it('test_rf05_r12_49_texto_de_item_aprovado_fica_somente_leitura', async () => {
    await abrir('aprovado')

    expect(campos().map((campo) => campo.readOnly)).toEqual([true, true, true, true])
    expect(botaoSalvar().disabled).toBe(true)
    expect(screen.getByText(AVISO)).toBeTruthy()
  })

  it('test_rf05_r12_49_texto_de_item_descartado_fica_somente_leitura', async () => {
    await abrir('descartado')

    expect(campos().map((campo) => campo.readOnly)).toEqual([true, true, true, true])
    expect(botaoSalvar().disabled).toBe(true)
    expect(screen.getByText(/só pode ser editado enquanto/)).toBeTruthy()
  })

  it('test_rf05_r12_49_item_em_revisao_continua_editavel', async () => {
    await abrir('transcrito')

    expect(campos().map((campo) => campo.readOnly)).toEqual([false, false, false, false])
    expect(botaoSalvar().disabled).toBe(false)
    expect(screen.queryByText(AVISO)).toBeNull()
  })

  it('test_rf05_r12_49_campos_travam_assim_que_o_item_e_aprovado', async () => {
    await abrir('transcrito', {
      aprovarRevisao: vi.fn().mockResolvedValue(revisao('aprovado')),
    })
    fireEvent.change(screen.getByLabelText('Agendar para'), {
      target: { value: '2030-01-01T10:00' },
    })
    const aprovar = screen.getByRole('button', {
      name: 'Aprovar e agendar',
    }) as HTMLButtonElement
    await waitFor(() => expect(aprovar.disabled).toBe(false))

    fireEvent.click(aprovar)

    await screen.findByText(AVISO)
    expect(campos().map((campo) => campo.readOnly)).toEqual([true, true, true, true])
  })
})
