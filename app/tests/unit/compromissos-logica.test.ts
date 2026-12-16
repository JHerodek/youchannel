import { describe, expect, it } from 'vitest'
import type { Compromisso } from '../../src/shared/ipc'
import {
  compromissosDoDia,
  diaSeguinte,
  instanteDoFuso,
} from '../../src/renderer/src/features/appointments/compromissosLogica'

const FUSO = 'America/Sao_Paulo'

function compromisso(overrides: Partial<Compromisso>): Compromisso {
  return {
    id: 1,
    kind: 'gravacao',
    title: 'Gravar',
    allDay: false,
    startsAt: '2026-12-16T12:00:00.000Z',
    endsAt: '2026-12-16T13:00:00.000Z',
    location: null,
    link: null,
    notes: null,
    reminderMinutes: null,
    state: 'ativo',
    ...overrides,
  }
}

describe('compromissosLogica (RF-30)', () => {
  it('rf30_hora_local_vira_utc_no_fuso_do_usuario', () => {
    // Brasília é UTC-3 desde 2019, sem horário de verão.
    expect(instanteDoFuso('2026-12-16', '09:00', FUSO)).toBe('2026-12-16T12:00:00.000Z')
    expect(instanteDoFuso('2026-12-16', '00:00', FUSO)).toBe('2026-12-16T03:00:00.000Z')
  })

  it('rf30_hora_local_respeita_fuso_com_horario_de_verao', () => {
    // Nova York em julho está em UTC-4.
    expect(instanteDoFuso('2026-07-01', '10:00', 'America/New_York')).toBe(
      '2026-07-01T14:00:00.000Z',
    )
  })

  it('rf30_dia_seguinte_cruza_o_mes', () => {
    expect(diaSeguinte('2026-12-31')).toBe('2027-01-01')
    expect(diaSeguinte('2026-12-16')).toBe('2026-12-17')
  })

  it('rf30_agrupa_por_dia_ignora_cancelados_e_filtra_tipo', () => {
    const lista = [
      compromisso({ id: 1, startsAt: '2026-12-16T15:00:00.000Z', title: 'tarde' }),
      compromisso({ id: 2, startsAt: '2026-12-16T12:00:00.000Z', title: 'manhã' }),
      compromisso({ id: 3, kind: 'prazo', startsAt: '2026-12-17T12:00:00.000Z' }),
      compromisso({ id: 4, state: 'cancelado', startsAt: '2026-12-16T12:00:00.000Z' }),
    ]

    const todos = compromissosDoDia(lista, FUSO, '')
    expect(todos.get('2026-12-16')?.map((c) => c.title)).toEqual(['manhã', 'tarde'])
    expect(todos.get('2026-12-17')?.map((c) => c.id)).toEqual([3])

    const soPrazos = compromissosDoDia(lista, FUSO, 'prazo')
    expect([...soPrazos.keys()]).toEqual(['2026-12-17'])
  })
})
