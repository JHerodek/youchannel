import { describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'

/** Motor falso: pagina `total` linhas em ordem de id, como as rotas do motor. */
function motorCom(total: number, linha: (id: number) => object) {
  const fetch = vi.fn(async (url: Parameters<typeof globalThis.fetch>[0]) => {
    const consulta = new URL(String(url)).searchParams
    const limit = Number(consulta.get('limit') ?? 50)
    const offset = Number(consulta.get('offset') ?? 0)
    const tamanho = Math.max(0, Math.min(limit, total - offset))
    const items = Array.from({ length: tamanho }, (_, i) => linha(offset + i + 1))
    return {
      ok: true,
      status: 200,
      json: async () => ({ items, total, limit, offset }),
    } as Response
  })
  return { motor: new EngineHttp({ baseUrl: 'http://x', token: 't', fetch }), fetch }
}

const job = (id: number) => ({
  id,
  item_id: null,
  kind: 'transcrever',
  state: 'na_fila',
  progress: 0,
  attempts: 0,
  error: null,
  result: null,
})

const item = (id: number) => ({
  id,
  source_path: `/v/${id}.mp4`,
  state: 'em_revisao',
  duration_ms: 1000,
  scheduled_for: null,
})

const ids = (quantidade: number) => Array.from({ length: quantidade }, (_, i) => i + 1)

describe('R12-38: Fila e Revisão não cortam os registros mais novos (RF-02, RF-05, RNF-02)', () => {
  it.each([0, 200, 201, 500, 3507])('r12_38_lista_todos_os_%i_jobs', async (total) => {
    const { motor, fetch } = motorCom(total, job)

    const lista = await motor.listarJobs()

    expect(lista.items.map((linha) => linha.id)).toEqual(ids(total))
    expect(lista.total).toBe(total)
    expect(fetch).toHaveBeenCalledTimes(Math.max(1, Math.ceil(total / 200)))
  })

  it('r12_38_lista_o_video_201_para_a_revisao', async () => {
    const { motor } = motorCom(201, item)

    const lista = await motor.listarVideos()

    expect(lista.items.map((linha) => linha.id)).toEqual(ids(201))
    expect(lista.total).toBe(201)
  })
})
