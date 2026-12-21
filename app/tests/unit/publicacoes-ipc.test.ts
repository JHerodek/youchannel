// Canais IPC do Calendário (RF-13): validação da entrada no main e encaminhamento ao motor.
import { describe, expect, it, vi } from 'vitest'
import { type IpcMainLike, registerPublicationHandlers } from '../../src/main/ipc'
import { IPC_CHANNELS, validaIdDaPublicacao, validaReagendamento } from '../../src/shared/ipc'

function fakeIpc() {
  const handlers = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
  const ipc: IpcMainLike = {
    handle: (channel, listener) => {
      handlers.set(channel, listener)
    },
  }
  return { ipc, handlers }
}

function handlersFalsos() {
  return {
    listar: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    reagendar: vi.fn().mockResolvedValue({ id: 1 }),
    cancelar: vi.fn().mockResolvedValue({ id: 1 }),
    publicarAgora: vi.fn().mockResolvedValue({ id: 1 }),
    remarcarParaProximoPico: vi.fn().mockResolvedValue({ id: 1 }),
    buscar: vi.fn().mockResolvedValue({ id: 1, attempts: [], jobs: [] }),
  }
}

describe('canais de publicações (RF-13)', () => {
  it('rf13_reagendar_aceita_so_id_e_data_com_fuso', () => {
    expect(validaReagendamento([3, '2026-12-18T18:00:00.000Z'])).toEqual({
      publicacaoId: 3,
      agendadaPara: '2026-12-18T18:00:00.000Z',
    })
    expect(() => validaReagendamento([3, '2026-12-18T18:00:00'])).toThrow(/sem fuso/)
    expect(() => validaReagendamento([0, '2026-12-18T18:00:00Z'])).toThrow(/ID de publicação/)
    expect(() => validaReagendamento([3])).toThrow(/espera o ID e a data/)
  })

  it('rf13_cancelar_aceita_so_id_positivo', () => {
    expect(validaIdDaPublicacao([5])).toBe(5)
    expect(() => validaIdDaPublicacao([-1])).toThrow(/ID de publicação/)
    expect(() => validaIdDaPublicacao([5, 6])).toThrow(/espera o ID/)
  })

  it('rf13_canais_encaminham_ao_motor_e_recusam_argumentos_extras', async () => {
    const { ipc, handlers } = fakeIpc()
    const falsos = handlersFalsos()
    registerPublicationHandlers(ipc, falsos)

    await handlers.get(IPC_CHANNELS.listarPublicacoes)?.({})
    await handlers.get(IPC_CHANNELS.reagendarPublicacao)?.({}, 2, '2026-12-18T18:00:00Z')
    await handlers.get(IPC_CHANNELS.cancelarPublicacao)?.({}, 2)
    await handlers.get(IPC_CHANNELS.buscarPublicacao)?.({}, 2)
    await handlers.get(IPC_CHANNELS.publicarAgora)?.({}, 2)
    await handlers.get(IPC_CHANNELS.remarcarParaProximoPico)?.({}, 2)
    expect(falsos.publicarAgora).toHaveBeenCalledWith(2)
    expect(falsos.remarcarParaProximoPico).toHaveBeenCalledWith(2)
    expect(falsos.buscar).toHaveBeenCalledWith(2)

    expect(falsos.listar).toHaveBeenCalledOnce()
    expect(falsos.reagendar).toHaveBeenCalledWith(2, '2026-12-18T18:00:00Z')
    expect(falsos.cancelar).toHaveBeenCalledWith(2)
    expect(() => handlers.get(IPC_CHANNELS.listarPublicacoes)?.({}, 'extra')).toThrow(
      /takes no arguments/,
    )
  })
})
