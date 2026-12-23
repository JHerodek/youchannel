// Cliente HTTP do motor no processo main (RF-01): importa caminhos e consulta jobs.
// O token de sessão vai só no cabeçalho de cada chamada; nada disso é gravado.
import type {
  AcaoDaFila,
  ConfiguracoesDoUsuario,
  ContaDaRede,
  EdicaoDeMetadados,
  ImpressoesDoTexto,
  MudancasDeConfiguracao,
  ImportacaoAceita,
  DetalheDaPublicacao,
  JobResumo,
  ListaDePublicacoes,
  PublicacaoResumo,
  ListaDeJobs,
  ListaDeVideos,
  ResultadoDeImportacao,
  LimitesDaRede,
  ListaDeMiniaturas,
  EtapasDoVideo,
  ProximoPico,
  MudancasDeEtapas,
  RevisaoDoVideo,
  VideoResumo,
  ColetaDeMetricas,
  ListaDeSugestoesPico,
  JanelaDePico,
  TabelaDePico,
  AgendaGoogle,
  Compromisso,
  ModoDeSincronizacao,
  ListaDeCompromissos,
  ListaDeLembretes,
  NovoCompromisso,
  TipoDeCompromisso,
  SugestaoDePico,
  ListaDeMetricas,
  AnaliseAceita,
  AnaliseDeComentarios,
  TotalPorRede,
  RegraDeCrosspost,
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

async function motivoDoCorpo(resposta: Response): Promise<string | null> {
  try {
    const corpo = (await resposta.json()) as { detail?: unknown }
    return typeof corpo.detail === 'string' && corpo.detail !== '' ? corpo.detail : null
  } catch {
    return null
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
  result: {
    imported?: number
    item_ids?: number[]
    ignored?: { path: string; reason: string }[]
  } | null
  publicacao_cancelada?: boolean
}

interface MetricaJson {
  publicacao_id: number
  video_id: string
  titulo: string | null
  inicio: string
  fim: string
  coletado_em: string
  valores: Record<string, number>
}

interface ListaMetricasJson {
  ultima_coleta: string | null
  itens: MetricaJson[]
  totais?: TotalPorRede[]
}

interface CompromissoJson {
  id: number
  kind: TipoDeCompromisso
  title: string
  all_day: boolean
  starts_at: string
  ends_at: string
  location: string | null
  link: string | null
  notes: string | null
  reminder_minutes: number | null
  state: string
}

interface LembreteJson {
  id: number
  kind: TipoDeCompromisso
  title: string
  starts_at: string
  ends_at: string
}

/** Resultado de um ciclo da agenda (F6-1-T06). Perguntas e avisos viram notificações no main. */
export interface ResultadoDaSincronizacaoAgenda {
  enviados: number
  recebidos: number
  perguntas: string[]
  avisos: string[]
  agendaAusente: boolean
  /** Erro de envio num ciclo que tinha pergunta ou aviso (R12-27). */
  falha?: string | null
}

interface ResultadoDaSincronizacaoJson {
  enviados: number
  recebidos: number
  perguntas: string[]
  avisos: string[]
  agenda_ausente: boolean
  falha: string | null
}

interface AnaliseDeComentariosJson {
  inicio: string | null
  fim: string | null
  categorias: Record<string, number>
  temas: { tema: string; mencoes: number; exemplos: string[] }[]
  videos: {
    video_id: string
    categorias: Record<string, number>
    exemplos: Record<string, string[]>
  }[]
  ultima_coleta: string | null
  ultima_analise: string | null
  analise_semanal: boolean
}

function paraAnaliseDeComentarios(dado: AnaliseDeComentariosJson): AnaliseDeComentarios {
  return {
    inicio: dado.inicio,
    fim: dado.fim,
    categorias: dado.categorias,
    temas: dado.temas.map((t) => ({ tema: t.tema, mencoes: t.mencoes, exemplos: t.exemplos })),
    videos: dado.videos.map((v) => ({
      videoId: v.video_id,
      categorias: v.categorias,
      exemplos: v.exemplos,
    })),
    ultimaColeta: dado.ultima_coleta,
    ultimaAnalise: dado.ultima_analise,
    analiseSemanal: dado.analise_semanal,
  }
}

interface AgendaJson {
  connected: boolean
  calendar_id: string | null
  name: string
  sync: ModoDeSincronizacao
  requires_action?: boolean
  last_sync_at?: string
  recurring?: string[]
}

function paraAgenda(dado: AgendaJson): AgendaGoogle {
  return {
    connected: dado.connected,
    calendarId: dado.calendar_id,
    name: dado.name,
    sync: dado.sync,
    ...(dado.requires_action ? { requiresAction: true } : {}),
    ...(dado.last_sync_at ? { lastSyncAt: dado.last_sync_at } : {}),
    ...(dado.recurring ? { recurring: dado.recurring } : {}),
  }
}

function corpoDoCompromisso(dados: NovoCompromisso) {
  return {
    kind: dados.kind,
    title: dados.title,
    all_day: dados.allDay,
    starts_at: dados.startsAt,
    ends_at: dados.endsAt,
    location: dados.location,
    link: dados.link,
    notes: dados.notes,
    reminder_minutes: dados.reminderMinutes,
  }
}

function paraCompromisso(dado: CompromissoJson): Compromisso {
  return {
    id: dado.id,
    kind: dado.kind,
    title: dado.title,
    allDay: dado.all_day,
    startsAt: dado.starts_at,
    endsAt: dado.ends_at,
    location: dado.location,
    link: dado.link,
    notes: dado.notes,
    reminderMinutes: dado.reminder_minutes,
    state: dado.state,
  }
}

interface SugestaoPicoJson {
  id: number
  dia: number
  hora: number
  media_slot: number
  media_canal: number
  amostras: number
}

function paraSugestaoDePico(dado: SugestaoPicoJson): SugestaoDePico {
  return {
    id: dado.id,
    dia: dado.dia,
    hora: dado.hora,
    mediaSlot: dado.media_slot,
    mediaCanal: dado.media_canal,
    amostras: dado.amostras,
  }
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

  async listarMetricas(): Promise<ListaDeMetricas> {
    const dados = (await this.pedir('GET', '/api/v1/metricas')) as ListaMetricasJson
    return {
      ultimaColeta: dados.ultima_coleta,
      items: dados.itens.map((item) => ({
        publicacaoId: item.publicacao_id,
        videoId: item.video_id,
        titulo: item.titulo,
        inicio: item.inicio,
        fim: item.fim,
        coletadoEm: item.coletado_em,
        valores: item.valores,
      })),
      totais: dados.totais ?? [],
    }
  }

  async lerTabelaDePicos(): Promise<TabelaDePico[]> {
    const dados = (await this.pedir('GET', '/api/v1/peaks')) as { redes: TabelaDePico[] }
    return dados.redes.map(paraTabelaDePico)
  }

  async gravarJanelasDePico(rede: string, janelas: JanelaDePico[]): Promise<TabelaDePico> {
    const dados = await this.pedir('PUT', `/api/v1/peaks/${rede}`, { janelas })
    return paraTabelaDePico(dados as TabelaDePico)
  }

  async restaurarPicoPadrao(rede: string): Promise<TabelaDePico> {
    const dados = await this.pedir('POST', `/api/v1/peaks/${rede}/restaurar`)
    return paraTabelaDePico(dados as TabelaDePico)
  }

  async listarSugestoesPico(): Promise<ListaDeSugestoesPico> {
    const dados = (await this.pedir('GET', '/api/v1/sugestoes-pico')) as {
      itens: SugestaoPicoJson[]
    }
    return { items: dados.itens.map(paraSugestaoDePico) }
  }

  async decidirSugestaoPico(id: number, aceitar: boolean): Promise<SugestaoDePico> {
    const verbo = aceitar ? 'aceitar' : 'recusar'
    const dado = (await this.pedir(
      'POST',
      `/api/v1/sugestoes-pico/${id}/${verbo}`,
    )) as SugestaoPicoJson
    return paraSugestaoDePico(dado)
  }

  async listarCompromissos(): Promise<ListaDeCompromissos> {
    const dados = (await this.pedir('GET', '/api/v1/appointments')) as {
      items: CompromissoJson[]
    }
    return { items: dados.items.map(paraCompromisso) }
  }

  async criarCompromisso(novo: NovoCompromisso): Promise<Compromisso> {
    const dado = (await this.pedir(
      'POST',
      '/api/v1/appointments',
      corpoDoCompromisso(novo),
    )) as CompromissoJson
    return paraCompromisso(dado)
  }

  async atualizarCompromisso(compromissoId: number, dados: NovoCompromisso): Promise<Compromisso> {
    const dado = (await this.pedir(
      'PUT',
      `/api/v1/appointments/${compromissoId}`,
      corpoDoCompromisso(dados),
    )) as CompromissoJson
    return paraCompromisso(dado)
  }

  async cancelarCompromisso(compromissoId: number): Promise<Compromisso> {
    const dado = (await this.pedir(
      'POST',
      `/api/v1/appointments/${compromissoId}/cancelar`,
    )) as CompromissoJson
    return paraCompromisso(dado)
  }

  async statusAgendaGoogle(): Promise<AgendaGoogle> {
    return paraAgenda((await this.pedir('GET', '/api/v1/calendario')) as AgendaJson)
  }

  /** Token perdido (revogado ou expirado): a agenda passa a pedir reconexão (FL-04). */
  async marcarAgendaRequerAcao(): Promise<void> {
    await this.pedir('POST', '/api/v1/calendario/requer-acao')
  }

  /** O token vai só nesta chamada: o motor não o grava (RN-08). */
  async criarAgendaGoogle(accessToken: string): Promise<AgendaGoogle> {
    return paraAgenda(
      (await this.pedir('POST', '/api/v1/calendario/agenda', {
        access_token: accessToken,
      })) as AgendaJson,
    )
  }

  /** Um ciclo de sincronização (RF-31). O token vai só nesta chamada (RN-08). */
  async sincronizarAgendaGoogle(accessToken: string): Promise<ResultadoDaSincronizacaoAgenda> {
    const dado = (await this.pedir('POST', '/api/v1/calendario/sincronizar', {
      access_token: accessToken,
    })) as ResultadoDaSincronizacaoJson
    return {
      enviados: dado.enviados,
      recebidos: dado.recebidos,
      perguntas: dado.perguntas,
      avisos: dado.avisos,
      agendaAusente: dado.agenda_ausente,
      falha: dado.falha,
    }
  }

  /** Aba Comentários (RF-34): análise do canal e por vídeo, no período escolhido. */
  async lerAnaliseComentarios(
    inicio: string | null,
    fim: string | null,
  ): Promise<AnaliseDeComentarios> {
    const parametros = new URLSearchParams()
    if (inicio) parametros.set('inicio', inicio)
    if (fim) parametros.set('fim', fim)
    const consulta = parametros.toString()
    const dado = (await this.pedir(
      'GET',
      `/api/v1/comentarios/analise${consulta ? `?${consulta}` : ''}`,
    )) as AnaliseDeComentariosJson
    return paraAnaliseDeComentarios(dado)
  }

  /** "Analisar agora": só enfileira; o LLM roda no job, e só com comentários novos. */
  async analisarComentarios(): Promise<AnaliseAceita> {
    const dado = (await this.pedir('POST', '/api/v1/comentarios/analisar')) as { job_id: number }
    return { jobId: dado.job_id }
  }

  async definirSincronizacaoAgenda(modo: ModoDeSincronizacao): Promise<AgendaGoogle> {
    return paraAgenda(
      (await this.pedir('PUT', '/api/v1/calendario/sincronizacao', { mode: modo })) as AgendaJson,
    )
  }

  async lembretesVencidos(): Promise<ListaDeLembretes> {
    const dados = (await this.pedir('GET', '/api/v1/appointments/lembretes/vencidos')) as {
      items: LembreteJson[]
    }
    return {
      items: dados.items.map((item) => ({
        id: item.id,
        kind: item.kind,
        title: item.title,
        startsAt: item.starts_at,
        endsAt: item.ends_at,
      })),
    }
  }

  async coletarMetricas(): Promise<ColetaDeMetricas> {
    const dados = (await this.pedir('POST', '/api/v1/metricas/coleta')) as { job_id: number }
    return { jobId: dados.job_id }
  }

  /**
   * R12-38: as rotas do motor entregam em páginas, do mais antigo para o mais novo; parar na
   * primeira esconderia os registros novos. Pede as páginas seguintes até alcançar `total`.
   */
  private async listarTodasAsPaginas<T>(
    caminho: string,
    porPagina: number,
  ): Promise<{ items: T[]; total: number }> {
    const items: T[] = []
    for (;;) {
      const deslocamento = items.length === 0 ? '' : `&offset=${items.length}`
      const pagina = (await this.pedir('GET', `${caminho}?limit=${porPagina}${deslocamento}`)) as {
        items: T[]
        total: number
      }
      items.push(...pagina.items)
      if (pagina.items.length === 0 || items.length >= pagina.total) {
        return { items, total: pagina.total }
      }
    }
  }

  async listarJobs(porPagina = 200): Promise<ListaDeJobs> {
    const dados = await this.listarTodasAsPaginas<ListaJobsJson['items'][number]>(
      '/api/v1/jobs',
      porPagina,
    )
    return { items: dados.items.map(paraJob), total: dados.total }
  }

  async listarPublicacoes(): Promise<ListaDePublicacoes> {
    const dados = (await this.pedir('GET', '/api/v1/publications')) as {
      items: PublicacaoJson[]
      total: number
    }
    return { items: dados.items.map(paraPublicacao), total: dados.total }
  }

  async reagendarPublicacao(publicacaoId: number, agendadaPara: string): Promise<PublicacaoResumo> {
    const dados = await this.pedir('POST', `/api/v1/publications/${publicacaoId}/reagendar`, {
      scheduled_for: agendadaPara,
    })
    return paraPublicacao(dados as PublicacaoJson)
  }

  async buscarPublicacao(publicacaoId: number): Promise<DetalheDaPublicacao> {
    const dados = (await this.pedir('GET', `/api/v1/publications/${publicacaoId}`)) as DetalheJson
    return {
      ...paraPublicacao(dados),
      attempts: dados.attempts.map((t) => ({
        startedAt: t.started_at,
        finishedAt: t.finished_at,
        result: t.result,
        errorCode: t.error_code,
        errorMessage: t.error_message,
      })),
      jobs: dados.jobs.map((j) => ({
        id: j.id,
        state: j.state,
        attempts: j.attempts,
        error: j.error,
      })),
    }
  }

  async cancelarPublicacao(publicacaoId: number): Promise<PublicacaoResumo> {
    const dados = await this.pedir('POST', `/api/v1/publications/${publicacaoId}/cancelar`)
    return paraPublicacao(dados as PublicacaoJson)
  }

  async publicarAgora(publicacaoId: number): Promise<PublicacaoResumo> {
    const dados = await this.pedir('POST', `/api/v1/publications/${publicacaoId}/publicar-agora`)
    return paraPublicacao(dados as PublicacaoJson)
  }

  async remarcarParaProximoPico(publicacaoId: number): Promise<PublicacaoResumo> {
    const dados = await this.pedir(
      'POST',
      `/api/v1/publications/${publicacaoId}/remarcar-proximo-pico`,
    )
    return paraPublicacao(dados as PublicacaoJson)
  }

  async acaoNoJob(jobId: number, acao: AcaoDaFila): Promise<JobResumo> {
    const job = (await this.pedir(
      'POST',
      `/api/v1/jobs/${jobId}/${VERBO_DA_ACAO[acao]}`,
    )) as JobJson
    return paraJob(job)
  }

  async listarVideos(porPagina = 200): Promise<ListaDeVideos> {
    const dados = await this.listarTodasAsPaginas<ItemJson>('/api/v1/videos', porPagina)
    return { items: dados.items.map(paraVideo), total: dados.total }
  }

  async lerRevisao(videoId: number): Promise<RevisaoDoVideo> {
    return paraRevisao(
      (await this.pedir('GET', `/api/v1/videos/${videoId}/revisao`)) as RevisaoJson,
    )
  }

  async editarMetadados(
    videoId: number,
    rede: string,
    edicao: EdicaoDeMetadados,
  ): Promise<RevisaoDoVideo> {
    const corpo = {
      title: edicao.title,
      description: edicao.description,
      hashtags: edicao.hashtags,
      tags: edicao.tags,
    }
    const dados = await this.pedir('PUT', `/api/v1/videos/${videoId}/metadados/${rede}`, corpo)
    return paraRevisao(dados as RevisaoJson)
  }

  async aprovarRevisao(
    videoId: number,
    agendadoPara: string,
    impressoes?: ImpressoesDoTexto,
  ): Promise<RevisaoDoVideo> {
    const dados = await this.pedir('POST', `/api/v1/videos/${videoId}/aprovar`, {
      scheduled_for: agendadoPara,
      text_fingerprints: impressoes,
    })
    return paraRevisao(dados as RevisaoJson)
  }

  async agendarRedesFaltantes(videoId: number, agendadoPara: string): Promise<RevisaoDoVideo> {
    const dados = await this.pedir('POST', `/api/v1/videos/${videoId}/agendar-redes-faltantes`, {
      scheduled_for: agendadoPara,
    })
    return paraRevisao(dados as RevisaoJson)
  }

  async descartarRevisao(videoId: number): Promise<RevisaoDoVideo> {
    const dados = await this.pedir('POST', `/api/v1/videos/${videoId}/descartar`)
    return paraRevisao(dados as RevisaoJson)
  }

  async lerProximoPico(rede: string, itemId?: number): Promise<ProximoPico> {
    const consulta = itemId === undefined ? '' : `?item_id=${itemId}`
    const dados = (await this.pedir('GET', `/api/v1/peaks/${rede}/proximo${consulta}`)) as {
      rede: string
      fuso: string
      momento_utc: string | null
    }
    return { rede: dados.rede, fuso: dados.fuso, momentoUtc: dados.momento_utc }
  }

  async listarEtapas(videoId: number): Promise<EtapasDoVideo> {
    const dados = await this.pedir('GET', `/api/v1/videos/${videoId}/etapas`)
    return (dados as { etapas: EtapasDoVideo }).etapas
  }

  async salvarEtapas(videoId: number, mudancas: MudancasDeEtapas): Promise<EtapasDoVideo> {
    const dados = await this.pedir('PUT', `/api/v1/videos/${videoId}/etapas`, { etapas: mudancas })
    return (dados as { etapas: EtapasDoVideo }).etapas
  }

  /** Resposta crua do motor, com o corpo em fluxo, para o protocolo do player repassar. */
  video(videoId: number, range: string | null, sinal?: AbortSignal): Promise<Response> {
    return this.fetchImpl(`${this.opcoes.baseUrl}/api/v1/videos/${videoId}/video`, {
      headers: {
        Authorization: `Bearer ${this.opcoes.token}`,
        ...(range ? { Range: range } : {}),
      },
      signal: sinal,
    })
  }

  async listarMiniaturas(videoId: number): Promise<ListaDeMiniaturas> {
    const dados = await this.pedir('GET', `/api/v1/videos/${videoId}/miniaturas`)
    return paraMiniaturas(dados as MiniaturasJson)
  }

  async escolherMiniatura(videoId: number, derivadoId: number): Promise<ListaDeMiniaturas> {
    const dados = await this.pedir(
      'PUT',
      `/api/v1/videos/${videoId}/miniaturas/${derivadoId}/escolha`,
    )
    return paraMiniaturas(dados as MiniaturasJson)
  }

  async lerConfiguracoes(): Promise<ConfiguracoesDoUsuario> {
    return (await this.pedir('GET', '/api/v1/settings')) as ConfiguracoesDoUsuario
  }

  async gravarConfiguracoes(mudancas: MudancasDeConfiguracao): Promise<ConfiguracoesDoUsuario> {
    const corpo: Record<string, unknown> = {}
    // O motor guarda as chaves liga/desliga como texto ("true"/"false"), exceto a de Windows.
    for (const [chave, valor] of Object.entries(mudancas)) {
      corpo[chave] =
        typeof valor === 'boolean' && chave !== 'start_with_windows' ? String(valor) : valor
    }
    return (await this.pedir('PUT', '/api/v1/settings', corpo)) as ConfiguracoesDoUsuario
  }

  async lerRegraCrosspost(): Promise<RegraDeCrosspost> {
    return paraRegra(await this.pedir('GET', '/api/v1/regras-cross-posting'))
  }

  async gravarRegraCrosspost(regra: RegraDeCrosspost): Promise<RegraDeCrosspost> {
    const corpo = { networks: regra.redes, interval_minutes: regra.intervaloMinutos }
    return paraRegra(await this.pedir('PUT', '/api/v1/regras-cross-posting', corpo))
  }

  async definirChaveLlm(chave: string, provedor: string): Promise<void> {
    await this.pedir('PUT', '/api/v1/settings/llm-key', { api_key: chave, provider: provedor })
  }

  /** Uma chamada de teste ao provedor. Falha com `EngineRequestError` se a chave não passar. */
  async testarChaveLlm(provedor: string, modelo: string | null, chave: string): Promise<void> {
    await this.pedir('POST', '/api/v1/settings/llm-key/teste', {
      api_key: chave,
      provider: provedor,
      model: modelo,
    })
  }

  async baixarModeloTranscricao(modelo: string): Promise<ImportacaoAceita> {
    const dados = (await this.pedir('POST', '/api/v1/settings/transcription-model/download', {
      model: modelo,
      consent: true,
    })) as { job_id: number }
    return { jobId: dados.job_id }
  }

  async listarContas(): Promise<ContaDaRede[]> {
    const dados = (await this.pedir('GET', '/api/v1/accounts')) as { items: ContaJson[] }
    return dados.items.map(paraConta)
  }

  async conectarConta(dados: {
    network?: 'youtube' | 'instagram' | 'tiktok'
    display_name: string
    external_id: string
  }): Promise<ContaDaRede> {
    const conta = (await this.pedir('POST', '/api/v1/accounts', {
      network: 'youtube',
      ...dados,
    })) as ContaJson
    return paraConta(conta)
  }

  /** Empurra o access token da conta para a memória do motor (RN-08). */
  async definirTokenDaConta(
    id: number,
    token: string,
    expiraEm: string,
    renovado?: boolean,
  ): Promise<void> {
    await this.pedir('PUT', `/api/v1/accounts/${id}/token`, {
      access_token: token,
      expira_em: expiraEm,
      ...(renovado ? { renovado: true } : {}),
    })
  }

  /** Token perdido (revogado ou expirado): conta `requer_acao` e publicações pendentes também (R5-B5). */
  async marcarContaRequerAcao(id: number): Promise<void> {
    await this.pedir('POST', `/api/v1/accounts/${id}/requires-action`)
  }

  async desconectarConta(id: number): Promise<void> {
    await this.pedir('DELETE', `/api/v1/accounts/${id}`)
  }

  private async pedir(
    metodo: 'GET' | 'POST' | 'PUT' | 'DELETE',
    caminho: string,
    corpo?: unknown,
  ): Promise<unknown> {
    const resposta = await this.fetchImpl(`${this.opcoes.baseUrl}${caminho}`, {
      method: metodo,
      headers: {
        Authorization: `Bearer ${this.opcoes.token}`,
        ...(corpo !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: corpo !== undefined ? JSON.stringify(corpo) : undefined,
    })
    if (!resposta.ok) {
      const base = `o motor respondeu HTTP ${resposta.status}`
      // O 422 traz o motivo em texto (RN-04); a tela o mostra ao usuário.
      const motivo = resposta.status === 422 ? await motivoDoCorpo(resposta) : null
      throw new EngineRequestError(resposta.status, motivo === null ? base : `${base}: ${motivo}`)
    }
    // 204 não tem corpo.
    if (resposta.status === 204) return undefined
    return resposta.json()
  }
}

interface DetalheJson extends PublicacaoJson {
  attempts: {
    started_at: string
    finished_at: string | null
    result: string
    error_code: string | null
    error_message: string | null
  }[]
  jobs: { id: number; state: string; attempts: number; error: string | null }[]
}

interface PublicacaoJson {
  id: number
  item_id: number
  item_name: string
  account_id: number
  account_name: string
  network: string
  state: string
  scheduled_for: string | null
  external_id: string | null
  url: string | null
  stale_publish_at?: string | null
  stale_visibility?: PublicacaoResumo['staleVisibility']
  stale_text?: boolean
}

/** O motor manda também o padrão e o trecho citado, que a tela não usa. */
function paraTabelaDePico({ rede, janelas, fonte }: TabelaDePico): TabelaDePico {
  const { titulo, url, periodo } = fonte
  return { rede, janelas, fonte: { titulo, url, periodo } }
}

function paraRegra(dado: unknown): RegraDeCrosspost {
  const { networks, interval_minutes } = dado as { networks: string[]; interval_minutes: number }
  return { redes: networks, intervaloMinutos: interval_minutes }
}

function paraPublicacao(publicacao: PublicacaoJson): PublicacaoResumo {
  return {
    id: publicacao.id,
    itemId: publicacao.item_id,
    itemName: publicacao.item_name,
    accountId: publicacao.account_id,
    accountName: publicacao.account_name,
    network: publicacao.network,
    state: publicacao.state,
    scheduledFor: publicacao.scheduled_for,
    externalId: publicacao.external_id,
    url: publicacao.url,
    stalePublishAt: publicacao.stale_publish_at ?? null,
    staleVisibility: publicacao.stale_visibility ?? null,
    staleText: publicacao.stale_text ?? false,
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
    ...(job.publicacao_cancelada ? { publicacaoCancelada: true } : {}),
  }
}

function paraResultado(bruto: NonNullable<JobJson['result']>): ResultadoDeImportacao {
  return {
    imported: bruto.imported ?? 0,
    ignored: (bruto.ignored ?? []).map((i) => ({ path: i.path, reason: i.reason })),
    ...(bruto.item_ids ? { itemIds: bruto.item_ids } : {}),
  }
}

// Formato JSON do motor para a revisão (snake_case, como em `api/v1/schemas.py`).
interface ItemJson {
  id: number
  source_path: string
  state: string
  duration_ms: number | null
  approved_at: string | null
  scheduled_for: string | null
  warnings?: string[]
}

interface MiniaturasJson {
  items: Array<{
    id: number
    kind: string
    tempo_s: number | null
    escolhida: boolean
    data_url: string
  }>
}

function paraMiniaturas(dados: MiniaturasJson): ListaDeMiniaturas {
  return {
    items: dados.items.map((m) => ({
      id: m.id,
      kind: m.kind,
      tempoS: m.tempo_s,
      escolhida: m.escolhida,
      dataUrl: m.data_url,
    })),
  }
}

interface LimitesJson {
  title_max: number | null
  description_max: number | null
  tags_total_max: number | null
  tag_max: number | null
  forbidden_chars: string
  hashtags_max: number | null
  mentions_max: number | null
  description_utf16: boolean
}

function paraLimites(limites: LimitesJson | null): LimitesDaRede | null {
  if (limites === null) return null
  return {
    titleMax: limites.title_max,
    descriptionMax: limites.description_max,
    tagsTotalMax: limites.tags_total_max,
    tagMax: limites.tag_max,
    forbiddenChars: limites.forbidden_chars,
    hashtagsMax: limites.hashtags_max,
    mentionsMax: limites.mentions_max,
    descriptionUtf16: limites.description_utf16,
  }
}

interface RevisaoJson {
  item: ItemJson
  transcript: { language: string; text: string } | null
  networks_without_account?: string[]
  rule_networks?: string[]
  networks_to_schedule?: string[]
  networks_without_metadata?: Array<{ network: string; limits: LimitesJson | null }>
  metadata: Array<{
    network: string
    title: string
    description: string
    hashtags: string[]
    tags: string[]
    adjusted: boolean
    limits: LimitesJson | null
    fingerprint?: string
  }>
}

function paraVideo(item: ItemJson): VideoResumo {
  return {
    id: item.id,
    sourcePath: item.source_path,
    state: item.state,
    durationMs: item.duration_ms,
    scheduledFor: item.scheduled_for,
    ...(item.warnings?.length ? { warnings: item.warnings } : {}),
  }
}

function paraRevisao(dados: RevisaoJson): RevisaoDoVideo {
  return {
    item: {
      id: dados.item.id,
      sourcePath: dados.item.source_path,
      state: dados.item.state,
      durationMs: dados.item.duration_ms,
      approvedAt: dados.item.approved_at,
      scheduledFor: dados.item.scheduled_for,
      ...(dados.item.warnings?.length ? { warnings: dados.item.warnings } : {}),
    },
    transcript: dados.transcript,
    redesSemConta: dados.networks_without_account ?? [],
    redesDaRegra: dados.rule_networks ?? [],
    redesAAgendar: dados.networks_to_schedule ?? [],
    redesSemMetadados: (dados.networks_without_metadata ?? []).map((rede) => ({
      network: rede.network,
      limits: paraLimites(rede.limits),
    })),
    metadata: dados.metadata.map((linha) => ({
      network: linha.network,
      title: linha.title,
      description: linha.description,
      hashtags: linha.hashtags,
      tags: linha.tags,
      adjusted: linha.adjusted,
      limits: paraLimites(linha.limits),
      fingerprint: linha.fingerprint,
    })),
  }
}

interface ContaJson {
  id: number
  network: string
  display_name: string
  external_id: string
  state: string
  renovar_acesso?: boolean
}

function paraConta(conta: ContaJson): ContaDaRede {
  return {
    id: conta.id,
    network: conta.network,
    displayName: conta.display_name,
    externalId: conta.external_id,
    state: conta.state,
    ...(conta.renovar_acesso ? { tokenRecusado: true } : {}),
  }
}
