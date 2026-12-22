// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { PublicacaoResumo, YouChannelApi } from '../../src/shared/ipc'
import { CalendarioPage } from '../../src/renderer/src/features/calendar/CalendarioPage'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'youchannel')
})

// Hoje, no fuso padrão, é 16/12/2026: a semana mostrada começa em 14/12.
const AGORA = new Date('2026-12-16T15:00:00Z')

const agendada: PublicacaoResumo = {
  id: 7,
  itemId: 1,
  itemName: 'video.mp4',
  accountId: 1,
  accountName: 'Conta de teste',
  network: 'youtube',
  state: 'agendado',
  scheduledFor: '2026-12-17T18:00:00Z',
  externalId: null,
  url: null,
}

function instalar(overrides: Partial<YouChannelApi> = {}) {
  const api = {
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    listarPublicacoes: vi.fn().mockResolvedValue({ items: [agendada], total: 1 }),
    reagendarPublicacao: vi.fn(async (id: number, quando: string) => ({
      ...agendada,
      id,
      scheduledFor: quando,
    })),
    cancelarPublicacao: vi.fn(async (id: number) => ({ ...agendada, id, state: 'cancelado' })),
    publicarAgora: vi.fn(async (id: number) => ({ ...agendada, id, state: 'agendado' })),
    remarcarParaProximoPico: vi.fn(async (id: number) => ({
      ...agendada,
      id,
      scheduledFor: '2026-12-18T21:00:00Z',
    })),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

describe('Calendário (RF-13)', () => {
  it('rf13_reagendar_no_calendario: mudar a data de um item reagenda com a mesma hora local', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(AGORA)
    const api = instalar()
    render(<CalendarioPage />)

    const data = await screen.findByLabelText('Nova data')
    expect((data as HTMLInputElement).value).toBe('2026-12-17')
    fireEvent.change(data, { target: { value: '2026-12-18' } })

    await waitFor(() =>
      expect(api.reagendarPublicacao).toHaveBeenCalledWith(7, '2026-12-18T18:00:00.000Z'),
    )
  })

  it('rf13_arrastar_para_outro_dia_reagenda_mantendo_a_hora', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(AGORA)
    const api = instalar()
    const { container } = render(<CalendarioPage />)
    await screen.findByLabelText('Nova data')

    const item = screen.getByText(/15:00 · YouTube/).closest('li') as HTMLElement
    const destino = container.querySelector('[data-dia="2026-12-19"]') as HTMLElement
    fireEvent.dragStart(item)
    fireEvent.drop(destino)

    await waitFor(() =>
      expect(api.reagendarPublicacao).toHaveBeenCalledWith(7, '2026-12-19T18:00:00.000Z'),
    )
  })

  it('rf13_lista_cancela_publicacao_agendada', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(AGORA)
    const api = instalar()
    render(<CalendarioPage />)
    await screen.findByLabelText('Nova data')

    fireEvent.click(screen.getByRole('button', { name: 'Lista' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Cancelar publicação' }))

    await waitFor(() => expect(api.cancelarPublicacao).toHaveBeenCalledWith(7))
    await waitFor(() =>
      expect(
        screen.getAllByRole('listitem').some((li) => li.textContent?.includes('Cancelado')),
      ).toBe(true),
    )
  })

  it('rf14_historico_mostra_tentativas_erro_id_final_e_job', async () => {
    instalar({
      buscarPublicacao: vi.fn().mockResolvedValue({
        ...agendada,
        externalId: 'vid-9',
        attempts: [
          {
            startedAt: '2026-12-16T15:00:00Z',
            finishedAt: '2026-12-16T15:00:02Z',
            result: 'aguardando_quota',
            errorCode: 'quota',
            errorMessage: 'Cota diária excedida',
          },
        ],
        jobs: [{ id: 4, state: 'falhou', attempts: 3, error: 'rede recusou' }],
      }),
    })
    render(<CalendarioPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Lista' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Ver histórico' }))

    expect(await screen.findByText('Cota diária excedida')).toBeTruthy()
    expect(screen.getByText(/Tentativa 1 · Aguardando quota/)).toBeTruthy()
    expect(screen.getByText(/ID na rede: vid-9/)).toBeTruthy()
    expect(screen.getByText(/Job 4 · .* · 3 tentativas · rede recusou/)).toBeTruthy()
  })

  it('rf13_publicacao_publicada_nao_pode_ser_reagendada_nem_cancelada', async () => {
    instalar({
      listarPublicacoes: vi.fn().mockResolvedValue({
        items: [{ ...agendada, state: 'publicado' }],
        total: 1,
      }),
    })
    render(<CalendarioPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Lista' }))

    expect(screen.queryByRole('button', { name: 'Cancelar publicação' })).toBeNull()
  })

  it('mostra erro quando o motor recusa o reagendamento e mantém a data antiga', async () => {
    instalar({ reagendarPublicacao: vi.fn().mockRejectedValue(new Error('409')) })
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(AGORA)
    render(<CalendarioPage />)

    fireEvent.change(await screen.findByLabelText('Nova data'), {
      target: { value: '2026-12-18' },
    })

    expect((await screen.findByRole('alert')).textContent).toContain(
      'Não foi possível concluir a ação',
    )
    expect((screen.getByLabelText('Nova data') as HTMLInputElement).value).toBe('2026-12-17')
  })

  it('fc1_t10_lista_publicar_agora_e_remarcar_para_o_proximo_pico', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(AGORA)
    const api = instalar()
    render(<CalendarioPage />)
    await screen.findByLabelText('Nova data')

    fireEvent.click(screen.getByRole('button', { name: 'Lista' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Publicar agora' }))
    await waitFor(() => expect(api.publicarAgora).toHaveBeenCalledWith(7))

    fireEvent.click(screen.getByRole('button', { name: 'Remarcar para o próximo pico' }))
    await waitFor(() => expect(api.remarcarParaProximoPico).toHaveBeenCalledWith(7))
  })

  it('r11-7-calendario-mostra-o-motivo-quando-o-horario-ja-passou', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(AGORA)
    instalar({
      reagendarPublicacao: vi
        .fn()
        .mockRejectedValue(
          new Error(
            "Error invoking remote method 'publications:reschedule': EngineRequestError: o motor respondeu HTTP 422: o horário escolhido já passou",
          ),
        ),
    })
    render(<CalendarioPage />)

    fireEvent.change(await screen.findByLabelText('Nova data'), {
      target: { value: '2026-12-15' },
    })

    expect((await screen.findByRole('alert')).textContent).toContain(
      'o horário escolhido já passou',
    )
    expect((screen.getByLabelText('Nova data') as HTMLInputElement).value).toBe('2026-12-17')
  })
})
