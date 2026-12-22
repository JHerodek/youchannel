// @vitest-environment node
// R12-33: o motor responde 200 com `falha` quando o envio falha num ciclo com pergunta ou aviso
// (R12-27). O main precisa registrar essa falha no log, como fazia com o 502.
import { describe, expect, it, vi } from 'vitest'
import { SincronizadorDaAgenda } from '../../src/main/conta/sincronizacaoAgenda'
import { EngineHttp } from '../../src/main/engine/http'

const FALHA = 'Google Calendar respondeu 500 ao enviar o evento.'
const PERGUNTA = 'Cancelar a publicação 7?'

function corpo(extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    enviados: 0,
    recebidos: 1,
    perguntas: [],
    avisos: [],
    agenda_ausente: false,
    falha: null,
    ...extra,
  }
}

function montar(status: number, resposta: unknown) {
  const fetchMock = vi.fn(async (url: string | URL | Request) => {
    const sincronizar = String(url).endsWith('/sincronizar')
    const json = sincronizar
      ? resposta
      : { connected: true, calendar_id: 'cal-1', name: 'YouChannel', sync: 'tudo' }
    return new Response(JSON.stringify(json), { status: sincronizar ? status : 200 })
  })
  const motor = new EngineHttp({
    baseUrl: 'http://127.0.0.1:1',
    token: 'token-da-sessao',
    fetch: fetchMock as typeof fetch,
  })
  const registrar = vi.fn()
  const notificar = vi.fn()
  const sincronizador = new SincronizadorDaAgenda({
    oauth: { getAccessToken: async () => 'token' },
    motor: () => motor,
    registrar,
    notificar,
  })
  return { sincronizador, registrar, notificar }
}

describe('R12-33 falha de envio da agenda no log do app', () => {
  it('test_r12_33_falha_com_pergunta_e_registrada_e_a_pergunta_notificada', async () => {
    const { sincronizador, registrar, notificar } = montar(
      200,
      corpo({ perguntas: [PERGUNTA], falha: FALHA }),
    )
    const resultado = await sincronizador.ciclo()
    expect(resultado?.falha).toBe(FALHA)
    expect(registrar).toHaveBeenCalledTimes(1)
    expect(registrar).toHaveBeenCalledWith(expect.stringContaining(FALHA))
    expect(notificar).toHaveBeenCalledTimes(1)
    expect(notificar.mock.calls[0][0].mensagem).toBe(PERGUNTA)
  })

  it('test_r12_33_ciclo_sem_falha_nao_registra_erro', async () => {
    const { sincronizador, registrar, notificar } = montar(200, corpo({ perguntas: [PERGUNTA] }))
    await sincronizador.ciclo()
    expect(registrar).not.toHaveBeenCalled()
    expect(notificar).toHaveBeenCalledTimes(1)
  })

  it('test_r12_33_502_continua_registrado', async () => {
    const { sincronizador, registrar } = montar(502, { detail: FALHA })
    expect(await sincronizador.ciclo()).toBeNull()
    expect(registrar).toHaveBeenCalledWith(expect.stringContaining('HTTP 502'))
  })
})
