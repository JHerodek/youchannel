// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { registerReviewHandlers, type ReviewHandlers } from '../../src/main/ipc'
import { IPC_CHANNELS, type YouChannelApi } from '../../src/shared/ipc'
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

const linha = (network: string, title: string, fingerprint: string) => ({
  network,
  title,
  description: '',
  hashtags: [],
  tags: [],
  adjusted: false,
  limits: null,
  fingerprint,
})

const revisao = (youtube: ReturnType<typeof linha>, instagram: ReturnType<typeof linha>) => ({
  item,
  transcript: null,
  redesDaRegra: ['youtube', 'instagram'],
  metadata: [youtube, instagram],
})

const ytA = linha('youtube', 'YouTube A', 'yt-a')
const igA = linha('instagram', 'Instagram A', 'ig-a')
const igB = linha('instagram', 'Instagram B', 'ig-b')

const falha409 = () =>
  new Error(
    "Error invoking remote method 'review:approve': EngineRequestError: o motor respondeu HTTP 409",
  )

function instalar(overrides: Record<string, unknown> = {}) {
  const api = {
    listarVideos: vi.fn().mockResolvedValue({ items: [item], total: 1 }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    lerRevisao: vi.fn().mockResolvedValue(revisao(ytA, igA)),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    lerProximoPico: vi.fn().mockResolvedValue({
      rede: 'youtube',
      fuso: 'America/Sao_Paulo',
      momentoUtc: '2030-07-01T18:00:00Z',
    }),
    editarMetadados: vi.fn(),
    aprovarRevisao: vi.fn().mockResolvedValue({
      ...revisao(ytA, igA),
      item: { ...item, state: 'aprovado' },
    }),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

async function aprovar(): Promise<void> {
  const botao = screen.getByRole('button', { name: 'Aprovar e agendar' }) as HTMLButtonElement
  await waitFor(() => expect(botao.disabled).toBe(false))
  fireEvent.click(botao)
}

async function abrir(): Promise<void> {
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await screen.findByDisplayValue('YouTube A')
}

const HORARIO = '2030-07-01T18:00:00.000Z'

describe('R12-48: aprovação leva a impressão do texto exibido', () => {
  it('test_r12_48_envia_as_impressoes_do_texto_na_tela', async () => {
    const api = instalar()
    await abrir()

    await aprovar()

    await waitFor(() =>
      expect(api.aprovarRevisao).toHaveBeenCalledWith(7, HORARIO, {
        youtube: 'yt-a',
        instagram: 'ig-a',
      }),
    )
  })

  it('test_r12_48_409_rele_mostra_o_texto_novo_e_avisa', async () => {
    const api = instalar({
      lerRevisao: vi
        .fn()
        .mockResolvedValueOnce(revisao(ytA, igA))
        .mockResolvedValue(revisao(ytA, igB)),
      aprovarRevisao: vi.fn().mockRejectedValue(falha409()),
    })
    await abrir()

    await aprovar()

    expect(await screen.findByDisplayValue('Instagram B')).toBeTruthy()
    expect((await screen.findByRole('alert')).textContent).toContain(
      'O texto de Instagram Reels mudou',
    )
    expect(api.aprovarRevisao).toHaveBeenCalledTimes(1)
  })

  it('test_r12_48_salvar_antes_nao_adota_o_texto_nao_visto_de_outra_rede', async () => {
    const ytMeu = linha('youtube', 'Meu título', 'yt-meu')
    const api = instalar({
      editarMetadados: vi.fn().mockResolvedValue(revisao(ytMeu, igB)),
      aprovarRevisao: vi.fn().mockRejectedValue(falha409()),
      lerRevisao: vi
        .fn()
        .mockResolvedValueOnce(revisao(ytA, igA))
        .mockResolvedValue(revisao(ytMeu, igB)),
    })
    await abrir()
    fireEvent.change(screen.getByDisplayValue('YouTube A'), { target: { value: 'Meu título' } })

    await aprovar()

    await waitFor(() =>
      expect(api.aprovarRevisao).toHaveBeenCalledWith(7, HORARIO, {
        youtube: 'yt-meu',
        instagram: 'ig-a',
      }),
    )
    expect((await screen.findByRole('alert')).textContent).toContain('Instagram Reels')
  })

  it('test_r12_48_409_sem_texto_mudado_mantem_o_erro_de_sempre', async () => {
    instalar({ aprovarRevisao: vi.fn().mockRejectedValue(falha409()) })
    await abrir()

    await aprovar()

    expect((await screen.findByRole('alert')).textContent).toContain(
      'Não foi possível concluir a ação',
    )
  })
})

describe('R12-48: a impressão passa pelo main', () => {
  it('test_r12_48_cliente_http_envia_text_fingerprints_e_le_fingerprint', async () => {
    const fetch = vi.fn(
      async () =>
        new Response(
          JSON.stringify({
            item: { id: 7, source_path: 'a', state: 'aprovado' },
            transcript: null,
            metadata: [{ ...linha('youtube', 'T', 'yt-a'), limits: null }],
          }),
        ),
    )
    const cliente = new EngineHttp({
      baseUrl: 'http://127.0.0.1:9',
      token: 't',
      fetch: fetch as unknown as typeof globalThis.fetch,
    })

    const lida = await cliente.aprovarRevisao(7, HORARIO, { youtube: 'yt-a' })

    const [, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
    expect(JSON.parse(String(init.body))).toEqual({
      scheduled_for: HORARIO,
      text_fingerprints: { youtube: 'yt-a' },
    })
    expect(lida.metadata[0]?.fingerprint).toBe('yt-a')
  })

  it('test_r12_48_ipc_valida_e_repassa_as_impressoes', () => {
    const handlers = new Map<string, (...args: unknown[]) => unknown>()
    const aprovarNoMain = vi.fn().mockResolvedValue({})
    registerReviewHandlers(
      { handle: (canal, fn) => void handlers.set(canal, fn as (...args: unknown[]) => unknown) },
      { aprovar: aprovarNoMain } as unknown as ReviewHandlers,
    )
    const chamar = (impressoes: unknown) =>
      handlers.get(IPC_CHANNELS.aprovarRevisao)?.({}, 7, HORARIO, impressoes)

    chamar({ youtube: 'yt-a' })

    expect(aprovarNoMain).toHaveBeenCalledWith(7, HORARIO, { youtube: 'yt-a' })
    expect(() => chamar({ youtube: 1 })).toThrow()
    expect(() => chamar('yt-a')).toThrow()
  })
})
