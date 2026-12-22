// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { ComentariosPage } from '../../src/renderer/src/features/comments/ComentariosPage'
import { MetricsPage } from '../../src/renderer/src/features/metrics/MetricsPage'
import { SugestoesDePicoPanel } from '../../src/renderer/src/features/settings/SugestoesDePicoPanel'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

const metricas = (titulo: string) => ({
  ultimaColeta: null,
  items: [
    {
      publicacaoId: 1,
      videoId: 'vid1',
      titulo,
      inicio: '2026-11-15',
      fim: '2026-12-14',
      coletadoEm: '2026-12-15T12:00:00Z',
      valores: { views: 1 },
    },
  ],
})

const sugestao = { id: 4, dia: 3, hora: 18, mediaSlot: 1000, mediaCanal: 400, amostras: 3 }

const analise = (tema: string) => ({
  inicio: null,
  fim: null,
  categorias: { critica: 1 },
  temas: [{ tema, mencoes: 2, exemplos: [] }],
  videos: [],
  ultimaColeta: null,
  ultimaAnalise: null,
  analiseSemanal: true,
})

type Mock = ReturnType<typeof vi.fn>

function instalar(api: Record<string, Mock>) {
  window.youchannel = {
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    ...api,
  } as unknown as YouChannelApi
}

/** Motor ainda não pronto nas primeiras chamadas, como na abertura do app. */
function motorDemora(valor: unknown): Mock {
  return vi
    .fn()
    .mockRejectedValueOnce(new Error('o motor ainda não está pronto'))
    .mockRejectedValueOnce(new Error('o motor ainda não está pronto'))
    .mockResolvedValue(valor)
}

const avancar = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'youchannel')
})

const PAINEIS = [
  {
    nome: 'metricas',
    Painel: MetricsPage,
    metodo: 'listarMetricas',
    resposta: metricas,
    erro: TEXTOS.metricas.erroLista,
  },
  {
    nome: 'sugestoes',
    Painel: SugestoesDePicoPanel,
    metodo: 'listarSugestoesPico',
    resposta: (marca: string) => ({
      items: [{ ...sugestao, hora: marca === 'Novo' ? 9 : 18 }],
    }),
    erro: TEXTOS.sugestoesPico.erroLista,
  },
  {
    nome: 'comentarios',
    Painel: ComentariosPage,
    metodo: 'lerAnaliseComentarios',
    resposta: analise,
    erro: TEXTOS.comentarios.erroLista,
  },
]

const marcas: Record<string, [RegExp, RegExp]> = {
  metricas: [/Antigo/, /Novo/],
  sugestoes: [/18:00/, /09:00/],
  comentarios: [/Antigo/, /Novo/],
}

describe.each(PAINEIS)('R13-01: painel de $nome relê o motor', (caso) => {
  const [antigo, novo] = marcas[caso.nome]!

  it('test_r13_01_carrega_quando_o_motor_fica_pronto', async () => {
    instalar({ [caso.metodo]: motorDemora(caso.resposta('Antigo')) })
    render(<caso.Painel />)
    await avancar(0)
    expect(screen.getByRole('alert').textContent).toContain(caso.erro)

    await avancar(10_000)

    expect(screen.getByText(antigo)).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('test_r13_01_resultado_novo_aparece_sozinho', async () => {
    const ler = vi.fn().mockResolvedValue(caso.resposta('Antigo'))
    instalar({ [caso.metodo]: ler })
    render(<caso.Painel />)
    await avancar(0)
    ler.mockResolvedValue(caso.resposta('Novo'))

    await avancar(10_000)

    expect(screen.getByText(novo)).toBeTruthy()
  })

  it('test_r13_01_falha_mantem_o_ultimo_dado_e_permite_tentar_de_novo', async () => {
    const ler = vi.fn().mockResolvedValue(caso.resposta('Antigo'))
    instalar({ [caso.metodo]: ler })
    render(<caso.Painel />)
    await avancar(0)
    ler.mockRejectedValue(new Error('motor'))
    await avancar(10_000)
    expect(screen.getByRole('alert').textContent).toContain(caso.erro)
    expect(screen.getByText(antigo)).toBeTruthy()

    ler.mockResolvedValue(caso.resposta('Novo'))
    fireEvent.click(screen.getByRole('button', { name: 'Tentar de novo' }))
    await avancar(0)

    expect(screen.getByText(novo)).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('test_r13_01_para_de_ler_ao_sair_da_tela', async () => {
    const ler = vi.fn().mockResolvedValue(caso.resposta('Antigo'))
    instalar({ [caso.metodo]: ler })
    const { unmount } = render(<caso.Painel />)
    await avancar(0)
    unmount()

    await avancar(30_000)

    expect(ler).toHaveBeenCalledTimes(1)
  })
})

describe('R13-01: respostas atrasadas e erros de ação', () => {
  it('test_r13_01_leitura_em_andamento_nao_traz_de_volta_a_sugestao_decidida', async () => {
    const ler = vi.fn().mockResolvedValue({ items: [sugestao] })
    instalar({
      listarSugestoesPico: ler,
      decidirSugestaoPico: vi.fn().mockResolvedValue(sugestao),
    })
    render(<SugestoesDePicoPanel />)
    await avancar(0)
    let responder: (valor: unknown) => void = () => {}
    ler.mockReturnValueOnce(new Promise((resolve) => (responder = resolve)))
    ler.mockResolvedValue({ items: [] })
    await avancar(10_000)

    fireEvent.click(screen.getByRole('button', { name: TEXTOS.sugestoesPico.aceitar }))
    await avancar(0)
    await act(async () => responder({ items: [sugestao] }))

    expect(screen.queryByText(/18:00/)).toBeNull()
  })

  it('test_r13_01_resposta_do_periodo_anterior_e_descartada', async () => {
    let responder: (valor: unknown) => void = () => {}
    const ler = vi.fn().mockReturnValueOnce(new Promise((resolve) => (responder = resolve)))
    ler.mockResolvedValue(analise('Novo'))
    instalar({ lerAnaliseComentarios: ler })
    render(<ComentariosPage />)
    fireEvent.change(screen.getByLabelText(TEXTOS.comentarios.inicio), {
      target: { value: '2026-12-01' },
    })
    fireEvent.click(screen.getByText(TEXTOS.comentarios.aplicar))
    await avancar(0)

    await act(async () => responder(analise('Antigo')))

    expect(screen.getByText(/Novo/)).toBeTruthy()
    expect(screen.queryByText(/Antigo/)).toBeNull()
  })

  it('test_r13_01_releitura_nao_apaga_a_falha_de_uma_acao', async () => {
    instalar({
      lerAnaliseComentarios: vi.fn().mockResolvedValue(analise('Antigo')),
      analisarComentarios: vi.fn().mockRejectedValue(new Error('motor')),
    })
    render(<ComentariosPage />)
    await avancar(0)
    fireEvent.click(screen.getByText(TEXTOS.comentarios.analisar))
    await avancar(10_000)

    expect(screen.getByRole('alert').textContent).toBe(TEXTOS.comentarios.erroAnalise)
  })
})
