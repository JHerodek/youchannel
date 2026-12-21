// @vitest-environment node
// FC4-T11 (R4-A3): perguntas e avisos do ciclo da agenda chegam ao usuário como notificação.
import { describe, expect, it, vi } from 'vitest'
import type { ResultadoDaSincronizacaoAgenda } from '../../src/main/engine/http'
import { SincronizadorDaAgenda } from '../../src/main/conta/sincronizacaoAgenda'

function montar(resultado: ResultadoDaSincronizacaoAgenda) {
  const notificar = vi.fn()
  const sincronizador = new SincronizadorDaAgenda({
    oauth: { getAccessToken: async () => 'token' },
    motor: () => ({
      statusAgendaGoogle: async () => ({
        connected: true,
        calendarId: 'cal-1',
        name: 'YouChannel',
        sync: 'tudo' as const,
      }),
      sincronizarAgendaGoogle: async () => resultado,
    }),
    registrar: vi.fn(),
    notificar,
  })
  return { sincronizador, notificar }
}

const VAZIO: ResultadoDaSincronizacaoAgenda = {
  enviados: 0,
  recebidos: 0,
  perguntas: [],
  avisos: [],
  agendaAusente: false,
}

describe('FC4-T11 avisos da agenda', () => {
  it('test_fc4_t11_perguntas_e_avisos_viram_notificacao', async () => {
    const { sincronizador, notificar } = montar({
      ...VAZIO,
      perguntas: ['Cancelar a publicação 7?'],
      avisos: ['O horário da publicação 8 não mudou: ela já foi enviada.'],
    })
    await sincronizador.ciclo()
    const textos = notificar.mock.calls.map(([aviso]) => `${aviso.titulo} ${aviso.mensagem}`)
    expect(textos).toHaveLength(2)
    expect(textos[0]).toContain('Cancelar a publicação 7?')
    expect(textos[1]).toContain('publicação 8')
  })

  it('test_fc4_t11_agenda_ausente_avisa_o_usuario', async () => {
    const { sincronizador, notificar } = montar({ ...VAZIO, agendaAusente: true })
    await sincronizador.ciclo()
    expect(notificar).toHaveBeenCalledTimes(1)
    expect(notificar.mock.calls[0][0].mensagem).toContain('YouChannel')
  })

  it('test_fc4_t11_ciclo_sem_novidade_nao_notifica', async () => {
    const { sincronizador, notificar } = montar(VAZIO)
    await sincronizador.ciclo()
    expect(notificar).not.toHaveBeenCalled()
  })
})
