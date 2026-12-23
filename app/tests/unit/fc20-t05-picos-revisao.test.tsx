// @vitest-environment jsdom
// FC20-T05 (R2-A3, RF-11): salvar ou restaurar a tabela de picos atualiza o horário na Revisão.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { TabelaDePico, YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'
import { TabelaDePicoPanel } from '../../src/renderer/src/features/settings/TabelaDePicoPanel'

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

// Domingo 10:00 e domingo 18:00 em São Paulo.
const PICO_ANTIGO = { momentoUtc: '2030-01-06T13:00:00Z' }
const PICO_NOVO = { momentoUtc: '2030-01-06T21:00:00Z' }

const youtube: TabelaDePico = {
  rede: 'youtube',
  janelas: [{ dia: 6, inicio: 10, fim: 11 }],
  fonte: { titulo: 'Estudo', url: 'https://exemplo.test', periodo: '2026' },
}

async function abrir() {
  let tabela = youtube
  let pico = PICO_ANTIGO
  const trocar = (janelas: TabelaDePico['janelas']) => {
    tabela = { ...youtube, janelas }
    pico = PICO_NOVO
    return Promise.resolve(tabela)
  }
  const lerProximoPico = vi.fn(async () => pico)
  window.youchannel = {
    listarVideos: vi.fn().mockResolvedValue({ items: [item], total: 1 }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    lerRevisao: vi
      .fn()
      .mockResolvedValue({ item, transcript: null, metadata: [], redesDaRegra: ['youtube'] }),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    lerProximoPico,
    lerTabelaDePicos: vi.fn(async () => [tabela]),
    gravarJanelasDePico: vi.fn((_rede: string, janelas: TabelaDePico['janelas']) =>
      trocar(janelas),
    ),
    restaurarPicoPadrao: vi.fn(() => trocar(youtube.janelas)),
  } as unknown as YouChannelApi
  render(
    <>
      <ReviewPage />
      <TabelaDePicoPanel />
    </>,
  )
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await waitFor(() => expect(campoHorario().value).toBe('2030-01-06T10:00'))
  const grupo = within(await screen.findByRole('group', { name: 'YouTube' }))
  return { grupo, lerProximoPico }
}

const campoHorario = () => screen.getByLabelText('Agendar para') as HTMLInputElement
const sugestao = () => screen.getByText(/^Próximo horário sugerido: /).textContent

describe('FC20-T05: a Revisão acompanha a tabela de picos (RF-11)', () => {
  it('rf11_salvar_tabela_atualiza_o_horario_sugerido_na_revisao', async () => {
    const { grupo, lerProximoPico } = await abrir()

    fireEvent.click(grupo.getByRole('button', { name: 'Salvar horários' }))

    await waitFor(() => expect(campoHorario().value).toBe('2030-01-06T18:00'))
    expect(sugestao()).toContain('18:00')
    expect(lerProximoPico).toHaveBeenLastCalledWith('youtube', 7)
  })

  it('rf11_restaurar_tabela_atualiza_o_horario_sugerido_na_revisao', async () => {
    const { grupo } = await abrir()

    fireEvent.click(grupo.getByRole('button', { name: 'Restaurar padrão' }))

    await waitFor(() => expect(campoHorario().value).toBe('2030-01-06T18:00'))
  })

  it('rf11_salvar_tabela_mantem_o_horario_digitado_na_revisao', async () => {
    const { grupo } = await abrir()
    fireEvent.change(campoHorario(), { target: { value: '2030-03-03T15:30' } })

    fireEvent.click(grupo.getByRole('button', { name: 'Salvar horários' }))

    await waitFor(() => expect(sugestao()).toContain('18:00'))
    expect(campoHorario().value).toBe('2030-03-03T15:30')
  })
})
