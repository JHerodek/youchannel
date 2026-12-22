// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { PublicacaoResumo, YouChannelApi } from '../../src/shared/ipc'
import { CalendarioPage } from '../../src/renderer/src/features/calendar/CalendarioPage'
import { INTERVALO_FILA_MS } from '../../src/renderer/src/features/queue/QueuePage'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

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

const lista = (...items: PublicacaoResumo[]) => ({ items, total: items.length })

function instalar(overrides: Record<string, ReturnType<typeof vi.fn>> = {}) {
  const api: Record<string, ReturnType<typeof vi.fn>> = {
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    listarPublicacoes: vi.fn().mockResolvedValue(lista(agendada)),
    listarCompromissos: vi.fn().mockResolvedValue({ items: [] }),
    reagendarPublicacao: vi.fn(),
  }
  Object.assign(api, overrides)
  window.youchannel = api as unknown as YouChannelApi
  return api
}

const avancar = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

beforeEach(() => {
  vi.useFakeTimers({ now: AGORA })
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'youchannel')
})

describe('Calendário: consulta periódica (RF-13, R12-46)', () => {
  it('test_r12_46_publicacao_aprovada_depois_aparece_sem_recarregar', async () => {
    const api = instalar()
    api.listarPublicacoes.mockResolvedValueOnce(lista())
    render(<CalendarioPage />)
    await avancar(0)
    expect(screen.queryByLabelText('Nova data')).toBeNull()

    await avancar(INTERVALO_FILA_MS)

    expect(screen.queryByLabelText('Nova data')).not.toBeNull()
  })

  it('test_r12_46_cancelamento_feito_fora_da_tela_aparece_sem_recarregar', async () => {
    const api = instalar()
    render(<CalendarioPage />)
    await avancar(0)
    expect(screen.getByText(/15:00 · YouTube · Agendado/)).toBeTruthy()
    api.listarPublicacoes.mockResolvedValue(lista({ ...agendada, state: 'cancelado' }))

    await avancar(INTERVALO_FILA_MS)

    expect(screen.getByText(/15:00 · YouTube · Cancelado/)).toBeTruthy()
  })

  it('test_r12_46_consulta_nao_apaga_o_motivo_de_uma_acao_recusada', async () => {
    instalar({ reagendarPublicacao: vi.fn().mockRejectedValue(new Error('qualquer')) })
    render(<CalendarioPage />)
    await avancar(0)
    fireEvent.change(screen.getByLabelText('Nova data'), { target: { value: '2026-12-18' } })
    await avancar(0)

    await avancar(INTERVALO_FILA_MS * 2)

    expect(screen.getByRole('alert').textContent).toBe(TEXTOS.calendario.erroAcao)
  })

  it('test_r12_46_falha_de_uma_consulta_mantem_o_que_ja_estava_na_tela', async () => {
    const compromisso = {
      id: 3,
      title: 'Gravar piloto',
      state: 'ativo',
      kind: 'gravacao',
      startsAt: '2026-12-17T12:00:00Z',
      allDay: false,
    }
    const api = instalar({
      listarCompromissos: vi.fn().mockResolvedValue({ items: [compromisso] }),
    })
    render(<CalendarioPage />)
    await avancar(0)
    api.listarCompromissos!.mockRejectedValue(new Error('motor'))
    await avancar(INTERVALO_FILA_MS)
    expect(screen.getByText(/Gravar piloto/)).toBeTruthy()

    api.listarPublicacoes.mockRejectedValueOnce(new Error('motor'))
    await avancar(INTERVALO_FILA_MS)
    expect(screen.getByRole('alert').textContent).toBe(TEXTOS.calendario.erroLista)
    expect(screen.getByLabelText('Nova data')).toBeTruthy()

    await avancar(INTERVALO_FILA_MS)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('test_r12_46_para_de_consultar_ao_sair_da_tela', async () => {
    const api = instalar()
    const { unmount } = render(<CalendarioPage />)
    await avancar(0)
    unmount()
    const chamadas = api.listarPublicacoes.mock.calls.length

    await avancar(INTERVALO_FILA_MS * 3)

    expect(api.listarPublicacoes.mock.calls.length).toBe(chamadas)
  })

  it('test_r12_46_consulta_em_andamento_nao_traz_de_volta_o_compromisso_cancelado', async () => {
    const compromisso = {
      id: 3,
      title: 'Gravar piloto',
      state: 'ativo',
      kind: 'gravacao',
      startsAt: '2026-12-17T12:00:00Z',
      allDay: false,
    }
    const api = instalar({
      listarCompromissos: vi.fn().mockResolvedValue({ items: [compromisso] }),
      cancelarCompromisso: vi.fn().mockResolvedValue({ ...compromisso, state: 'cancelado' }),
    })
    render(<CalendarioPage />)
    await avancar(0)
    let responder: (valor: unknown) => void = () => {}
    api.listarCompromissos!.mockReturnValueOnce(new Promise((resolve) => (responder = resolve)))
    api.listarCompromissos!.mockResolvedValue({ items: [] })
    await avancar(INTERVALO_FILA_MS)

    fireEvent.click(screen.getByRole('button', { name: 'Cancelar compromisso: Gravar piloto' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar cancelamento' }))
    await avancar(0)
    await act(async () => responder({ items: [compromisso] }))

    expect(screen.queryByText(/Gravar piloto/)).toBeNull()
  })

  it('test_r12_46_consulta_em_andamento_nao_desfaz_o_cancelamento_da_publicacao', async () => {
    const api = instalar({
      cancelarPublicacao: vi.fn().mockResolvedValue({ ...agendada, state: 'cancelado' }),
    })
    render(<CalendarioPage />)
    await avancar(0)
    let responder: (valor: unknown) => void = () => {}
    api.listarPublicacoes!.mockReturnValueOnce(new Promise((resolve) => (responder = resolve)))
    api.listarPublicacoes!.mockResolvedValue(lista({ ...agendada, state: 'cancelado' }))
    await avancar(INTERVALO_FILA_MS)

    fireEvent.click(screen.getByRole('button', { name: TEXTOS.calendario.lista }))
    fireEvent.click(screen.getByRole('button', { name: TEXTOS.calendario.cancelar }))
    await avancar(0)
    await act(async () => responder(lista(agendada)))

    expect(screen.queryByRole('button', { name: TEXTOS.calendario.cancelar })).toBeNull()
  })

  it('test_r12_46_consulta_nao_apaga_a_falha_ao_cancelar_compromisso', async () => {
    const compromisso = {
      id: 3,
      title: 'Gravar piloto',
      state: 'ativo',
      kind: 'gravacao',
      startsAt: '2026-12-17T12:00:00Z',
      allDay: false,
    }
    instalar({
      listarCompromissos: vi.fn().mockResolvedValue({ items: [compromisso] }),
      cancelarCompromisso: vi.fn().mockRejectedValue(new Error('500')),
    })
    render(<CalendarioPage />)
    await avancar(0)
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar compromisso: Gravar piloto' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar cancelamento' }))
    await avancar(0)

    await avancar(INTERVALO_FILA_MS * 2)

    expect(screen.getByRole('alert').textContent).toBe(TEXTOS.compromissos.erroCancelar)
  })
})
