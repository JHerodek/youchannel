import { describe, expect, it } from 'vitest'
import { instanteDoFuso } from '../../src/renderer/src/features/appointments/compromissosLogica'
import {
  instanteNoFuso,
  reagendaParaDia,
} from '../../src/renderer/src/features/calendar/calendarioLogica'
import { horarioParaUtc } from '../../src/renderer/src/features/review/revisaoLogica'

describe('horário de verão (RN-09, R16-05)', () => {
  it('rn09_r16_05_nova_york_4h_no_dia_em_que_o_relogio_adianta', () => {
    // 14/03/2027: às 2h Nova York passa de UTC-5 para UTC-4.
    const instante = instanteNoFuso(2027, 3, 14, 4, 0, 'America/New_York')
    expect(instante.toISOString()).toBe('2027-03-14T08:00:00.000Z')
  })

  it('rn09_r16_05_madri_1h_antes_do_relogio_adiantar', () => {
    // 28/03/2027: às 2h (01:00 UTC) Madri passa de UTC+1 para UTC+2.
    const instante = instanteNoFuso(2027, 3, 28, 1, 0, 'Europe/Madrid')
    expect(instante.toISOString()).toBe('2027-03-28T00:00:00.000Z')
  })

  it('rn09_r16_05_reagendar_e_revisar_usam_o_instante_certo', () => {
    const publicacao = { scheduledFor: '2027-03-10T09:00:00.000Z' } // 4h em Nova York
    expect(reagendaParaDia(publicacao, '2027-03-14', 'America/New_York')).toBe(
      '2027-03-14T08:00:00.000Z',
    )
    expect(horarioParaUtc('2027-03-28T01:00', 'Europe/Madrid')).toBe('2027-03-28T00:00:00.000Z')
  })

  it('rn09_r16_05_calendario_e_compromissos_concordam', () => {
    expect(instanteDoFuso('2027-03-14', '04:00', 'America/New_York')).toBe(
      instanteNoFuso(2027, 3, 14, 4, 0, 'America/New_York').toISOString(),
    )
  })
})
