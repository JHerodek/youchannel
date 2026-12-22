// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { CalendarioPage } from '../../src/renderer/src/features/calendar/CalendarioPage'
import { TEXTOS } from '../../src/renderer/src/lib/strings'
import type { Compromisso, YouChannelApi } from '../../src/shared/ipc'

const base = {
  state: 'ativo',
  kind: 'gravacao' as const,
  allDay: false,
  startsAt: '2026-12-16T12:00:00.000Z',
  endsAt: '2026-12-16T13:00:00.000Z',
  location: '',
  link: '',
  notes: '',
  reminderMinutes: null,
}
const gravar: Compromisso = { ...base, id: 7, title: 'Gravar episódio' }
const reuniao: Compromisso = { ...base, id: 8, title: 'Reunião com parceiro' }

const cancelar = vi.fn()

const botaoCancelar = (titulo: string) =>
  screen.findByRole('button', { name: `Cancelar compromisso: ${titulo}` })
const botao = (name: string) => screen.queryByRole('button', { name })
const itens = () => document.querySelectorAll('[data-compromisso]')

describe('R12-45: cancelar compromisso no item do calendário (RF-30)', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-16T12:00:00Z') })
    cancelar.mockReset().mockResolvedValue({ ...gravar, state: 'cancelado' })
    ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = {
      lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
      listarPublicacoes: vi.fn().mockResolvedValue({ items: [] }),
      listarCompromissos: vi.fn().mockResolvedValue({ items: [gravar, reuniao] }),
      cancelarCompromisso: cancelar,
    } as unknown as YouChannelApi
  })

  afterEach(() => {
    cleanup()
    vi.useRealTimers()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it.each(['semana', 'mes'] as const)(
    'test_r12_45_cancela_em_dois_passos_e_tira_o_item: %s',
    async (modo) => {
      render(<CalendarioPage />)
      fireEvent.click(await screen.findByRole('button', { name: TEXTOS.calendario[modo] }))

      fireEvent.click(await botaoCancelar(gravar.title))
      expect(cancelar).not.toHaveBeenCalled()
      fireEvent.click(screen.getByRole('button', { name: 'Confirmar cancelamento' }))

      await waitFor(() => expect(itens()).toHaveLength(1))
      expect(cancelar).toHaveBeenCalledOnce()
      expect(cancelar).toHaveBeenCalledWith(7)
      expect(screen.queryByText(new RegExp(gravar.title))).toBeNull()
    },
  )

  it('test_r12_45_voltar_nao_cancela', async () => {
    render(<CalendarioPage />)
    fireEvent.click(await botaoCancelar(gravar.title))
    fireEvent.click(screen.getByRole('button', { name: 'Voltar' }))

    expect(cancelar).not.toHaveBeenCalled()
    expect(botao('Confirmar cancelamento')).toBeNull()
    expect(botao(`Cancelar compromisso: ${gravar.title}`)).not.toBeNull()
    expect(itens()).toHaveLength(2)
  })

  it('test_r12_45_fecha_o_formulario_do_compromisso_cancelado', async () => {
    render(<CalendarioPage />)
    fireEvent.click(
      await screen.findByRole('button', { name: TEXTOS.compromissos.editarItem(gravar.title) }),
    )
    fireEvent.click(await botaoCancelar(gravar.title))
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar cancelamento' }))

    await waitFor(() => expect(botao(TEXTOS.compromissos.salvar)).toBeNull())
  })

  it('test_r12_45_cancelar_outro_mantem_o_formulario_aberto', async () => {
    render(<CalendarioPage />)
    fireEvent.click(
      await screen.findByRole('button', { name: TEXTOS.compromissos.editarItem(reuniao.title) }),
    )
    fireEvent.click(await botaoCancelar(gravar.title))
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar cancelamento' }))

    await waitFor(() => expect(itens()).toHaveLength(1))
    expect(botao(TEXTOS.compromissos.salvar)).not.toBeNull()
  })

  it('test_r12_45_erro_mostra_mensagem_e_mantem_o_item', async () => {
    cancelar.mockRejectedValue(new Error('500'))
    render(<CalendarioPage />)
    fireEvent.click(await botaoCancelar(gravar.title))
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar cancelamento' }))

    const alerta = await screen.findByRole('alert')
    expect(alerta.textContent).toBe('Não foi possível cancelar o compromisso. Tente de novo.')
    expect(itens()).toHaveLength(2)
    const item = document.querySelector<HTMLElement>('[data-compromisso="7"]')!
    expect(
      within(item).getByRole('button', { name: `Cancelar compromisso: ${gravar.title}` }),
    ).toBeTruthy()
  })
})
