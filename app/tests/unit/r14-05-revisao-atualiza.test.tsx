// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { JobResumo, RevisaoDoVideo, YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'youchannel')
})

const revisao = (state: string, titulo: string | null): RevisaoDoVideo => ({
  item: {
    id: 7,
    sourcePath: 'C:/videos/aula.mp4',
    state,
    durationMs: 2000,
    approvedAt: null,
    scheduledFor: null,
  },
  transcript: state === 'importado' ? null : { language: 'pt', text: 'olá mundo' },
  redesDaRegra: ['youtube'],
  metadata:
    titulo === null
      ? []
      : [
          {
            network: 'youtube',
            title: titulo,
            description: 'Descrição',
            hashtags: [],
            tags: [],
            adjusted: false,
            limits: null,
          },
        ],
  redesSemMetadados:
    state === 'transcrito' && titulo === null ? [{ network: 'youtube', limits: null }] : [],
})

const job = (id: number, kind: string, state: string): JobResumo => ({
  id,
  itemId: 7,
  kind,
  state,
  progress: 0,
  attempts: 1,
  error: null,
  result: null,
})

const quadro = {
  id: 11,
  kind: 'thumbnail',
  tempoS: 1.2,
  escolhida: true,
  dataUrl: 'data:image/jpeg;base64,AA==',
}

/** Motor falso: o teste muda `motor` e a tela precisa acompanhar pelas consultas periódicas. */
function instalar(inicial: RevisaoDoVideo) {
  const motor = {
    revisao: inicial,
    jobs: [] as JobResumo[],
    miniaturas: [] as (typeof quadro)[],
  }
  const api = {
    listarVideos: vi.fn(async () => ({
      items: [{ ...motor.revisao.item }],
      total: 1,
    })),
    listarJobs: vi.fn(async () => ({ items: motor.jobs, total: motor.jobs.length })),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: {} }),
    lerRevisao: vi.fn(async () => motor.revisao),
    lerProximoPico: vi.fn().mockResolvedValue({ rede: 'youtube', momentoUtc: null }),
    listarMiniaturas: vi.fn(async () => ({ items: motor.miniaturas })),
    listarEtapas: vi.fn().mockResolvedValue({}),
  }
  window.youchannel = api as unknown as YouChannelApi
  return { api, motor }
}

async function avancar(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })
}

async function abrirVideo() {
  render(<ReviewPage />)
  await avancar(0)
  fireEvent.change(screen.getByRole('combobox', { name: 'Vídeo a revisar' }), {
    target: { value: '7' },
  })
  await avancar(0)
}

const campoTitulo = () => screen.getByLabelText<HTMLInputElement>('Título')

describe('R14-05: a revisão aberta acompanha o processamento (RF-05, FL-01)', () => {
  it('rf05_importado_que_vira_transcrito_mostra_titulo_sem_acao', async () => {
    const { motor } = instalar(revisao('importado', null))
    await abrirVideo()
    expect(screen.queryByLabelText('Título')).toBeNull()

    motor.revisao = revisao('transcrito', 'Título do LLM')
    await avancar(2000)

    expect(campoTitulo().value).toBe('Título do LLM')
    expect(screen.getByText('olá mundo')).toBeTruthy()
  })

  it('rf05_metadados_que_chegam_depois_da_transcricao_preservam_o_digitado', async () => {
    const { motor, api } = instalar(revisao('transcrito', null))
    await abrirVideo()
    fireEvent.change(campoTitulo(), { target: { value: 'Meu título' } })

    motor.revisao = revisao('transcrito', 'Título do LLM')
    motor.jobs = [job(5, 'metadados', 'concluido')]
    await avancar(2000)

    expect(campoTitulo().value).toBe('Meu título')
    expect(screen.getByText(/Chegou um texto novo do LLM para YouTube/)).toBeTruthy()

    // Sem job novo concluído, não relê de novo.
    const leituras = api.lerRevisao.mock.calls.length
    await avancar(10_000)
    expect(api.lerRevisao.mock.calls.length).toBe(leituras)
  })

  it('rf05_miniaturas_aparecem_quando_o_job_de_quadros_termina', async () => {
    const { motor } = instalar(revisao('transcrito', 'Aula 1'))
    motor.jobs = [job(6, 'gerar_thumbnails', 'na_fila')]
    await abrirVideo()
    await avancar(2000)
    expect(screen.queryByTestId('miniatura-11')).toBeNull()

    motor.miniaturas = [quadro]
    motor.jobs = [job(6, 'gerar_thumbnails', 'concluido')]
    await avancar(2000)

    expect(screen.getByTestId('miniatura-11')).toBeTruthy()
  })

  it('rn03_aprovar_desabilitado_em_item_importado', async () => {
    instalar(revisao('importado', null))
    await abrirVideo()
    fireEvent.change(screen.getByLabelText('Agendar para'), {
      target: { value: '2026-12-30T10:00' },
    })

    const botao = screen.getByRole<HTMLButtonElement>('button', { name: 'Aprovar e agendar' })
    expect(botao.disabled).toBe(true)
  })
})
