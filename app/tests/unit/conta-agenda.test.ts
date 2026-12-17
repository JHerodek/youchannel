import { describe, expect, it, vi } from 'vitest'
import { ContaAgenda, ESCOPOS_DA_AGENDA } from '../../src/main/conta/contaAgenda'
import { CALENDAR_APP_CREATED_SCOPE, YOUTUBE_UPLOAD_SCOPE } from '../../src/main/oauth/google'

const TOKEN = 'ya29.token-de-teste-nao-pode-vazar'

describe('ContaAgenda (RF-31)', () => {
  it('rf31_conectar_pede_o_escopo_da_agenda_junto_do_youtube', async () => {
    const connect = vi.fn(async () => ({ connected: true }))
    const criarAgendaGoogle = vi.fn(async () => ({
      connected: true,
      calendarId: 'agenda@group.calendar.google.com',
      name: 'YouChannel',
      sync: 'tudo' as const,
    }))
    const conta = new ContaAgenda({
      oauth: { connect, getAccessToken: async () => TOKEN },
      motor: () => ({ statusAgendaGoogle: vi.fn(), criarAgendaGoogle }),
    })

    await conta.conectar()

    expect(connect).toHaveBeenCalledWith([YOUTUBE_UPLOAD_SCOPE, CALENDAR_APP_CREATED_SCOPE])
    expect(ESCOPOS_DA_AGENDA).toContain(CALENDAR_APP_CREATED_SCOPE)
    expect(criarAgendaGoogle).toHaveBeenCalledWith(TOKEN)
  })

  it('rn08_o_resultado_nao_leva_token', async () => {
    const conta = new ContaAgenda({
      oauth: { connect: async () => ({}), getAccessToken: async () => TOKEN },
      motor: () => ({
        statusAgendaGoogle: vi.fn(),
        criarAgendaGoogle: async () => ({
          connected: true,
          calendarId: 'agenda',
          name: 'YouChannel',
          sync: 'tudo' as const,
        }),
      }),
    })

    const resultado = await conta.conectar()

    expect(Object.keys(resultado).sort()).toEqual(['calendarId', 'connected', 'name', 'sync'])
    expect(JSON.stringify(resultado)).not.toContain(TOKEN)
  })
})
