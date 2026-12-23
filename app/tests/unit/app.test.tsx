// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { EngineStatus, YouChannelApi } from '../../src/shared/ipc'
import { App } from '../../src/renderer/src/App'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

function instalarApi(overrides: Partial<YouChannelApi> = {}): {
  api: YouChannelApi
  emitirStatus: (status: EngineStatus) => void
} {
  let listener: ((status: EngineStatus) => void) | undefined
  const api: YouChannelApi = {
    getVersion: vi.fn().mockResolvedValue({ version: '0.1.0' }),
    getEngineStatus: vi.fn().mockResolvedValue({ state: 'starting' }),
    openLogsFolder: vi.fn().mockResolvedValue(undefined),
    importarCaminhos: vi.fn().mockResolvedValue({ jobId: 1 }),
    escolherItensParaImportar: vi.fn().mockResolvedValue([]),
    escolherPastaParaImportar: vi.fn().mockResolvedValue([]),
    listarVideos: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    lerRevisao: vi.fn(),
    editarMetadados: vi.fn(),
    aprovarRevisao: vi.fn(),
    agendarRedesFaltantes: vi.fn(),
    descartarRevisao: vi.fn(),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    escolherMiniatura: vi.fn(),
    listarEtapas: vi.fn().mockResolvedValue({}),
    urlDoVideo: vi.fn(),
    salvarEtapas: vi.fn().mockResolvedValue({}),
    lerProximoPico: vi.fn().mockResolvedValue({ rede: 'youtube', fuso: 'UTC', momentoUtc: null }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: {} }),
    gravarConfiguracoes: vi.fn().mockResolvedValue({ values: {} }),
    salvarChaveLlm: vi.fn().mockResolvedValue(undefined),
    baixarModeloTranscricao: vi.fn().mockResolvedValue({ jobId: 1 }),
    listarContas: vi.fn().mockResolvedValue([]),
    conectarContaYoutube: vi.fn(),
    conectarContaInstagram: vi.fn(),
    conectarContaTikTok: vi.fn(),
    desconectarConta: vi.fn().mockResolvedValue(undefined),
    listarPublicacoes: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    reagendarPublicacao: vi.fn(),
    cancelarPublicacao: vi.fn(),
    publicarAgora: vi.fn(),
    remarcarParaProximoPico: vi.fn(),
    buscarPublicacao: vi.fn(),
    buscarJob: vi.fn().mockResolvedValue({
      id: 1,
      kind: 'importar',
      state: 'na_fila',
      progress: 0,
      error: null,
      result: null,
    }),
    caminhoDoArquivo: vi.fn().mockReturnValue(''),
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
    lerTabelaDePicos: vi.fn().mockResolvedValue([]),
    gravarJanelasDePico: vi.fn(),
    restaurarPicoPadrao: vi.fn(),
    listarSugestoesPico: vi.fn().mockResolvedValue({ items: [] }),
    lerRegraCrosspost: vi.fn().mockResolvedValue({ redes: ['youtube'], intervaloMinutos: 0 }),
    gravarRegraCrosspost: vi.fn(),
    decidirSugestaoPico: vi.fn(),
    listarCompromissos: vi.fn().mockResolvedValue({ items: [] }),
    criarCompromisso: vi.fn(),
    atualizarCompromisso: vi.fn(),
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
    onEngineStatusChanged: vi.fn((novo) => {
      listener = novo
      return () => {
        listener = undefined
      }
    }),
    ...overrides,
  }
  window.youchannel = api
  return {
    api,
    emitirStatus: (status) => {
      listener?.(status)
    },
  }
}

describe('RNF-11: tela mínima do app com textos centralizados', () => {
  it('mostra o título e a versão vinda do main pelo preload', async () => {
    instalarApi()

    render(<App />)

    expect(screen.getByText(TEXTOS.titulo)).toBeTruthy()
    expect(await screen.findByText(TEXTOS.versao('0.1.0'))).toBeTruthy()
  })

  it('mostra erro em português quando o canal de versão falha', async () => {
    instalarApi({ getVersion: vi.fn().mockRejectedValue(new Error('boom')) })

    render(<App />)

    await waitFor(() => expect(screen.getByText(TEXTOS.erroVersao)).toBeTruthy())
  })
})

