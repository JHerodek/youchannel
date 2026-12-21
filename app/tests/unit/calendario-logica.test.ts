// Regras puras do Calendário e da Lista (RF-13): fuso, grade, agrupamento e reagendamento.
import { describe, expect, it } from 'vitest'
import type { PublicacaoResumo } from '../../src/shared/ipc'
import {
  agruparPorDia,
  chaveDoDia,
  deslocaAncora,
  filtrar,
  gradeDoCalendario,
  instanteNoFuso,
  podeCancelar,
  podeReagendar,
  reagendaParaDia,
  somaDias,
} from '../../src/renderer/src/features/calendar/calendarioLogica'

const SP = 'America/Sao_Paulo'

function publicacao(overrides: Partial<PublicacaoResumo>): PublicacaoResumo {
  return {
    id: 1,
    itemId: 1,
    itemName: 'video.mp4',
    accountId: 1,
    accountName: 'Conta de teste',
    network: 'youtube',
    state: 'agendado',
    scheduledFor: '2026-12-17T18:00:00Z',
    externalId: null,
    url: null,
    ...overrides,
  }
}

describe('calendário (RF-13)', () => {
  it('rf13_instante_no_fuso: 15h de São Paulo são 18h em UTC', () => {
    expect(instanteNoFuso(2026, 12, 17, 15, 0, SP).toISOString()).toBe('2026-12-17T18:00:00.000Z')
  })

  it('rf13_semana_comeca_na_segunda', () => {
    const grade = gradeDoCalendario('semana', '2026-12-16')
    expect(grade).toHaveLength(7)
    expect(grade[0]).toBe('2026-12-14')
    expect(grade[6]).toBe('2026-12-20')
  })

  it('rf13_mes_mostra_42_dias_a_partir_da_segunda_anterior_ao_dia_1', () => {
    // 1º de dezembro de 2026 é terça: a grade começa na segunda, 30 de novembro.
    const grade = gradeDoCalendario('mes', '2026-12-16')
    expect(grade).toHaveLength(42)
    expect(grade[0]).toBe('2026-11-30')
    expect(grade[41]).toBe('2027-01-10')
  })

  it('rf13_mudar_de_mes_nao_pula_meses_curtos', () => {
    expect(deslocaAncora('mes', '2026-01-31', 1)).toBe('2026-02-01')
    expect(deslocaAncora('semana', '2026-12-16', -1)).toBe('2026-12-09')
    expect(somaDias('2026-12-31', 1)).toBe('2027-01-01')
  })

  it('rf13_agrupa_pelo_dia_no_fuso_do_usuario', () => {
    // 02h UTC de 17/12 são 23h de 16/12 em São Paulo.
    const grupos = agruparPorDia([publicacao({ scheduledFor: '2026-12-17T02:00:00Z' })], SP)
    expect(grupos.get('2026-12-16')).toHaveLength(1)
    expect(chaveDoDia(new Date('2026-12-17T02:00:00Z'), SP)).toBe('2026-12-16')
  })

  it('rf13_reagenda_para_outro_dia_mantendo_a_hora_local', () => {
    // 15h de São Paulo em 17/12 levada para 18/12 continua às 15h de São Paulo.
    const nova = reagendaParaDia(publicacao({}), '2026-12-18', SP)
    expect(nova).toBe('2026-12-18T18:00:00.000Z')
  })

  it('rf13_so_reagenda_e_cancela_estados_que_ainda_nao_sairam', () => {
    expect(podeReagendar('agendado')).toBe(true)
    expect(podeReagendar('publicado')).toBe(false)
    expect(podeCancelar('atrasado')).toBe(true)
    expect(podeCancelar('publicando')).toBe(false)
  })

  it('fc2_t03_publicacao_falhou_pode_ser_reagendada_e_cancelada', () => {
    expect(podeReagendar('falhou')).toBe(true)
    expect(podeCancelar('falhou')).toBe(true)
  })

  it('rf13_filtra_por_rede_e_estado', () => {
    const lista = [
      publicacao({ id: 1, network: 'youtube', state: 'agendado' }),
      publicacao({ id: 2, network: 'tiktok', state: 'agendado' }),
      publicacao({ id: 3, network: 'youtube', state: 'publicado' }),
    ]
    expect(filtrar(lista, { rede: 'youtube', estado: '' }).map((p) => p.id)).toEqual([1, 3])
    expect(filtrar(lista, { rede: '', estado: 'agendado' }).map((p) => p.id)).toEqual([1, 2])
    expect(filtrar(lista, { rede: 'tiktok', estado: 'publicado' })).toEqual([])
  })
})
