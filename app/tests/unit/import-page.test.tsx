// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { JobResumo, YouChannelApi } from '../../src/shared/ipc'
import { ImportPage } from '../../src/renderer/src/features/import/ImportPage'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'youchannel')
})

const job = (sobrescrita: Partial<JobResumo>): JobResumo => ({
  id: 1,
  itemId: null,
  kind: 'importar',
  state: 'concluido',
  progress: 100,
  attempts: 1,
  error: null,
  result: { imported: 2, ignored: [] },
  ...sobrescrita,
})

function instalar(overrides: Partial<YouChannelApi> = {}) {
  const api = {
    importarCaminhos: vi.fn().mockResolvedValue({ jobId: 1 }),
    escolherItensParaImportar: vi.fn().mockResolvedValue([]),
    buscarJob: vi.fn().mockResolvedValue(job({})),
    caminhoDoArquivo: vi.fn((arquivo: File) => `/videos/${arquivo.name}`),
    listarJobs: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    listarMetricas: vi.fn().mockResolvedValue({ ultimaColeta: null, items: [] }),
    coletarMetricas: vi.fn().mockResolvedValue({ jobId: 1 }),
    lerAnaliseComentarios: vi.fn().mockResolvedValue({
      inicio: null,
      fim: null,
      categorias: {},
      temas: [],
      videos: [],
      ultimaColeta: null,
      ultimaAnalise: null,
      analiseSemanal: true,
    }),
    analisarComentarios: vi.fn().mockResolvedValue({ jobId: 1 }),
    listarSugestoesPico: vi.fn().mockResolvedValue({ items: [] }),
    decidirSugestaoPico: vi.fn(),
    listarCompromissos: vi.fn().mockResolvedValue({ items: [] }),
    criarCompromisso: vi.fn(),
    cancelarCompromisso: vi.fn(),
    lembretesVencidos: vi.fn().mockResolvedValue({ items: [] }),
    statusAgendaGoogle: vi.fn(async () => ({
      connected: false,
      calendarId: null,
      name: 'YouChannel',
      sync: 'tudo' as const,
    })),
    conectarAgendaGoogle: vi.fn(async () => ({
      connected: true,
      calendarId: 'agenda',
      name: 'YouChannel',
      sync: 'tudo' as const,
    })),
    definirSincronizacaoAgenda: vi.fn(async () => ({
      connected: false,
      calendarId: null,
      name: 'YouChannel',
      sync: 'publicacoes' as const,
    })),
    acaoNoJob: vi.fn(),
    ...overrides,
  } as unknown as YouChannelApi
  window.youchannel = api
  return api
}

describe('tela Importar (RF-01)', () => {
  it('rf01_arrastar_pasta: soltar arquivos envia os caminhos reais ao motor e mostra o resultado', async () => {
    const api = instalar({
      buscarJob: vi.fn().mockResolvedValue(
        job({
          result: {
            imported: 1,
            ignored: [{ path: '/videos/notas.txt', reason: 'não é vídeo' }],
          },
        }),
      ),
    })
    render(<ImportPage />)

    const arquivo = new File(['x'], 'aula.mp4')
    fireEvent.drop(screen.getByTestId('zona-de-soltar'), { dataTransfer: { files: [arquivo] } })

    await waitFor(() => expect(api.importarCaminhos).toHaveBeenCalledWith(['/videos/aula.mp4']))
    expect(await screen.findByText(TEXTOS.importar.concluido(1))).toBeTruthy()
    expect(screen.getByText(/notas\.txt — não é vídeo/)).toBeTruthy()
  })

  it('escolher no seletor envia os caminhos escolhidos e não envia nada se cancelar', async () => {
    const api = instalar({
      escolherItensParaImportar: vi
        .fn()
        .mockResolvedValueOnce([])
        .mockResolvedValueOnce(['/pasta']),
    })
    render(<ImportPage />)

    fireEvent.click(screen.getByRole('button', { name: TEXTOS.importar.escolher }))
    await waitFor(() => expect(api.escolherItensParaImportar).toHaveBeenCalledTimes(1))
    expect(api.importarCaminhos).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: TEXTOS.importar.escolher }))
    await waitFor(() => expect(api.importarCaminhos).toHaveBeenCalledWith(['/pasta']))
  })

  it('consulta o job até o estado final', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const api = instalar({
      buscarJob: vi
        .fn()
        .mockResolvedValueOnce(job({ state: 'em_execucao', progress: 40 }))
        .mockResolvedValueOnce(job({})),
    })
    render(<ImportPage />)
    fireEvent.drop(screen.getByTestId('zona-de-soltar'), {
      dataTransfer: { files: [new File(['x'], 'a.mp4')] },
    })

    expect(
      await screen.findByText(`${TEXTOS.importar.importando} ${TEXTOS.importar.progresso(40)}`),
    ).toBeTruthy()
    await waitFor(() => expect(api.buscarJob).toHaveBeenCalledTimes(2), { timeout: 3000 })
    expect(await screen.findByText(TEXTOS.importar.concluido(2))).toBeTruthy()
  })

  it('mostra o erro do job quando a importação falha', async () => {
    instalar({
      buscarJob: vi
        .fn()
        .mockResolvedValue(job({ state: 'falhou', error: 'disco cheio', result: null })),
    })
    render(<ImportPage />)
    fireEvent.drop(screen.getByTestId('zona-de-soltar'), {
      dataTransfer: { files: [new File(['x'], 'a.mp4')] },
    })
    expect(await screen.findByText('disco cheio')).toBeTruthy()
  })

  it('mostra erro quando o motor não aceita o envio', async () => {
    instalar({ importarCaminhos: vi.fn().mockRejectedValue(new Error('motor parado')) })
    render(<ImportPage />)
    fireEvent.drop(screen.getByTestId('zona-de-soltar'), {
      dataTransfer: { files: [new File(['x'], 'a.mp4')] },
    })
    expect(await screen.findByText(TEXTOS.importar.erroEnvio)).toBeTruthy()
  })

  it('soltar sem nenhum caminho real não chama o motor', async () => {
    const api = instalar({ caminhoDoArquivo: vi.fn().mockReturnValue('') })
    render(<ImportPage />)
    fireEvent.drop(screen.getByTestId('zona-de-soltar'), {
      dataTransfer: { files: [new File(['x'], 'a.mp4')] },
    })
    await new Promise((r) => setTimeout(r, 0))
    expect(api.importarCaminhos).not.toHaveBeenCalled()
  })
})
