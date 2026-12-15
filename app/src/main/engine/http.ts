// Cliente HTTP do motor no processo main (RF-01): importa caminhos e consulta jobs.
// O token de sessão vai só no cabeçalho de cada chamada; nada disso é gravado.
import type { ImportacaoAceita, JobResumo, ResultadoDeImportacao } from '../../shared/ipc'

export class EngineRequestError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
    this.name = 'EngineRequestError'
  }
}

export interface EngineHttpOptions {
  /** Ex.: `http://127.0.0.1:8765`. O motor só escuta em 127.0.0.1 (RNF-06). */
  baseUrl: string
  token: string
  fetch?: typeof fetch
}

/** Formato do job como o motor o devolve (snake_case). */
interface JobJson {
  id: number
  kind: string
  state: string
  progress: number
  error: string | null
  result: { imported?: number; ignored?: { path: string; reason: string }[] } | null
}

export class EngineHttp {
  private readonly fetchImpl: typeof fetch

  constructor(private readonly opcoes: EngineHttpOptions) {
    this.fetchImpl = opcoes.fetch ?? fetch
  }

  async importar(caminhos: string[]): Promise<ImportacaoAceita> {
    const dados = (await this.pedir('POST', '/api/v1/videos', { paths: caminhos })) as {
      job_id: number
    }
    return { jobId: dados.job_id }
  }

  async buscarJob(jobId: number): Promise<JobResumo> {
    const job = (await this.pedir('GET', `/api/v1/jobs/${jobId}`)) as JobJson
    return {
      id: job.id,
      kind: job.kind,
      state: job.state,
      progress: job.progress,
      error: job.error,
      result: job.result ? paraResultado(job.result) : null,
    }
  }

  private async pedir(metodo: 'GET' | 'POST', caminho: string, corpo?: unknown): Promise<unknown> {
    const resposta = await this.fetchImpl(`${this.opcoes.baseUrl}${caminho}`, {
      method: metodo,
      headers: {
        Authorization: `Bearer ${this.opcoes.token}`,
        ...(corpo !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: corpo !== undefined ? JSON.stringify(corpo) : undefined,
    })
    if (!resposta.ok) {
      throw new EngineRequestError(resposta.status, `o motor respondeu HTTP ${resposta.status}`)
    }
    return resposta.json()
  }
}

function paraResultado(bruto: NonNullable<JobJson['result']>): ResultadoDeImportacao {
  return {
    imported: bruto.imported ?? 0,
    ignored: (bruto.ignored ?? []).map((i) => ({ path: i.path, reason: i.reason })),
  }
}
