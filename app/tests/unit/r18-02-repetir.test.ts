import { describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { acoesDisponiveis } from '../../src/renderer/src/features/queue/filaLogica'

const JOB = {
  id: 7,
  item_id: 1,
  kind: 'publicar',
  state: 'cancelado',
  progress: 0,
  attempts: 0,
  error: null,
  result: null,
}

async function buscar(publicacaoCancelada: boolean) {
  const fetch = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ ...JOB, publicacao_cancelada: publicacaoCancelada }),
  })
  return new EngineHttp({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch }).buscarJob(7)
}

describe('R18-02: repetir publicação cancelada', () => {
  it('não oferece "Repetir" no job de uma publicação cancelada', async () => {
    const job = await buscar(true)

    expect(job.publicacaoCancelada).toBe(true)
    expect(acoesDisponiveis(job.state, job.publicacaoCancelada)).toEqual([])
    expect(acoesDisponiveis('falhou', true)).toEqual([])
  })

  it('mantém "Repetir" nos demais jobs parados', async () => {
    const job = await buscar(false)

    expect(acoesDisponiveis(job.state, job.publicacaoCancelada)).toEqual(['repetir'])
  })
})
