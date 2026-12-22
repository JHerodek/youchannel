// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'
import { SettingsPage } from '../../src/renderer/src/features/settings/SettingsPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const item = (id: number) => ({
  id,
  sourcePath: `C:/videos/aula${id}.mp4`,
  state: 'transcrito',
  durationMs: 2000,
  approvedAt: null,
  scheduledFor: null,
})

const revisao = (id: number, title = `Aula ${id}`) => ({
  item: item(id),
  transcript: null,
  redesDaRegra: ['youtube'],
  metadata: [
    {
      network: 'youtube',
      title,
      description: '',
      hashtags: [],
      tags: [],
      adjusted: false,
      limits: null,
    },
  ],
})

/** Promessa que o teste resolve quando quiser: a resposta atrasada do motor. */
function adiada<T>() {
  let resolver!: (valor: T) => void
  const promessa = new Promise<T>((resolve) => {
    resolver = resolve
  })
  return { promessa, resolver }
}

const pico = (momentoUtc: string | null, fuso = 'America/Sao_Paulo') => ({
  rede: 'youtube',
  fuso,
  momentoUtc,
})

function instalar(overrides: Record<string, unknown> = {}) {
  const api = {
    listarVideos: vi.fn().mockResolvedValue({ items: [item(1), item(2)], total: 2 }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    lerRevisao: vi.fn(async (id: number) => revisao(id)),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    lerProximoPico: vi.fn().mockResolvedValue(pico(null)),
    editarMetadados: vi.fn(async (id: number, _rede: string, edicao: { title: string }) =>
      revisao(id, edicao.title),
    ),
    aprovarRevisao: vi.fn(async (id: number) => ({
      ...revisao(id),
      item: { ...item(id), state: 'aprovado' },
    })),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

async function abrir(id: number): Promise<void> {
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: String(id) } })
}

const campoHorario = () => screen.getByLabelText('Agendar para') as HTMLInputElement
const botaoAprovar = () =>
  screen.getByRole('button', { name: 'Aprovar e agendar' }) as HTMLButtonElement

describe('R12-47 A: resposta atrasada não sobrescreve', () => {
  it('test_r12_47_a_sugestao_atrasada_nao_troca_o_horario_digitado', async () => {
    const sugestao = adiada<ReturnType<typeof pico>>()
    instalar({ lerProximoPico: vi.fn().mockReturnValue(sugestao.promessa) })
    render(<ReviewPage />)
    await abrir(1)
    fireEvent.change(await screen.findByLabelText('Agendar para'), {
      target: { value: '2030-01-01T10:00' },
    })

    await act(async () => sugestao.resolver(pico('2030-02-02T12:00:00Z')))

    expect(campoHorario().value).toBe('2030-01-01T10:00')
  })

  it('test_r12_47_a_sugestao_do_video_anterior_e_descartada', async () => {
    const doPrimeiro = adiada<ReturnType<typeof pico>>()
    const api = instalar({
      lerProximoPico: vi.fn((_rede: string, id: number) =>
        id === 1 ? doPrimeiro.promessa : Promise.resolve(pico(null)),
      ),
    })
    render(<ReviewPage />)
    await abrir(1)
    await waitFor(() => expect(api.lerProximoPico).toHaveBeenCalledWith('youtube', 1))
    await abrir(2)
    await screen.findByDisplayValue('Aula 2')

    await act(async () => doPrimeiro.resolver(pico('2030-02-02T12:00:00Z')))

    expect(campoHorario().value).toBe('')
    expect(screen.queryByText(/Próximo horário sugerido/)).toBeNull()
  })

  it('test_r12_47_a_revisao_miniaturas_e_etapas_do_video_anterior_sao_descartadas', async () => {
    const revisaoDoPrimeiro = adiada<ReturnType<typeof revisao>>()
    const miniaturasDoSegundo = adiada<{ items: unknown[] }>()
    const api = instalar({
      lerRevisao: vi.fn((id: number) =>
        id === 1 ? revisaoDoPrimeiro.promessa : Promise.resolve(revisao(id)),
      ),
      listarMiniaturas: vi.fn((id: number) =>
        id === 2 ? miniaturasDoSegundo.promessa : Promise.resolve({ items: [] }),
      ),
    })
    render(<ReviewPage />)
    await abrir(1)
    await abrir(2)
    await screen.findByDisplayValue('Aula 2')

    await act(async () => revisaoDoPrimeiro.resolver(revisao(1)))

    expect(screen.queryByDisplayValue('Aula 1')).toBeNull()
    expect(screen.getByDisplayValue('Aula 2')).toBeTruthy()
    expect(api.listarMiniaturas).not.toHaveBeenCalledWith(1)
  })
})

