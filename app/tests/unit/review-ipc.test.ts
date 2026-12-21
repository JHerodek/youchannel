import { describe, expect, it, vi } from 'vitest'
import { type IpcMainLike, registerReviewHandlers } from '../../src/main/ipc'
import {
  IPC_CHANNELS,
  validaAprovacao,
  validaEdicaoDeMetadados,
  validaVideoDaRevisao,
} from '../../src/shared/ipc'

function fakeIpc() {
  const handlers = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
  const ipc: IpcMainLike = { handle: (canal, listener) => void handlers.set(canal, listener) }
  return { ipc, handlers }
}

const handlersVazios = () => ({
  listarVideos: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  lerRevisao: vi.fn().mockResolvedValue({}),
  editarMetadados: vi.fn().mockResolvedValue({}),
  aprovar: vi.fn().mockResolvedValue({}),
  agendarRedesFaltantes: vi.fn().mockResolvedValue({}),
  descartar: vi.fn().mockResolvedValue({}),
  listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
  escolherMiniatura: vi.fn().mockResolvedValue({ items: [] }),
  listarEtapas: vi.fn().mockResolvedValue({}),
  lerProximoPico: vi.fn().mockResolvedValue({}),
  salvarEtapas: vi.fn().mockResolvedValue({}),
})

describe('RF-05: canais IPC da revisão validados no main', () => {
  it('fc2_t05_proximo_pico_valida_a_rede', async () => {
    const { ipc, handlers } = fakeIpc()
    const motor = handlersVazios()
    registerReviewHandlers(ipc, motor)

    await handlers.get(IPC_CHANNELS.lerProximoPico)?.({}, 'youtube')
    expect(motor.lerProximoPico).toHaveBeenCalledWith('youtube')
    expect(() => handlers.get(IPC_CHANNELS.lerProximoPico)?.({}, '../x')).toThrow()
    expect(() => handlers.get(IPC_CHANNELS.lerProximoPico)?.({})).toThrow()
  })

  it('rf05_valida_entrada_antes_de_chamar_o_motor', async () => {
    const { ipc, handlers } = fakeIpc()
    const motor = handlersVazios()
    registerReviewHandlers(ipc, motor)

    await handlers.get(IPC_CHANNELS.lerRevisao)?.({}, 7)
    expect(motor.lerRevisao).toHaveBeenCalledWith(7)
    expect(() => handlers.get(IPC_CHANNELS.lerRevisao)?.({}, -1)).toThrow(/ID de vídeo inválido/)
    expect(() => handlers.get(IPC_CHANNELS.lerRevisao)?.({})).toThrow(/espera o ID/)
    expect(() => handlers.get(IPC_CHANNELS.aprovarRevisao)?.({}, 7, '2026-12-20T10:30')).toThrow(
      /horário/,
    )
    expect(motor.aprovar).not.toHaveBeenCalled()
  })

  it('rf05_rejeita_rede_com_caracteres_fora_do_padrao', () => {
    const { ipc, handlers } = fakeIpc()
    registerReviewHandlers(ipc, handlersVazios())
    const edicao = { title: 'a', description: '', hashtags: [], tags: [] }
    expect(() => handlers.get(IPC_CHANNELS.editarMetadados)?.({}, 7, '../etc', edicao)).toThrow(
      /rede inválida/,
    )
  })

  it('rn09_aceita_horario_com_fuso_e_recusa_sem_fuso', () => {
    expect(validaAprovacao([3, '2026-12-20T10:30:00Z']).agendadoPara).toBe('2026-12-20T10:30:00Z')
    expect(validaAprovacao([3, '2026-12-20T10:30:00-03:00']).videoId).toBe(3)
    expect(() => validaAprovacao([3, '2026-12-20T10:30'])).toThrow(/horário/)
  })

  it('rf05_edicao_rejeita_titulo_vazio_e_listas_grandes', () => {
    expect(() =>
      validaEdicaoDeMetadados([
        1,
        'youtube',
        { title: ' ', description: '', hashtags: [], tags: [] },
      ]),
    ).toThrow(/metadados inválidos/)
    const muitas = Array.from({ length: 101 }, () => 'a')
    expect(() =>
      validaEdicaoDeMetadados([
        1,
        'youtube',
        { title: 'ok', description: '', hashtags: muitas, tags: [] },
      ]),
    ).toThrow(/metadados inválidos/)
    expect(validaVideoDaRevisao([5], 'x')).toBe(5)
  })
})
