// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { RevisaoDoVideo, YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const revisao = (sobrescrita: Partial<RevisaoDoVideo['item']> = {}): RevisaoDoVideo => ({
  item: {
    id: 7,
    sourcePath: 'C:/videos/aula.mp4',
    state: 'transcrito',
    durationMs: 2000,
    approvedAt: null,
    scheduledFor: null,
    ...sobrescrita,
  },
  transcript: { language: 'pt', text: 'olá mundo' },
  redesDaRegra: ['youtube'],
  metadata: [
    {
      network: 'youtube',
      title: 'Aula 1',
      description: 'Descrição',
      hashtags: ['#aula'],
      tags: ['aula'],
      adjusted: false,
      limits: {
        titleMax: 100,
        descriptionMax: 5000,
        tagsTotalMax: 500,
        tagMax: 30,
        forbiddenChars: '<>',
        hashtagsMax: 60,
        mentionsMax: null,
        descriptionUtf16: false,
      },
    },
  ],
})

function instalar(overrides: Partial<YouChannelApi> = {}) {
  const api = {
    listarVideos: vi.fn().mockResolvedValue({
      items: [
        {
          id: 7,
          sourcePath: 'C:/videos/aula.mp4',
          state: 'transcrito',
          durationMs: 2000,
          scheduledFor: null,
        },
      ],
      total: 1,
    }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: {} }),
    lerRevisao: vi.fn().mockResolvedValue(revisao()),
    editarMetadados: vi.fn(),
    aprovarRevisao: vi
      .fn()
      .mockResolvedValue(revisao({ state: 'aprovado', scheduledFor: '2026-12-20T13:30:00Z' })),
    descartarRevisao: vi.fn().mockResolvedValue(revisao({ state: 'descartado' })),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    escolherMiniatura: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    salvarEtapas: vi.fn().mockResolvedValue({}),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

async function abrirVideo() {
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await screen.findByText('Metadados por rede')
}

describe('tela Revisão (RF-05, RN-03)', () => {
  it('fc2_t05_sugere_o_proximo_pico_da_primeira_rede_da_regra', async () => {
    const api = instalar({
      lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
      lerProximoPico: vi.fn().mockResolvedValue({
        rede: 'youtube',
        fuso: 'America/Sao_Paulo',
        momentoUtc: '2026-12-22T22:00:00Z',
      }),
    })
    await abrirVideo()
    await waitFor(() => expect(api.lerProximoPico).toHaveBeenCalledWith('youtube', 7))
    const sugestao = await screen.findByText(/Próximo horário sugerido/)
    expect(sugestao.textContent).toContain('22/12/2026')
    await waitFor(() =>
      expect((screen.getByLabelText('Agendar para') as HTMLInputElement).value).toBe(
        '2026-12-22T19:00',
      ),
    )
  })

  it('fc3_t03_sugere_o_pico_da_rede_da_regra_e_nao_da_ordem_dos_metadados', async () => {
    const base = revisao()
    const lerRevisao = vi.fn().mockResolvedValue({
      ...base,
      metadata: [
        { ...base.metadata[0], network: 'instagram' },
        base.metadata[0],
        { ...base.metadata[0], network: 'tiktok' },
      ],
    })
    const api = instalar({
      lerRevisao,
      lerProximoPico: vi.fn().mockResolvedValue({
        rede: 'youtube',
        fuso: 'America/Sao_Paulo',
        momentoUtc: '2026-12-22T22:00:00Z',
      }),
    })
    render(<ReviewPage />)
    const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
    fireEvent.change(seletor, { target: { value: '7' } })
    await screen.findByText(/Próximo horário sugerido/)
    expect(api.lerProximoPico).toHaveBeenCalledTimes(1)
    expect(api.lerProximoPico).toHaveBeenCalledWith('youtube', 7)
  })

  it('fc2_t05_sem_pico_o_horario_inicial_fica_vazio', async () => {
    instalar({
      lerProximoPico: vi
        .fn()
        .mockResolvedValue({ rede: 'youtube', fuso: 'America/Sao_Paulo', momentoUtc: null }),
    })
    await abrirVideo()
    expect((screen.getByLabelText('Agendar para') as HTMLInputElement).value).toBe('')
    expect(screen.queryByText(/Próximo horário sugerido/)).toBeNull()
  })

  it('fc1_t13_aprova_no_fuso_das_configuracoes', async () => {
    const api = instalar({
      lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'Asia/Tokyo' } }),
    })
    await abrirVideo()
    await waitFor(() => expect(api.lerConfiguracoes).toHaveBeenCalled())
    fireEvent.change(screen.getByLabelText('Agendar para'), {
      target: { value: '2026-12-20T10:30' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Aprovar e agendar' }))
    await waitFor(() =>
      expect(api.aprovarRevisao).toHaveBeenCalledWith(7, '2026-12-20T01:30:00.000Z'),
    )
  })

  it('fc1_t25_aprovar_sem_conta_avisa_a_rede_e_o_caminho', async () => {
    const api = instalar({
      aprovarRevisao: vi.fn().mockResolvedValue({
        ...revisao({ state: 'aprovado', scheduledFor: '2026-12-20T13:30:00Z' }),
        redesSemConta: ['youtube', 'instagram'],
      }),
    })
    await abrirVideo()
    fireEvent.change(screen.getByLabelText('Agendar para'), {
      target: { value: '2026-12-20T10:30' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Aprovar e agendar' }))
    await waitFor(() => expect(api.aprovarRevisao).toHaveBeenCalled())
    const aviso = await screen.findByRole('status')
    expect(aviso.textContent).toContain('YouTube')
    expect(aviso.textContent).toContain('Instagram Reels')
    expect(aviso.textContent).toContain('Contas')
  })

  it('fc4_t06_item_aprovado_agenda_as_redes_que_faltam', async () => {
    const aprovado = {
      ...revisao({ state: 'aprovado', scheduledFor: '2026-12-20T13:30:00Z' }),
      redesAAgendar: ['instagram'],
    }
    const api = instalar({
      lerRevisao: vi.fn().mockResolvedValue(aprovado),
      agendarRedesFaltantes: vi
        .fn()
        .mockResolvedValue({ ...aprovado, redesAAgendar: [], redesSemConta: [] }),
    })
    await abrirVideo()
    fireEvent.change(screen.getByLabelText('Agendar para'), {
      target: { value: '2026-12-20T10:30' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Agendar nas redes que faltam' }))
    await waitFor(() =>
      expect(api.agendarRedesFaltantes).toHaveBeenCalledWith(7, expect.stringMatching(/Z$/)),
    )
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Agendar nas redes que faltam' })).toBeNull(),
    )
  })

  it('test_r5_a3_botao_faltantes_desabilita_durante_o_envio', async () => {
    const aprovado = {
      ...revisao({ state: 'aprovado', scheduledFor: '2026-12-20T13:30:00Z' }),
      redesAAgendar: ['instagram'],
    }
    let concluir: (valor: unknown) => void = () => undefined
    const api = instalar({
      lerRevisao: vi.fn().mockResolvedValue(aprovado),
      agendarRedesFaltantes: vi.fn().mockReturnValue(
        new Promise((resolver) => {
          concluir = resolver
        }),
      ),
    })
    await abrirVideo()
    fireEvent.change(screen.getByLabelText('Agendar para'), {
      target: { value: '2026-12-20T10:30' },
    })
    const botao = screen.getByRole('button', { name: 'Agendar nas redes que faltam' })
    fireEvent.click(botao)
    await waitFor(() => expect((botao as HTMLButtonElement).disabled).toBe(true))
    fireEvent.click(botao)
    expect(api.agendarRedesFaltantes).toHaveBeenCalledTimes(1)
    concluir({ ...aprovado, redesAAgendar: [], redesSemConta: [] })
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Agendar nas redes que faltam' })).toBeNull(),
    )
  })

  it('fc4_t06_sem_redes_a_agendar_nao_mostra_a_acao', async () => {
    instalar({
      lerRevisao: vi.fn().mockResolvedValue(revisao({ state: 'aprovado' })),
    })
    await abrirVideo()
    expect(screen.queryByRole('button', { name: 'Agendar nas redes que faltam' })).toBeNull()
  })

  it('rf05_editar_e_aprovar: edita o título e aprova com o horário escolhido', async () => {
    const api = instalar({
      editarMetadados: vi.fn().mockResolvedValue(revisao()),
    })
    await abrirVideo()

    fireEvent.change(screen.getByLabelText('Título'), { target: { value: 'Aula editada' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar metadados' }))
    await waitFor(() =>
      expect(api.editarMetadados).toHaveBeenCalledWith(
        7,
        'youtube',
        expect.objectContaining({ title: 'Aula editada' }),
      ),
    )

    fireEvent.change(screen.getByLabelText('Agendar para'), {
      target: { value: '2026-12-20T10:30' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Aprovar e agendar' }))
    await waitFor(() =>
      expect(api.aprovarRevisao).toHaveBeenCalledWith(7, expect.stringMatching(/Z$/)),
    )
  })

  it('rn03_sem_aprovacao_nao_agenda: sem horário o botão fica desligado e nada é enviado', async () => {
    const api = instalar()
    await abrirVideo()

    const aprovar = screen.getByRole('button', { name: 'Aprovar e agendar' })
    expect(aprovar.hasAttribute('disabled')).toBe(true)
    fireEvent.click(aprovar)
    expect(api.aprovarRevisao).not.toHaveBeenCalled()
  })

  it('rn04_contador_desliga_salvar_quando_passa_do_limite', async () => {
    instalar()
    await abrirVideo()

    fireEvent.change(screen.getByLabelText('Título'), { target: { value: 'x'.repeat(101) } })
    expect(screen.getByRole('button', { name: 'Salvar metadados' }).hasAttribute('disabled')).toBe(
      true,
    )
    expect(screen.getByText('Passa do limite da rede. Encurte antes de salvar.')).toBeTruthy()
  })

  it('r10_7_botoes_ficam_desabilitados_durante_a_aprovacao', async () => {
    const api = instalar({ aprovarRevisao: vi.fn(() => new Promise<never>(() => {})) })
    await abrirVideo()
    fireEvent.change(screen.getByLabelText(/agendar/i, { selector: 'input' }), {
      target: { value: '2027-12-19T22:30' },
    })

    const aprovar = screen.getByRole('button', { name: 'Aprovar e agendar' })
    fireEvent.click(aprovar)
    fireEvent.click(aprovar)

    expect(aprovar.hasAttribute('disabled')).toBe(true)
    expect(screen.getByRole('button', { name: 'Descartar' }).hasAttribute('disabled')).toBe(true)
    expect(api.aprovarRevisao).toHaveBeenCalledTimes(1)
  })

  it('rf05_descartar_chama_o_motor_e_mostra_o_novo_estado', async () => {
    const api = instalar()
    await abrirVideo()

    fireEvent.click(screen.getByRole('button', { name: 'Descartar' }))
    await screen.findByText('Descartado')
    expect(api.descartarRevisao).toHaveBeenCalledWith(7)
  })

  it('mostra erro quando o motor recusa a edição', async () => {
    instalar({ editarMetadados: vi.fn().mockRejectedValue(new Error('422')) })
    await abrirVideo()

    fireEvent.click(screen.getByRole('button', { name: 'Salvar metadados' }))
    expect(await screen.findByRole('alert')).toBeTruthy()
  })

  it('fc2_t07_o_422_mostra_o_motivo_do_motor', async () => {
    instalar({
      editarMetadados: vi
        .fn()
        .mockRejectedValue(
          new Error(
            "Error invoking remote method 'review:edit-metadata': EngineRequestError: o motor respondeu HTTP 422: hashtags: reduzidas a 30",
          ),
        ),
    })
    await abrirVideo()
    fireEvent.click(screen.getByRole('button', { name: 'Salvar metadados' }))
    const alerta = await screen.findByRole('alert')
    expect(alerta.textContent).toContain('hashtags: reduzidas a 30')
  })

  it('fc2_t07_o_contador_da_descricao_soma_as_hashtags', async () => {
    instalar()
    await abrirVideo()
    // 'Descrição' (9) + espaço + '#aula' (5) = 15 caracteres
    expect(screen.getByText('15 de 5000 caracteres')).toBeTruthy()
  })
})
