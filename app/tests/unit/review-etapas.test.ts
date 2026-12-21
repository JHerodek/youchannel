import { describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { type IpcMainLike, registerReviewHandlers } from '../../src/main/ipc'
import {
  IPC_CHANNELS,
  validaEtapasDoVideo,
  validaMudancasDeConfiguracao,
} from '../../src/shared/ipc'

function fakeIpc() {
  const handlers = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
  const ipc: IpcMainLike = { handle: (canal, listener) => void handlers.set(canal, listener) }
  return { ipc, handlers }
}

const motorVazio = () => ({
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

describe('RF-22: escolha de etapas por vídeo validada no main', () => {
  it('rf22_valida_etapas_e_encaminha_ao_motor', async () => {
    const { ipc, handlers } = fakeIpc()
    const motor = motorVazio()
    registerReviewHandlers(ipc, motor)

    await handlers.get(IPC_CHANNELS.listarEtapas)?.({}, 7)
    expect(motor.listarEtapas).toHaveBeenCalledWith(7)
    await handlers.get(IPC_CHANNELS.salvarEtapas)?.({}, 7, { corte: true, quadros: null })
    expect(motor.salvarEtapas).toHaveBeenCalledWith(7, { corte: true, quadros: null })

    expect(() => handlers.get(IPC_CHANNELS.salvarEtapas)?.({}, 7, { inventada: true })).toThrow(
      /etapa desconhecida/,
    )
    expect(() => handlers.get(IPC_CHANNELS.salvarEtapas)?.({}, 7, { corte: 'sim' })).toThrow(
      /valor inválido/,
    )
    expect(() => handlers.get(IPC_CHANNELS.salvarEtapas)?.({}, 7)).toThrow(/espera vídeo e etapas/)
    expect(motor.salvarEtapas).toHaveBeenCalledTimes(1)
  })

  it('rf22_validador_aceita_so_chaves_e_valores_previstos', () => {
    expect(validaEtapasDoVideo([3, { legendas: false, reenquadramento: null }])).toEqual({
      videoId: 3,
      mudancas: { legendas: false, reenquadramento: null },
    })
    expect(() => validaEtapasDoVideo([0, {}])).toThrow(/ID de vídeo/)
    expect(() => validaEtapasDoVideo([3, null])).toThrow(/etapas inválidas/)
  })

  it('rf22_configuracoes_de_etapa_vao_como_texto_ao_motor', async () => {
    const aceitas = validaMudancasDeConfiguracao([
      { reframe_enabled: true, start_with_windows: true },
    ])
    expect(aceitas).toEqual({ reframe_enabled: true, start_with_windows: true })
    expect(() => validaMudancasDeConfiguracao([{ captions_enabled: 'sim' }])).toThrow(/booleano/)

    const fetch = vi
      .fn()
      .mockImplementation(async () => new Response('{"values":{}}', { status: 200 }))
    const cliente = new EngineHttp({ baseUrl: 'http://127.0.0.1:9', token: 'tok', fetch })
    await cliente.gravarConfiguracoes({ reframe_enabled: true, start_with_windows: true })
    const corpo = JSON.parse(String(fetch.mock.calls[0]?.[1]?.body))
    expect(corpo).toEqual({ reframe_enabled: 'true', start_with_windows: true })
  })

  it('rf22_cliente_le_e_grava_etapas_do_video', async () => {
    const estados = {
      corte: { ativa: true, personalizada: false },
      reenquadramento: { ativa: false, personalizada: true },
      legendas: { ativa: false, personalizada: false },
      quadros: { ativa: false, personalizada: false },
    }
    const fetch = vi
      .fn()
      .mockImplementation(
        async () => new Response(JSON.stringify({ etapas: estados }), { status: 200 }),
      )
    const cliente = new EngineHttp({ baseUrl: 'http://127.0.0.1:9', token: 'tok', fetch })

    expect(await cliente.listarEtapas(7)).toEqual(estados)
    expect(fetch.mock.calls[0]?.[0]).toBe('http://127.0.0.1:9/api/v1/videos/7/etapas')

    await cliente.salvarEtapas(7, { reenquadramento: null })
    expect(fetch.mock.calls[1]?.[0]).toBe('http://127.0.0.1:9/api/v1/videos/7/etapas')
    expect(fetch.mock.calls[1]?.[1]?.method).toBe('PUT')
    expect(JSON.parse(String(fetch.mock.calls[1]?.[1]?.body))).toEqual({
      etapas: { reenquadramento: null },
    })
  })
})
