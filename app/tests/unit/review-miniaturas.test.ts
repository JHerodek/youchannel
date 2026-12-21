import { describe, expect, it, vi } from 'vitest'
import { type IpcMainLike, registerReviewHandlers } from '../../src/main/ipc'
import { EngineHttp } from '../../src/main/engine/http'
import { IPC_CHANNELS, validaEscolhaDeMiniatura } from '../../src/shared/ipc'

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
  salvarEtapas: vi.fn().mockResolvedValue({}),
  lerProximoPico: vi.fn().mockResolvedValue({ rede: 'youtube', fuso: 'UTC', momentoUtc: null }),
})

describe('RF-20: canais IPC de miniaturas validados no main', () => {
  it('rf20_valida_video_e_miniatura_antes_de_chamar_o_motor', async () => {
    const { ipc, handlers } = fakeIpc()
    const motor = handlersVazios()
    registerReviewHandlers(ipc, motor)

    await handlers.get(IPC_CHANNELS.listarMiniaturas)?.({}, 7)
    expect(motor.listarMiniaturas).toHaveBeenCalledWith(7)
    await handlers.get(IPC_CHANNELS.escolherMiniatura)?.({}, 7, 42)
    expect(motor.escolherMiniatura).toHaveBeenCalledWith(7, 42)

    expect(() => handlers.get(IPC_CHANNELS.listarMiniaturas)?.({}, 0)).toThrow(/ID de vídeo/)
    expect(() => handlers.get(IPC_CHANNELS.escolherMiniatura)?.({}, 7)).toThrow(
      /espera vídeo e miniatura/,
    )
    expect(() => handlers.get(IPC_CHANNELS.escolherMiniatura)?.({}, 7, 'x')).toThrow(
      /miniatura inválido/,
    )
    expect(motor.escolherMiniatura).toHaveBeenCalledTimes(1)
  })

  it('rf20_validador_rejeita_id_que_nao_e_inteiro_positivo', () => {
    expect(validaEscolhaDeMiniatura([3, 9])).toEqual({ videoId: 3, derivadoId: 9 })
    expect(() => validaEscolhaDeMiniatura([3, 1.5])).toThrow(/miniatura/)
    expect(() => validaEscolhaDeMiniatura([-3, 9])).toThrow(/vídeo/)
  })
})

describe('RF-20: cliente do main para as rotas de miniaturas', () => {
  it('rf20_lista_e_escolhe_convertendo_para_camel_case', async () => {
    const corpo = {
      items: [
        {
          id: 11,
          kind: 'thumbnail',
          tempo_s: 1.2,
          escolhida: false,
          data_url: 'data:image/jpeg;base64,AA==',
        },
        {
          id: 12,
          kind: 'capa',
          tempo_s: null,
          escolhida: true,
          data_url: 'data:image/jpeg;base64,BB==',
        },
      ],
    }
    const fetch = vi
      .fn()
      .mockImplementation(async () => new Response(JSON.stringify(corpo), { status: 200 }))
    const cliente = new EngineHttp({ baseUrl: 'http://127.0.0.1:9', token: 'tok', fetch })

    const lista = await cliente.listarMiniaturas(7)
    expect(fetch.mock.calls[0]?.[0]).toBe('http://127.0.0.1:9/api/v1/videos/7/miniaturas')
    expect(lista.items[0]).toEqual({
      id: 11,
      kind: 'thumbnail',
      tempoS: 1.2,
      escolhida: false,
      dataUrl: 'data:image/jpeg;base64,AA==',
    })
    expect(lista.items[1]?.tempoS).toBeNull()

    await cliente.escolherMiniatura(7, 11)
    expect(fetch.mock.calls[1]?.[0]).toBe(
      'http://127.0.0.1:9/api/v1/videos/7/miniaturas/11/escolha',
    )
    expect(fetch.mock.calls[1]?.[1]?.method).toBe('PUT')
  })
})
