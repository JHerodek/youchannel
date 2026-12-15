// Cliente HTTP do motor no processo main (RF-01): importa caminhos e consulta jobs.
// O token de sessão vai só no cabeçalho de cada chamada; nada disso é gravado.
import type {
  AcaoDaFila,
  ImportacaoAceita,
  JobResumo,
  ListaDeJobs,
  ResultadoDeImportacao,
} from '../../shared/ipc'

/** Verbo da rota do motor para cada ação da fila (`/api/v1/jobs/{id}/{verbo}`). */
const VERBO_DA_ACAO: Record<AcaoDaFila, string> = {
  pausar: 'pausar',
  retomar: 'retomar',
  cancelar: 'cancelar',
  repetir: 'repetir',
}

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
  item_id: number | null
  kind: string
  state: string
  progress: number
  attempts: number
  error: string | null
  result: { imported?: number; ignored?: { path: string; reason: string }[] } | null
}

interface ListaJobsJson {
  items: JobJson[]
  total: number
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
    return paraJob((await this.pedir('GET', `/api/v1/jobs/${jobId}`)) as JobJson)
  }

  async listarJobs(limite = 200): Promise<ListaDeJobs> {
    const dados = (await this.pedir('GET', `/api/v1/jobs?limit=${limite}`)) as ListaJobsJson
    return { items: dados.items.map(paraJob), total: dados.total }
  }

  async acaoNoJob(jobId: number, acao: AcaoDaFila): Promise<JobResumo> {
    const job = (await this.pedir(
      'POST',
      `/api/v1/jobs/${jobId}/${VERBO_DA_ACAO[acao]}`,
    )) as JobJson
    return paraJob(job)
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

function paraJob(job: JobJson): JobResumo {
  return {
    id: job.id,
    itemId: job.item_id,
    kind: job.kind,
    state: job.state,
    progress: job.progress,
    attempts: job.attempts,
    error: job.error,
    result: job.result ? paraResultado(job.result) : null,
  }
}

function paraResultado(bruto: NonNullable<JobJson['result']>): ResultadoDeImportacao {
  return {
    imported: bruto.imported ?? 0,
    ignored: (bruto.ignored ?? []).map((i) => ({ path: i.path, reason: i.reason })),
  }
}
