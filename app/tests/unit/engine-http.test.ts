import { describe, expect, it, vi } from 'vitest'
import { EngineHttp, EngineRequestError } from '../../src/main/engine/http'

function respostaJson(corpo: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => corpo }
}

describe('cliente HTTP do motor (main)', () => {
  it('importa caminhos com o token no cabeçalho e devolve o jobId', async () => {
    const fetch = vi.fn().mockResolvedValue(respostaJson({ job_id: 42 }, 202))
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:8765', token: 'segredo', fetch })

    await expect(motor.importar(['/videos/a.mp4'])).resolves.toEqual({ jobId: 42 })

    const [url, init] = fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://127.0.0.1:8765/api/v1/videos')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify({ paths: ['/videos/a.mp4'] }))
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer segredo')
  })

  it('consulta o job e traduz o resultado para o formato do renderer', async () => {
    const fetch = vi.fn().mockResolvedValue(
      respostaJson({
        id: 42,
        kind: 'importar',
        state: 'concluido',
        progress: 100,
        attempts: 1,
        error: null,
        item_id: null,
        result: {
          imported: 1,
          item_ids: [1],
          ignored: [{ path: '/x.txt', reason: 'não é vídeo' }],
        },
      }),
    )
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch })

    const job = await motor.buscarJob(42)

    expect(job).toEqual({
      id: 42,
      itemId: null,
      kind: 'importar',
      state: 'concluido',
      progress: 100,
      attempts: 1,
      error: null,
      result: { imported: 1, ignored: [{ path: '/x.txt', reason: 'não é vídeo' }], itemIds: [1] },
    })
  })

  it('job sem resultado ainda vira result nulo', async () => {
    const fetch = vi.fn().mockResolvedValue(
      respostaJson({
        id: 1,
        kind: 'importar',
        state: 'na_fila',
        progress: 0,
        error: null,
        result: null,
      }),
    )
    const job = await new EngineHttp({ baseUrl: 'http://x', token: 't', fetch }).buscarJob(1)
    expect(job.result).toBeNull()
  })

  it('lista os jobs com limite e devolve a forma do renderer', async () => {
    const fetch = vi.fn().mockResolvedValue(
      respostaJson({
        items: [
          {
            id: 7,
            item_id: 3,
            kind: 'transcrever',
            state: 'pausado',
            progress: 40,
            attempts: 2,
            error: null,
            result: null,
          },
        ],
        total: 1,
        limit: 200,
        offset: 0,
      }),
    )
    const motor = new EngineHttp({ baseUrl: 'http://x', token: 't', fetch })

    const lista = await motor.listarJobs()

    expect(fetch.mock.calls[0]?.[0]).toBe('http://x/api/v1/jobs?limit=200')
    expect(lista.total).toBe(1)
    expect(lista.items[0]).toEqual({
      id: 7,
      itemId: 3,
      kind: 'transcrever',
      state: 'pausado',
      progress: 40,
      attempts: 2,
      error: null,
      result: null,
    })
  })

  it('ação da fila chama a rota do verbo com POST e devolve o job atualizado', async () => {
    const fetch = vi.fn().mockResolvedValue(
      respostaJson({
        id: 7,
        item_id: null,
        kind: 'transcrever',
        state: 'cancelado',
        progress: 0,
        attempts: 0,
        error: null,
        result: null,
      }),
    )
    const motor = new EngineHttp({ baseUrl: 'http://x', token: 'segredo', fetch })

    const job = await motor.acaoNoJob(7, 'cancelar')

    const [url, init] = fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://x/api/v1/jobs/7/cancelar')
    expect(init.method).toBe('POST')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer segredo')
    expect(job.state).toBe('cancelado')
  })

  it('ação inválida do motor (409) vira EngineRequestError com o status', async () => {
    const fetch = vi.fn().mockResolvedValue(respostaJson({ detail: 'x' }, 409))
    const motor = new EngineHttp({ baseUrl: 'http://x', token: 't', fetch })
    await expect(motor.acaoNoJob(7, 'repetir')).rejects.toMatchObject({ status: 409 })
  })

  it('resposta de erro vira EngineRequestError com o status', async () => {
    const fetch = vi.fn().mockResolvedValue(respostaJson({ title: 'nope' }, 422))
    const motor = new EngineHttp({ baseUrl: 'http://x', token: 't', fetch })
    await expect(motor.importar(['/x'])).rejects.toBeInstanceOf(EngineRequestError)
    await expect(motor.importar(['/x'])).rejects.toMatchObject({ status: 422 })
  })
})