describe('RNF-03: a tela mostra o estado do motor', () => {
  it('mostra "Motor pronto" quando o motor já está pronto na consulta', async () => {
    instalarApi({ getEngineStatus: vi.fn().mockResolvedValue({ state: 'ready' }) })

    render(<App />)

    expect(await screen.findByText(TEXTOS.motorPronto)).toBeTruthy()
  })

  it('começa em "Iniciando o motor…" e atualiza quando o evento de mudança chega', async () => {
    const { emitirStatus } = instalarApi()

    render(<App />)

    expect(await screen.findByText(TEXTOS.motorIniciando)).toBeTruthy()
    act(() => emitirStatus({ state: 'ready' }))
    expect(await screen.findByText(TEXTOS.motorPronto)).toBeTruthy()
  })

  it('mostra a falha do motor em português', async () => {
    instalarApi({ getEngineStatus: vi.fn().mockResolvedValue({ state: 'failed' }) })

    render(<App />)

    expect(await screen.findByText(TEXTOS.motorFalhou)).toBeTruthy()
  })
})

describe('RNF-03: caminhos de falha e desmontagem da tela do motor', () => {
  it('mostra falha quando a consulta do estado do motor é rejeitada', async () => {
    instalarApi({ getEngineStatus: vi.fn().mockRejectedValue(new Error('canal fechado')) })

    render(<App />)

    expect(await screen.findByText(TEXTOS.motorFalhou)).toBeTruthy()
  })

  it('ignora respostas e eventos que chegam depois de a tela ser desmontada', async () => {
    let resolverConsulta: (status: EngineStatus) => void = () => undefined
    let listenerAtual: ((status: EngineStatus) => void) | undefined
    window.youchannel = {
      getVersion: vi.fn().mockResolvedValue({ version: '0.1.0' }),
      openLogsFolder: vi.fn().mockResolvedValue(undefined),
      importarCaminhos: vi.fn().mockResolvedValue({ jobId: 1 }),
      escolherItensParaImportar: vi.fn().mockResolvedValue([]),
      escolherPastaParaImportar: vi.fn().mockResolvedValue([]),
      listarVideos: vi.fn().mockResolvedValue({ items: [], total: 0 }),
      lerRevisao: vi.fn(),
      editarMetadados: vi.fn(),
      aprovarRevisao: vi.fn(),
      agendarRedesFaltantes: vi.fn(),
      descartarRevisao: vi.fn(),
      listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
      escolherMiniatura: vi.fn(),
      listarEtapas: vi.fn().mockResolvedValue({}),
      urlDoVideo: vi.fn(),
      salvarEtapas: vi.fn().mockResolvedValue({}),
      lerProximoPico: vi.fn().mockResolvedValue({ rede: 'youtube', fuso: 'UTC', momentoUtc: null }),
      lerConfiguracoes: vi.fn().mockResolvedValue({ values: {} }),
      gravarConfiguracoes: vi.fn().mockResolvedValue({ values: {} }),
      salvarChaveLlm: vi.fn().mockResolvedValue(undefined),
      baixarModeloTranscricao: vi.fn().mockResolvedValue({ jobId: 1 }),
      listarContas: vi.fn().mockResolvedValue([]),
      conectarContaYoutube: vi.fn(),
      conectarContaInstagram: vi.fn(),
      conectarContaTikTok: vi.fn(),
      desconectarConta: vi.fn().mockResolvedValue(undefined),
      listarPublicacoes: vi.fn().mockResolvedValue({ items: [], total: 0 }),
      reagendarPublicacao: vi.fn(),
      cancelarPublicacao: vi.fn(),
      publicarAgora: vi.fn(),
      remarcarParaProximoPico: vi.fn(),
      buscarPublicacao: vi.fn(),
      buscarJob: vi.fn().mockResolvedValue({
        id: 1,
        kind: 'importar',
        state: 'na_fila',
        progress: 0,
        error: null,
        result: null,
      }),
      caminhoDoArquivo: vi.fn().mockReturnValue(''),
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
      lerTabelaDePicos: vi.fn().mockResolvedValue([]),
      gravarJanelasDePico: vi.fn(),
      restaurarPicoPadrao: vi.fn(),
      listarSugestoesPico: vi.fn().mockResolvedValue({ items: [] }),
      lerRegraCrosspost: vi.fn().mockResolvedValue({ redes: ['youtube'], intervaloMinutos: 0 }),
      gravarRegraCrosspost: vi.fn(),
      decidirSugestaoPico: vi.fn(),
      listarCompromissos: vi.fn().mockResolvedValue({ items: [] }),
      criarCompromisso: vi.fn(),
      atualizarCompromisso: vi.fn(),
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
      getEngineStatus: vi.fn(
        () =>
          new Promise<EngineStatus>((resolve) => {
            resolverConsulta = resolve
          }),
      ),
      onEngineStatusChanged: vi.fn((novo) => {
        listenerAtual = novo
        return () => undefined
      }),
    }

    const { unmount } = render(<App />)
    unmount()

    // Depois de desmontar, nada pode tentar atualizar o estado (sem aviso de React).
    resolverConsulta({ state: 'ready' })
    listenerAtual?.({ state: 'failed' })
    await Promise.resolve()

    expect(screen.queryByText(TEXTOS.motorPronto)).toBeNull()
    expect(screen.queryByText(TEXTOS.motorFalhou)).toBeNull()
  })
})

