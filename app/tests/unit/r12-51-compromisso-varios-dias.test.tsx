// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { compromissosDoDia } from '../../src/renderer/src/features/appointments/compromissosLogica'
import { CalendarioPage } from '../../src/renderer/src/features/calendar/CalendarioPage'
import { TEXTOS } from '../../src/renderer/src/lib/strings'
import type { Compromisso, YouChannelApi } from '../../src/shared/ipc'

const FUSO = 'America/Sao_Paulo'

function compromisso(overrides: Partial<Compromisso>): Compromisso {
  return {
    id: 1,
    kind: 'gravacao',
    title: 'Viagem',
    allDay: true,
    // Sexta 15/01 a terça 19/01/2027 (o fim é a meia-noite de quarta em Brasília).
    startsAt: '2027-01-15T03:00:00.000Z',
    endsAt: '2027-01-20T03:00:00.000Z',
    location: null,
    link: null,
    notes: null,
    reminderMinutes: null,
    state: 'ativo',
    ...overrides,
  }
}

const dias = (c: Compromisso, fuso = FUSO) => [...compromissosDoDia([c], fuso, '').keys()]

describe('R12-51: compromisso aparece em todos os dias do período (RF-30)', () => {
  it('test_r12_51_dia_inteiro_de_varios_dias', () => {
    expect(dias(compromisso({}))).toEqual([
      '2027-01-15',
      '2027-01-16',
      '2027-01-17',
      '2027-01-18',
      '2027-01-19',
    ])
  })

  it('test_r12_51_dia_inteiro_de_um_dia_so', () => {
    expect(dias(compromisso({ endsAt: '2027-01-16T03:00:00.000Z' }))).toEqual(['2027-01-15'])
  })

  it('test_r12_51_com_horario_dentro_de_um_dia', () => {
    const c = compromisso({
      allDay: false,
      startsAt: '2027-01-15T12:00:00.000Z',
      endsAt: '2027-01-15T13:00:00.000Z',
    })
    expect(dias(c)).toEqual(['2027-01-15'])
  })

  it('test_r12_51_com_horario_atravessando_dias', () => {
    const c = compromisso({
      allDay: false,
      startsAt: '2027-01-31T12:00:00.000Z',
      endsAt: '2027-02-02T13:00:00.000Z',
    })
    expect(dias(c)).toEqual(['2027-01-31', '2027-02-01', '2027-02-02'])
  })

  it('test_r12_51_fim_a_meia_noite_nao_entra_no_dia_do_fim', () => {
    const c = compromisso({
      allDay: false,
      startsAt: '2027-01-16T01:00:00.000Z', // 15/01 22:00 em Brasília
      endsAt: '2027-01-17T03:00:00.000Z', // 17/01 00:00
    })
    expect(dias(c)).toEqual(['2027-01-15', '2027-01-16'])
  })

  it('test_r12_51_dias_sao_comparados_no_fuso_do_usuario', () => {
    const c = compromisso({
      allDay: false,
      startsAt: '2027-01-15T12:00:00.000Z',
      endsAt: '2027-01-16T01:00:00.000Z',
    })
    expect(dias(c)).toEqual(['2027-01-15'])
    expect(dias(c, 'Asia/Tokyo')).toEqual(['2027-01-15', '2027-01-16'])
  })

  it('test_r12_51_fim_igual_ao_inicio_aparece_no_dia_do_inicio', () => {
    const c = compromisso({
      allDay: false,
      startsAt: '2027-01-15T03:00:00.000Z',
      endsAt: '2027-01-15T03:00:00.000Z',
    })
    expect(dias(c)).toEqual(['2027-01-15'])
  })

  describe('na tela', () => {
    beforeEach(() => {
      vi.useFakeTimers({ toFake: ['Date'], now: new Date('2027-01-18T12:00:00Z') })
      ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = {
        lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: FUSO } }),
        listarPublicacoes: vi.fn().mockResolvedValue({ items: [] }),
        listarCompromissos: vi.fn().mockResolvedValue({ items: [compromisso({})] }),
      } as unknown as YouChannelApi
    })

    afterEach(() => {
      cleanup()
      vi.useRealTimers()
      delete (window as unknown as { youchannel?: unknown }).youchannel
    })

    const diasComItem = () =>
      [...document.querySelectorAll('[data-compromisso]')].map((item) =>
        item.closest('[data-dia]')?.getAttribute('data-dia'),
      )

    it.each([
      ['semana', ['2027-01-18', '2027-01-19']],
      ['mes', ['2027-01-15', '2027-01-16', '2027-01-17', '2027-01-18', '2027-01-19']],
    ] as const)('test_r12_51_aparece_na_visao: %s', async (modo, esperados) => {
      render(<CalendarioPage />)
      fireEvent.click(await screen.findByRole('button', { name: TEXTOS.calendario[modo] }))
      await waitFor(() => expect(diasComItem()).toEqual(esperados))
    })
  })
})
