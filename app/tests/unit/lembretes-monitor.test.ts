import { describe, expect, it, vi } from 'vitest'
import type { LembreteVencido } from '../../src/shared/ipc'
import { avisoDoLembrete, MonitorDeLembretes } from '../../src/main/notifications/lembretes'

const lembrete: LembreteVencido = {
  id: 7,
  title: 'Gravação do episódio',
  startsAt: '2026-12-16T12:00:00.000Z',
} as LembreteVencido

describe('MonitorDeLembretes (RF-30)', () => {
  it('rf30_aviso_do_lembrete_cita_titulo_e_horario', () => {
    const aviso = avisoDoLembrete(lembrete)
    expect(aviso.titulo).toContain('Gravação do episódio')
    expect(aviso.mensagem).toMatch(/\d{2}:\d{2}/)
  })

  it('rf30_notifica_cada_lembrete_vencido_uma_vez_por_consulta', async () => {
    const notificar = vi.fn()
    const monitor = new MonitorDeLembretes({
      buscar: async () => [lembrete, { ...lembrete, id: 8 }],
      notificar,
      registrar: vi.fn(),
    })
    await monitor.verificar()
    expect(notificar).toHaveBeenCalledTimes(2)
  })

  it('rf30_falha_do_motor_e_registrada_sem_derrubar_o_monitor', async () => {
    const registrar = vi.fn()
    const notificar = vi.fn()
    const monitor = new MonitorDeLembretes({
      buscar: async () => {
        throw new Error('motor indisponível')
      },
      notificar,
      registrar,
    })
    await monitor.verificar()
    expect(notificar).not.toHaveBeenCalled()
    expect(registrar).toHaveBeenCalledWith(expect.stringContaining('motor indisponível'))
  })

  it('rf30_iniciar_e_parar_controlam_o_intervalo', async () => {
    vi.useFakeTimers()
    try {
      const buscar = vi.fn(async () => [])
      const monitor = new MonitorDeLembretes({
        buscar,
        notificar: vi.fn(),
        registrar: vi.fn(),
        intervaloMs: 1000,
      })
      monitor.iniciar()
      await vi.advanceTimersByTimeAsync(3000)
      expect(buscar).toHaveBeenCalledTimes(3)
      monitor.parar()
      await vi.advanceTimersByTimeAsync(3000)
      expect(buscar).toHaveBeenCalledTimes(3)
    } finally {
      vi.useRealTimers()
    }
  })
})
