// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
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

const linha = (network: string, title: string) => ({
  network,
  title,
  description: '',
  hashtags: [],
  tags: [],
  adjusted: false,
  limits: null,
  fingerprint: `${network}:${title}`,
})

const revisao = (youtube: string, instagram: string) => ({
  item,
  transcript: null,
  redesDaRegra: ['youtube', 'instagram'],
  metadata: [linha('youtube', youtube), linha('instagram', instagram)],
})

function instalar(overrides: Record<string, unknown> = {}) {
  const api = {
    listarVideos: vi.fn().mockResolvedValue({ items: [item], total: 1 }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    lerRevisao: vi.fn().mockResolvedValue(revisao('YT A', 'IG A')),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    lerProximoPico: vi.fn().mockResolvedValue({
      rede: 'youtube',
      fuso: 'America/Sao_Paulo',
      momentoUtc: '2030-07-01T18:00:00Z',
    }),
    editarMetadados: vi.fn().mockResolvedValue(revisao('YT novo', 'IG do LLM')),
    aprovarRevisao: vi.fn().mockResolvedValue({
      ...revisao('YT novo', 'IG digitado'),
      item: { ...item, state: 'aprovado' },
    }),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

async function abrir(): Promise<void> {
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await screen.findByDisplayValue('YT A')
}

const digitar = (de: string, para: string) =>
  fireEvent.change(screen.getByDisplayValue(de), { target: { value: para } })

const salvarYouTube = () =>
  fireEvent.click(screen.getAllByRole('button', { name: 'Salvar metadados' })[0]!)

describe('R12-54: salvar uma rede não apaga o digitado', () => {
  it('test_r12_54_a_salvar_o_youtube_mantem_o_digitado_no_instagram_e_avisa', async () => {
    const api = instalar()
    await abrir()
    digitar('YT A', 'YT novo')
    digitar('IG A', 'IG digitado')

    await act(async () => salvarYouTube())

    expect(api.editarMetadados).toHaveBeenCalledTimes(1)
    expect(screen.getByDisplayValue('IG digitado')).toBeTruthy()
    expect(screen.queryByDisplayValue('IG do LLM')).toBeNull()
    expect(screen.getByText(/texto novo do LLM para Instagram Reels/)).toBeTruthy()
  })

  it('test_r12_54_a_aprovar_depois_grava_o_digitado_e_o_aviso_some', async () => {
    const api = instalar({
      editarMetadados: vi
        .fn()
        .mockResolvedValueOnce(revisao('YT novo', 'IG do LLM'))
        .mockResolvedValue(revisao('YT novo', 'IG digitado')),
    })
    await abrir()
    digitar('YT A', 'YT novo')
    digitar('IG A', 'IG digitado')
    salvarYouTube()
    await screen.findByText(/texto novo do LLM/)

    const botao = screen.getByRole('button', { name: 'Aprovar e agendar' }) as HTMLButtonElement
    await waitFor(() => expect(botao.disabled).toBe(false))
    fireEvent.click(botao)

    await waitFor(() => expect(api.aprovarRevisao).toHaveBeenCalled())
    expect(api.editarMetadados).toHaveBeenLastCalledWith(
      7,
      'instagram',
      expect.objectContaining({ title: 'IG digitado' }),
    )
    expect(api.aprovarRevisao).toHaveBeenCalledWith(7, '2030-07-01T18:00:00.000Z', {
      youtube: 'youtube:YT novo',
      instagram: 'instagram:IG digitado',
    })
    expect(screen.queryByText(/texto novo do LLM/)).toBeNull()
  })

  it('test_r12_54_a_rede_sem_edicao_passa_a_mostrar_o_texto_novo_sem_aviso', async () => {
    instalar()
    await abrir()
    digitar('YT A', 'YT novo')

    salvarYouTube()

    expect(await screen.findByDisplayValue('IG do LLM')).toBeTruthy()
    expect(screen.queryByText(/texto novo do LLM/)).toBeNull()
  })

  it('test_r12_54_a_rede_salva_mostra_o_texto_que_o_motor_guardou_sem_aviso', async () => {
    instalar({ editarMetadados: vi.fn().mockResolvedValue(revisao('YT ajustado', 'IG A')) })
    await abrir()
    digitar('YT A', 'YT novo')

    salvarYouTube()

    expect(await screen.findByDisplayValue('YT ajustado')).toBeTruthy()
    expect(screen.queryByText(/texto novo do LLM/)).toBeNull()
  })

  it('test_r12_54_b_campos_da_rede_bloqueados_enquanto_salva', async () => {
    let responder!: (valor: unknown) => void
    instalar({
      editarMetadados: vi.fn().mockReturnValue(new Promise((resolve) => (responder = resolve))),
    })
    await abrir()
    digitar('YT A', 'YT novo')

    salvarYouTube()

    // Desabilitado, o campo não recebe digitação que a resposta apagaria.
    expect(screen.getByDisplayValue('YT novo').matches(':disabled')).toBe(true)
    expect(screen.getByDisplayValue('IG A').matches(':disabled')).toBe(false)

    await act(async () => responder(revisao('YT novo', 'IG A')))
    expect(screen.getByDisplayValue('YT novo').matches(':disabled')).toBe(false)
  })
})
