import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  INTERVALO_CHECAGEM_MS,
  type UpdaterEvent,
  UpdaterController,
  type UpdaterLike,
} from '../../src/main/updater/updater'

const SEIS_HORAS = 6 * 60 * 60 * 1000

function updaterSimulado(checar = vi.fn().mockResolvedValue(undefined)) {
  const listeners = new Map<UpdaterEvent, (payload?: unknown) => void>()
  const updater: UpdaterLike = {
    autoDownload: false,
    autoInstallOnAppQuit: false,
    on: (evento, listener) => {
      listeners.set(evento, listener)
      return updater
    },
    checkForUpdates: checar,
  }
  const emitir = (evento: UpdaterEvent, payload?: unknown) => listeners.get(evento)?.(payload)
  return { updater, checar, emitir }
}

function controlador(updater: UpdaterLike) {
  const avisos: string[] = []
  const registros: string[] = []
  const controller = new UpdaterController(updater, {
    avisarVersaoBaixada: (versao) => avisos.push(versao),
    registrar: (mensagem) => registros.push(mensagem),
  })
  return { controller, avisos, registros }
}

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
})

describe('RP-02: checagem de atualização ao abrir e a cada 6 h', () => {
  it('checa logo ao iniciar e de novo a cada 6 h', () => {
    const { updater, checar } = updaterSimulado()
    const { controller } = controlador(updater)

    controller.iniciar()
    expect(checar).toHaveBeenCalledTimes(1)

    vi.advanceTimersByTime(SEIS_HORAS - 1)
    expect(checar).toHaveBeenCalledTimes(1)

    vi.advanceTimersByTime(1)
    expect(checar).toHaveBeenCalledTimes(2)

    vi.advanceTimersByTime(SEIS_HORAS)
    expect(checar).toHaveBeenCalledTimes(3)
    expect(INTERVALO_CHECAGEM_MS).toBe(SEIS_HORAS)
    controller.parar()
  })

  it('iniciar duas vezes não duplica as checagens', () => {
    const { updater, checar } = updaterSimulado()
    const { controller } = controlador(updater)

    controller.iniciar()
    controller.iniciar()
    vi.advanceTimersByTime(SEIS_HORAS)

    expect(checar).toHaveBeenCalledTimes(2)
    controller.parar()
  })

  it('parar interrompe as checagens agendadas', () => {
    const { updater, checar } = updaterSimulado()
    const { controller } = controlador(updater)

    controller.iniciar()
    controller.parar()
    vi.advanceTimersByTime(SEIS_HORAS * 3)

    expect(checar).toHaveBeenCalledTimes(1)
  })

  it('falha na checagem vira registro e não derruba o app', async () => {
    const { updater } = updaterSimulado(vi.fn().mockRejectedValue(new Error('sem rede')))
    const { controller, registros } = controlador(updater)

    controller.iniciar()
    await vi.runOnlyPendingTimersAsync()

    expect(registros.some((r) => r.includes('falha ao checar atualizações'))).toBe(true)
    controller.parar()
  })
})

describe('RP-02: download automático, instalação ao fechar e aviso', () => {
  it('liga o download automático e a instalação ao fechar', () => {
    const { updater } = updaterSimulado()
    const { controller } = controlador(updater)

    controller.iniciar()

    expect(updater.autoDownload).toBe(true)
    expect(updater.autoInstallOnAppQuit).toBe(true)
    controller.parar()
  })

  it('avisa a versão quando o download termina', () => {
    const { updater, emitir } = updaterSimulado()
    const { controller, avisos } = controlador(updater)

    controller.iniciar()
    emitir('update-downloaded', { version: '0.2.0' })

    expect(avisos).toEqual(['0.2.0'])
    controller.parar()
  })

  it('avisa "desconhecida" quando o evento não traz a versão', () => {
    const { updater, emitir } = updaterSimulado()
    const { controller, avisos } = controlador(updater)

    controller.iniciar()
    emitir('update-downloaded', { files: [] })

    expect(avisos).toEqual(['desconhecida'])
    controller.parar()
  })

  it('registra versão disponível e erros do updater', () => {
    const { updater, emitir } = updaterSimulado()
    const { controller, registros } = controlador(updater)

    controller.iniciar()
    emitir('update-available', { version: '0.2.0' })
    emitir('error', new Error('assinatura inválida'))

    expect(registros).toEqual([
      'atualização 0.2.0 disponível',
      'erro no auto-update: Error: assinatura inválida',
    ])
    controller.parar()
  })
})
