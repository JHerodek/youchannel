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
      kind: 'importar',
      state: 'concluido',
      progress: 100,
      error: null,
      result: { imported: 1, ignored: [{ path: '/x.txt', reason: 'não é vídeo' }] },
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

  it('resposta de erro vira EngineRequestError com o status', async () => {
    const fetch = vi.fn().mockResolvedValue(respostaJson({ title: 'nope' }, 422))
    const motor = new EngineHttp({ baseUrl: 'http://x', token: 't', fetch })
    await expect(motor.importar(['/x'])).rejects.toBeInstanceOf(EngineRequestError)
    await expect(motor.importar(['/x'])).rejects.toMatchObject({ status: 422 })
  })
})