describe('RF-29: logo na tela inicial conforme o tema do sistema', () => {
  function instalarTema(escuro: boolean): { dispararMudanca: (novo: boolean) => void } {
    const ouvintes = new Set<(evento: { matches: boolean }) => void>()
    let atual = escuro
    window.matchMedia = vi.fn(() => ({
      get matches() {
        return atual
      },
      addEventListener: (_tipo: string, ouvinte: (evento: { matches: boolean }) => void) =>
        ouvintes.add(ouvinte),
      removeEventListener: (_tipo: string, ouvinte: (evento: { matches: boolean }) => void) =>
        ouvintes.delete(ouvinte),
    })) as unknown as typeof window.matchMedia
    return {
      dispararMudanca: (novo) => {
        atual = novo
        ouvintes.forEach((ouvinte) => ouvinte({ matches: novo }))
      },
    }
  }

  afterEach(() => {
    Reflect.deleteProperty(window, 'matchMedia')
  })

  it('mostra a variante para fundo escuro quando o tema do sistema é escuro', async () => {
    instalarTema(true)
    instalarApi({ getEngineStatus: vi.fn().mockResolvedValue({ state: 'ready' }) })

    render(<App />)

    const logo = screen.getByAltText(TEXTOS.logoAlt)
    expect(logo.getAttribute('src')).toContain('logo-fundo-escuro')
  })

  it('mostra a variante para fundo claro e troca quando o tema muda', async () => {
    const tema = instalarTema(false)
    instalarApi({ getEngineStatus: vi.fn().mockResolvedValue({ state: 'ready' }) })

    render(<App />)

    const logo = screen.getByAltText(TEXTOS.logoAlt)
    expect(logo.getAttribute('src')).toContain('logo-fundo-claro')

    act(() => tema.dispararMudanca(true))
    expect(logo.getAttribute('src')).toContain('logo-fundo-escuro')
  })
})

describe('RP-05: botão "Abrir pasta de logs" na tela inicial', () => {
  it('pede ao main para abrir a pasta de logs ao clicar', async () => {
    const { api } = instalarApi()
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: TEXTOS.abrirPastaDeLogs }))

    expect(api.openLogsFolder).toHaveBeenCalledTimes(1)
  })

  it('mostra erro em português quando o main não consegue abrir a pasta', async () => {
    instalarApi({ openLogsFolder: vi.fn().mockRejectedValue(new Error('negado')) })
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: TEXTOS.abrirPastaDeLogs }))

    expect(await screen.findByText(TEXTOS.erroAbrirPastaDeLogs)).toBeTruthy()
  })
})
