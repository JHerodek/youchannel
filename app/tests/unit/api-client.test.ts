import { describe, expect, it, vi } from 'vitest'

import { createEngineClient } from '../../src/renderer/src/lib/api/client'

const BASE_URL = 'http://127.0.0.1:8765'
const TOKEN = 'token-de-teste'

const JOB = {
  id: 7,
  item_id: null,
  kind: 'importar',
  state: 'na_fila',
  progress: 0,
  attempts: 0,
  next_run_at: null,
  error: null,
  created_at: '2026-12-15T12:00:00Z',
  updated_at: '2026-12-15T12:00:00Z',
}

function respostaJson(corpo: unknown, status: number): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

describe('cliente do motor gerado do OpenAPI', () => {
  it('rf02_cliente_envia_token_e_caminho_do_job', async () => {
    const fetchFalso = vi.fn<typeof fetch>(async () => respostaJson(JOB, 200))
    const client = createEngineClient({ baseUrl: BASE_URL, token: TOKEN }, fetchFalso)

    const { data, error } = await client.GET('/api/v1/jobs/{job_id}', {
      params: { path: { job_id: 7 } },
    })

    expect(error).toBeUndefined()
    expect(data?.kind).toBe('importar')
    expect(data?.progress).toBe(0)
    const requisicao = fetchFalso.mock.calls[0]?.[0] as Request
    expect(requisicao.url).toBe(`${BASE_URL}/api/v1/jobs/7`)
    expect(requisicao.headers.get('authorization')).toBe(`Bearer ${TOKEN}`)
  })

  it('rnf06_sem_token_o_erro_chega_no_formato_problem', async () => {
    const problema = {
      type: 'about:blank',
      title: 'Unauthorized',
      status: 401,
      detail: 'Missing or invalid session token',
      instance: '/api/v1/videos',
    }
    const fetchFalso = vi.fn<typeof fetch>(async () => respostaJson(problema, 401))
    const client = createEngineClient({ baseUrl: BASE_URL, token: 'errado' }, fetchFalso)

    const { data, error } = await client.GET('/api/v1/videos')

    expect(data).toBeUndefined()
    expect(error).toMatchObject({ status: 401, title: 'Unauthorized' })
  })

  it('rf01_importar_envia_os_caminhos_no_corpo', async () => {
    const aceito = { job_id: 7 }
    const fetchFalso = vi.fn<typeof fetch>(async () => respostaJson(aceito, 202))
    const client = createEngineClient({ baseUrl: BASE_URL, token: TOKEN }, fetchFalso)

    const { data } = await client.POST('/api/v1/videos', {
      body: { paths: ['C:\\Videos\\aula.mp4'] },
    })

    expect(data?.job_id).toBe(7)
    const requisicao = fetchFalso.mock.calls[0]?.[0] as Request
    expect(requisicao.method).toBe('POST')
    expect(await requisicao.json()).toEqual({ paths: ['C:\\Videos\\aula.mp4'] })
  })
})
