// @vitest-environment node
// Ciclo de 5 minutos da agenda (RF-31, RN-08, F6-1-T06): só com agenda conectada, token do cofre
// passado ao motor, pausa quando a agenda some e nenhuma falha derruba o timer.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AgendaGoogle } from '../../src/shared/ipc'
import type { ResultadoDaSincronizacaoAgenda } from '../../src/main/engine/http'
import {
  INTERVALO_DA_SINCRONIZACAO_MS,
  SincronizadorDaAgenda,
} from '../../src/main/conta/sincronizacaoAgenda'

const TOKEN = 'ya29.token-de-teste'
const RESULTADO_VAZIO: ResultadoDaSincronizacaoAgenda = {
  enviados: 0,
  recebidos: 0,
  perguntas: [],
  avisos: [],
  agendaAusente: false,
}

function agenda(connected: boolean): AgendaGoogle {
  return { connected, calendarId: connected ? 'cal-1' : null, name: 'YouChannel', sync: 'tudo' }
}

function montar(opcoes: {
  conectada?: boolean
  resultado?: ResultadoDaSincronizacaoAgenda
  falha?: Error
}) {
  const oauth = { getAccessToken: vi.fn(async () => TOKEN) }
  const motor = {
    statusAgendaGoogle: vi.fn(async () => agenda(opcoes.conectada ?? true)),
    sincronizarAgendaGoogle: vi.fn(async () => {
      if (opcoes.falha) throw opcoes.falha
      return opcoes.resultado ?? RESULTADO_VAZIO
    }),
  }
  const registrar = vi.fn()
  const sincronizador = new SincronizadorDaAgenda({
    oauth,
    motor: () => motor,
    registrar,
  })
  return { sincronizador, oauth, motor, registrar }
}

describe('SincronizadorDaAgenda', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('não pede token nem sincroniza quando a agenda não está conectada', async () => {
    const { sincronizador, oauth, motor } = montar({ conectada: false })
    expect(await sincronizador.ciclo()).toBeNull()
    expect(oauth.getAccessToken).not.toHaveBeenCalled()
    expect(motor.sincronizarAgendaGoogle).not.toHaveBeenCalled()
  })

  it('passa o token do cofre ao motor e devolve o resultado do ciclo', async () => {
    const resultado = { ...RESULTADO_VAZIO, enviados: 2, recebidos: 1 }
    const { sincronizador, motor } = montar({ resultado })
    expect(await sincronizador.ciclo()).toEqual(resultado)
    expect(motor.sincronizarAgendaGoogle).toHaveBeenCalledWith(TOKEN)
  })

  it('repete a cada 5 minutos enquanto estiver iniciado', async () => {
    const { sincronizador, motor } = montar({})
    sincronizador.iniciar()
    await vi.advanceTimersByTimeAsync(INTERVALO_DA_SINCRONIZACAO_MS * 2)
    sincronizador.parar()
    expect(motor.sincronizarAgendaGoogle).toHaveBeenCalledTimes(2)
    expect(INTERVALO_DA_SINCRONIZACAO_MS).toBe(300_000)
  })

  it('para o timer quando a agenda sumiu no Google e avisa no log', async () => {
    const { sincronizador, motor, registrar } = montar({
      resultado: { ...RESULTADO_VAZIO, agendaAusente: true },
    })
    sincronizador.iniciar()
    await sincronizador.ciclo()
    await vi.advanceTimersByTimeAsync(INTERVALO_DA_SINCRONIZACAO_MS * 3)
    expect(motor.sincronizarAgendaGoogle).toHaveBeenCalledTimes(1)
    expect(registrar).toHaveBeenCalledWith(expect.stringContaining('ausente'))
  })

  it('falha do motor vira registro, não exceção, e o próximo ciclo ainda roda', async () => {
    const { sincronizador, motor, registrar } = montar({ falha: new Error('motor fora') })
    expect(await sincronizador.ciclo()).toBeNull()
    expect(registrar).toHaveBeenCalledWith(expect.stringContaining('motor fora'))
    motor.sincronizarAgendaGoogle.mockResolvedValueOnce(RESULTADO_VAZIO)
    expect(await sincronizador.ciclo()).toEqual(RESULTADO_VAZIO)
  })

  it('não sobrepõe dois ciclos', async () => {
    const { sincronizador, motor } = montar({})
    const primeiro = sincronizador.ciclo()
    expect(await sincronizador.ciclo()).toBeNull()
    await primeiro
    expect(motor.statusAgendaGoogle).toHaveBeenCalledTimes(1)
  })
})