describe('R12-47 B: um só fuso, o das Configurações', () => {
  it('test_r12_47_b_releitura_do_fuso_sem_aprovar_antes_de_ler', async () => {
    const lerConfiguracoes = vi
      .fn()
      .mockRejectedValueOnce(new Error('motor não está pronto'))
      .mockResolvedValue({ values: { timezone: 'Europe/Lisbon' } })
    const api = instalar({
      lerConfiguracoes,
      lerProximoPico: vi.fn().mockResolvedValue(pico('2030-07-01T18:00:00Z', 'America/Sao_Paulo')),
    })
    render(<ReviewPage />)
    await abrir(1)
    await screen.findByLabelText('Agendar para')
    expect(botaoAprovar().disabled).toBe(true)

    // 18:00Z são 19:00 em Lisboa (verão): sugestão e aprovação usam o mesmo fuso.
    await waitFor(() => expect(campoHorario().value).toBe('2030-07-01T19:00'), { timeout: 3000 })
    fireEvent.click(botaoAprovar())

    await waitFor(() =>
      expect(api.aprovarRevisao).toHaveBeenCalledWith(1, '2030-07-01T18:00:00.000Z'),
    )
  })

  it('test_r12_47_b_fuso_relido_quando_as_configuracoes_sao_salvas', async () => {
    const valores = { timezone: 'America/Sao_Paulo' }
    const api = instalar({
      lerConfiguracoes: vi.fn(async () => ({ values: { ...valores } })),
      gravarConfiguracoes: vi.fn(async (mudancas: { timezone: string }) => {
        valores.timezone = mudancas.timezone
        return { values: { ...valores } }
      }),
      statusAgendaGoogle: vi.fn().mockResolvedValue({ sync: 'tudo' }),
    })
    render(
      <>
        <ReviewPage />
        <SettingsPage />
      </>,
    )
    await abrir(1)
    fireEvent.change(await screen.findByLabelText('Agendar para'), {
      target: { value: '2030-07-01T19:00' },
    })

    fireEvent.change(await screen.findByLabelText('Fuso horário'), {
      target: { value: 'Europe/Lisbon' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar configurações' }))
    await screen.findByText('Configurações salvas.')
    await waitFor(() => expect(botaoAprovar().disabled).toBe(false))
    fireEvent.click(botaoAprovar())

    await waitFor(() =>
      expect(api.aprovarRevisao).toHaveBeenCalledWith(1, '2030-07-01T18:00:00.000Z'),
    )
  })
})

describe('R12-47 C: salvar e depois aprovar', () => {
  async function editaEAprova(): Promise<void> {
    render(<ReviewPage />)
    await abrir(1)
    fireEvent.change(await screen.findByLabelText('Título'), {
      target: { value: 'Aula editada' },
    })
    fireEvent.change(campoHorario(), { target: { value: '2030-01-01T10:00' } })
    await waitFor(() => expect(botaoAprovar().disabled).toBe(false))
    fireEvent.click(botaoAprovar())
  }

  it('test_r12_47_c_salva_a_edicao_pendente_antes_de_aprovar', async () => {
    const api = instalar()

    await editaEAprova()

    await waitFor(() => expect(api.aprovarRevisao).toHaveBeenCalled())
    expect(api.editarMetadados).toHaveBeenCalledWith(
      1,
      'youtube',
      expect.objectContaining({ title: 'Aula editada' }),
    )
    expect(api.editarMetadados.mock.invocationCallOrder[0]!).toBeLessThan(
      api.aprovarRevisao.mock.invocationCallOrder[0]!,
    )
  })

  it('test_r12_47_c_nao_aprova_se_o_salvamento_falhar', async () => {
    const api = instalar({
      editarMetadados: vi.fn().mockRejectedValue(new Error('falhou')),
    })

    await editaEAprova()

    expect((await screen.findByRole('alert')).textContent).toContain('Não foi possível')
    expect(api.aprovarRevisao).not.toHaveBeenCalled()
    expect(screen.getByDisplayValue('Aula editada')).toBeTruthy()
  })

  it('test_r12_47_c_nao_aprova_com_edicao_pendente_que_nao_da_para_salvar', async () => {
    const api = instalar()
    render(<ReviewPage />)
    await abrir(1)
    fireEvent.change(await screen.findByLabelText('Título'), { target: { value: '  ' } })
    fireEvent.change(campoHorario(), { target: { value: '2030-01-01T10:00' } })
    await waitFor(() => expect(botaoAprovar().disabled).toBe(false))

    fireEvent.click(botaoAprovar())

    expect((await screen.findByRole('alert')).textContent).toContain('Não foi aprovado')
    expect(api.editarMetadados).not.toHaveBeenCalled()
    expect(api.aprovarRevisao).not.toHaveBeenCalled()
  })
})
