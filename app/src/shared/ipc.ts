// Contratos dos canais IPC, usados por main, preload e renderer.
// Este arquivo não pode importar nada de Node nem de Electron.

export const IPC_CHANNELS = {
  getVersion: 'app:get-version',
  engineGetStatus: 'engine:get-status',
  engineStatusChanged: 'engine:status-changed',
  openLogsFolder: 'app:open-logs-folder',
  importarCaminhos: 'videos:import',
  escolherItensParaImportar: 'videos:choose-items',
  escolherPastaParaImportar: 'videos:choose-folder',
  buscarJob: 'jobs:get',
  listarJobs: 'jobs:list',
  acaoNoJob: 'jobs:action',
  listarVideos: 'videos:list',
  lerRevisao: 'review:get',
  editarMetadados: 'review:edit-metadata',
  aprovarRevisao: 'review:approve',
  agendarRedesFaltantes: 'review:schedule-missing',
  descartarRevisao: 'review:discard',
  listarMiniaturas: 'review:list-thumbnails',
  escolherMiniatura: 'review:choose-thumbnail',
  listarEtapas: 'review:list-stages',
  urlDoVideo: 'review:video-url',
  salvarEtapas: 'review:save-stages',
  lerProximoPico: 'review:next-peak',
  lerConfiguracoes: 'settings:get',
  gravarConfiguracoes: 'settings:save',
  salvarChaveLlm: 'settings:save-llm-key',
  baixarModeloTranscricao: 'settings:download-transcription-model',
  lerRegraCrosspost: 'crosspost:get',
  gravarRegraCrosspost: 'crosspost:save',
  listarContas: 'accounts:list',
  conectarContaYoutube: 'accounts:connect-youtube',
  conectarContaInstagram: 'accounts:connect-instagram',
  conectarContaTikTok: 'accounts:connect-tiktok',
  desconectarConta: 'accounts:disconnect',
  listarPublicacoes: 'publications:list',
  reagendarPublicacao: 'publications:reschedule',
  cancelarPublicacao: 'publications:cancel',
  publicarAgora: 'publications:publish-now',
  remarcarParaProximoPico: 'publications:reschedule-next-peak',
  buscarPublicacao: 'publications:get',
  listarMetricas: 'metrics:list',
  listarCompromissos: 'appointments:list',
  criarCompromisso: 'appointments:create',
  atualizarCompromisso: 'appointments:update',
  cancelarCompromisso: 'appointments:cancel',
  lembretesVencidos: 'appointments:due-reminders',
  statusAgendaGoogle: 'calendar:status',
  conectarAgendaGoogle: 'calendar:connect',
  definirSincronizacaoAgenda: 'calendar:sync',
  lerTabelaDePicos: 'peaks:table:list',
  gravarJanelasDePico: 'peaks:table:save',
  restaurarPicoPadrao: 'peaks:table:restore',
  listarSugestoesPico: 'peaks:suggestions:list',
  decidirSugestaoPico: 'peaks:suggestions:decide',
  coletarMetricas: 'metrics:collect',
  lerAnaliseComentarios: 'comments:analysis:get',
  analisarComentarios: 'comments:analyze',
} as const

/** Item da biblioteca, como a tela Revisão o lista (RF-05). */
export interface VideoResumo {
  id: number
  sourcePath: string
  state: string
  durationMs: number | null
  scheduledFor: string | null
  /** Códigos de aviso da importação (vídeo longo ou grande, RF-01). */
  warnings?: string[]
}

export interface ListaDeVideos {
  items: VideoResumo[]
  total: number
}

/** Limites de uma rede (RN-04) para o contador da revisão. Valores nulos: sem limite conhecido. */
export interface LimitesDaRede {
  titleMax: number | null
  descriptionMax: number | null
  tagsTotalMax: number | null
  tagMax: number | null
  forbiddenChars: string
  /** Máximo de hashtags (RN-04); o motor recusa acima disso. */
  hashtagsMax: number | null
  /** Máximo de @menções na descrição (RN-04); o motor recusa acima disso. */
  mentionsMax: number | null
  /** A descrição (com as hashtags) é medida em unidades UTF-16 (TikTok) e não em caracteres. */
  descriptionUtf16: boolean
}

/** Metadados de um item para uma rede, como o motor os devolve (RF-04, RN-04). */
export interface MetadadosDaRede {
  network: string
  title: string
  description: string
  hashtags: string[]
  tags: string[]
  adjusted: boolean
  limits: LimitesDaRede | null
  /** Impressão do texto, calculada pelo motor (R12-48). */
  fingerprint?: string
}

export interface TranscricaoDoItem {
  language: string
  text: string
}

/** Quadro ou capa do vídeo listado na tela Revisão (RF-20); `dataUrl` é a imagem pronta para exibir. */
export interface MiniaturaDaRevisao {
  id: number
  kind: string
  tempoS: number | null
  escolhida: boolean
  dataUrl: string
}

export interface ListaDeMiniaturas {
  items: MiniaturaDaRevisao[]
}

/** Próximo horário de pico de uma rede, no fuso das Configurações (RF-11). `momentoUtc` é null sem tabela. */
export interface ProximoPico {
  rede: string
  fuso: string
  momentoUtc: string | null
}

export interface ItemDaRevisao {
  id: number
  sourcePath: string
  state: string
  durationMs: number | null
  approvedAt: string | null
  scheduledFor: string | null
  /** Códigos de aviso da importação (vídeo longo ou grande, RF-01). */
  warnings?: string[]
}

/** Revisão de um vídeo: transcrição, metadados por rede e estado da aprovação (RF-05). */
export interface RevisaoDoVideo {
  item: ItemDaRevisao
  transcript: TranscricaoDoItem | null
  metadata: MetadadosDaRede[]
  /** Redes da regra de cross-posting vigente, na ordem da regra (a primeira guia a sugestão de pico). */
  redesDaRegra: string[]
  /** Só em item em revisão: redes da regra sem metadados, para escrever à mão (FL-01). */
  redesSemMetadados?: Array<{ network: string; limits: LimitesDaRede | null }>
  /** Só ao aprovar: redes da regra sem conta conectada, que não foram agendadas (RN-03). */
  redesSemConta?: string[]
  /** Só em item aprovado: redes com metadados e conta conectada ainda sem publicação (D4-2). */
  redesAAgendar?: string[]
}

/** Rede -> impressão do texto exibido, que o motor confere ao aprovar (R12-48). */
export type ImpressoesDoTexto = Record<string, string>

/** Edição de metadados de uma rede. Os campos seguem o que o motor aceita (`MetadadosIn`). */
export interface EdicaoDeMetadados {
  title: string
  description: string
  hashtags: string[]
  tags: string[]
}

/** Limite de caracteres do texto de revisão, por segurança contra colagens enormes. */
export const MAX_TEXTO_DA_REVISAO = 20_000

export interface AppVersionResult {
  version: string
}

// Estado do motor local visto pelo renderer. "starting" até o health check responder.
export type EngineStatus = { state: 'starting' } | { state: 'ready' } | { state: 'failed' }

/** Limite de caminhos por importação, o mesmo do motor (`ImportarRequest`). */
export const MAX_CAMINHOS_POR_IMPORTACAO = 500

export interface ImportacaoAceita {
  jobId: number
}

/** Arquivo que a importação deixou de fora, com o motivo mostrado ao usuário (RF-01). */
export interface IgnoradoNaImportacao {
  path: string
  reason: string
}

export interface ResultadoDeImportacao {
  imported: number
  ignored: IgnoradoNaImportacao[]
  /** Ids dos itens criados por esta importação. */
  itemIds?: number[]
}

/** Visão de um job da fila, sem os campos internos que o renderer não usa. */
export interface JobResumo {
  id: number
  itemId: number | null
  kind: string
  state: string
  progress: number
  attempts: number
  error: string | null
  result: ResultadoDeImportacao | null
  /** Job de envio de uma publicação cancelada: não pode ser repetido (R18-02). */
  publicacaoCancelada?: boolean
}

export interface ListaDeJobs {
  items: JobResumo[]
  total: number
}

/** Última coleta de métricas de uma publicação do YouTube (RF-26). Datas em ISO 8601. */
export interface MetricaDaPublicacao {
  publicacaoId: number
  videoId: string
  titulo: string | null
  inicio: string
  fim: string
  coletadoEm: string
  valores: Record<string, number>
}

/** Soma das publicações de uma rede (RF-26). `null` quando não há dado a somar. */
export interface TotalPorRede {
  rede: string
  visualizacoes: number | null
  engajamento: number | null
}

export interface ListaDeMetricas {
  ultimaColeta: string | null
  items: MetricaDaPublicacao[]
  totais?: TotalPorRede[]
}

export interface ColetaDeMetricas {
  jobId: number
}

/** Redes com tabela de pico no motor (RF-11). */
export const REDES_COM_PICO = ['instagram', 'tiktok', 'youtube'] as const
/** Mesmo teto do motor: uma janela por hora da semana. */
export const MAXIMO_DE_JANELAS_DE_PICO = 7 * 24

/** Janela de pico [inicio, fim) num dia da semana (0 = segunda). */
export interface JanelaDePico {
  dia: number
  inicio: number
  fim: number
}

/** Tabela de pico de uma rede, com o estudo de onde saiu o padrão (RF-11, RN-16). */
export interface TabelaDePico {
  rede: string
  janelas: JanelaDePico[]
  fonte: { titulo: string; url: string; periodo: string }
}

/** Sugestão de horário de pico a partir das métricas do canal (RF-28). */
export interface SugestaoDePico {
  id: number
  dia: number
  hora: number
  mediaSlot: number
  mediaCanal: number
  amostras: number
}

export interface ListaDeSugestoesPico {
  items: SugestaoDePico[]
}

/** Tipos de compromisso da EF (RF-30). */
/** Estado da agenda "YouChannel" no Google Agenda (RF-31). O token nunca sai do main. */
/** O que sincronizar com a agenda (RF-31): tudo, só compromissos ou só publicações. */
export const MODOS_DE_SINCRONIZACAO = ['tudo', 'compromissos', 'publicacoes'] as const
export type ModoDeSincronizacao = (typeof MODOS_DE_SINCRONIZACAO)[number]

export interface AgendaGoogle {
  connected: boolean
  calendarId: string | null
  name: string
  sync: ModoDeSincronizacao
  /** Token revogado ou expirado: o usuário precisa reconectar (FL-04). */
  requiresAction?: boolean
  /** Último ciclo sem falha, em UTC; ausente se nunca houve. */
  lastSyncAt?: string
  /** Eventos recorrentes do Google, dos quais só a primeira ocorrência entra. */
  recurring?: string[]
}

export const TIPOS_DE_COMPROMISSO = ['gravacao', 'reuniao', 'parceria', 'prazo', 'outro'] as const
export type TipoDeCompromisso = (typeof TIPOS_DE_COMPROMISSO)[number]

/** Compromisso como o motor o devolve: datas em UTC (RN-09). */
export interface Compromisso {
  id: number
  kind: TipoDeCompromisso
  title: string
  allDay: boolean
  startsAt: string
  endsAt: string
  location: string | null
  link: string | null
  notes: string | null
  reminderMinutes: number | null
  state: string
}

/** Dados para criar um compromisso. As datas chegam com fuso. */
export interface NovoCompromisso {
  kind: TipoDeCompromisso
  title: string
  allDay: boolean
  startsAt: string
  endsAt: string
  location: string | null
  link: string | null
  notes: string | null
  reminderMinutes: number | null
}

export interface ListaDeCompromissos {
  items: Compromisso[]
}

/** Lembrete que venceu agora; o motor devolve cada um uma única vez (RF-30). */
export interface LembreteVencido {
  id: number
  kind: TipoDeCompromisso
  title: string
  startsAt: string
  endsAt: string
}

export interface ListaDeLembretes {
  items: LembreteVencido[]
}

/** Ações que a tela Fila pode pedir ao motor (RF-02). */
export const ACOES_DA_FILA = ['pausar', 'retomar', 'cancelar', 'repetir'] as const
export type AcaoDaFila = (typeof ACOES_DA_FILA)[number]

/** Publicação agendada, como a tela Calendário a mostra (RF-13). Datas em ISO com fuso (UTC). */
export interface PublicacaoResumo {
  id: number
  itemId: number
  /** Nome do arquivo de origem do vídeo (RF-16: a notificação mostra o item). */
  itemName: string
  accountId: number
  accountName: string
  network: string
  state: string
  scheduledFor: string | null
  externalId: string | null
  url: string | null
  /** R10-16: horário antigo com que o YouTube ficou (ajustar no Studio). */
  stalePublishAt?: string | null
  /** R12-4: visibilidade antiga com que o YouTube ficou (ajustar no Studio). */
  staleVisibility?: 'public' | 'unlisted' | 'private' | null
  /** R12-36: a rede ficou com o texto antigo do vídeo (ajustar na rede). */
  staleText?: boolean
}

export interface ListaDePublicacoes {
  items: PublicacaoResumo[]
  total: number
}

/** Uma tentativa de envio de uma publicação (RF-14). `error_message` vem sem segredos. */
export interface TentativaDaPublicacao {
  startedAt: string
  finishedAt: string | null
  result: string
  errorCode: string | null
  errorMessage: string | null
}

/** Job de envio de uma publicação, como a fila o mostra (RF-14). */
export interface JobDaPublicacao {
  id: number
  state: string
  attempts: number
  error: string | null
}

/** Publicação com o histórico de tentativas e os jobs de envio (RF-14). */
export interface DetalheDaPublicacao extends PublicacaoResumo {
  attempts: TentativaDaPublicacao[]
  jobs: JobDaPublicacao[]
}

// API exposta ao renderer pelo preload (contextBridge). Nada de Node aqui.
/** Tema do canal (RF-33): menções contadas no app e até 3 comentários de exemplo. */
export interface TemaDeComentarios {
  tema: string
  mencoes: number
  exemplos: string[]
}

/** Um vídeo na aba Comentários (RF-34): contagens por tipo e até 3 exemplos por tipo. */
export interface VideoDeComentarios {
  videoId: string
  categorias: Record<string, number>
  exemplos: Record<string, string[]>
}

export interface AnaliseDeComentarios {
  inicio: string | null
  fim: string | null
  categorias: Record<string, number>
  temas: TemaDeComentarios[]
  videos: VideoDeComentarios[]
  ultimaColeta: string | null
  ultimaAnalise: string | null
  analiseSemanal: boolean
}

export interface AnaliseAceita {
  jobId: number
}

/** Valida o período da aba Comentários: duas datas `AAAA-MM-DD` ou `null`. */
export function validaPeriodoDeComentarios(args: readonly unknown[]): {
  inicio: string | null
  fim: string | null
} {
  if (args.length !== 2) throw new Error('comments:analysis:get espera início e fim')
  const [inicio, fim] = args
  const valido = (valor: unknown): valor is string | null =>
    valor === null || (typeof valor === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(valor))
  if (!valido(inicio) || !valido(fim)) throw new Error('período de comentários inválido')
  return { inicio, fim }
}

export interface YouChannelApi {
  getVersion: () => Promise<AppVersionResult>
  getEngineStatus: () => Promise<EngineStatus>
  onEngineStatusChanged: (listener: (status: EngineStatus) => void) => () => void
  openLogsFolder: () => Promise<void>
  importarCaminhos: (caminhos: string[]) => Promise<ImportacaoAceita>
  /** Seletor só de arquivos: Windows e Linux não misturam arquivo e pasta num diálogo (RF-01). */
  escolherItensParaImportar: () => Promise<string[]>
  /** Seletor só de pasta (RF-01). */
  escolherPastaParaImportar: () => Promise<string[]>
  buscarJob: (jobId: number) => Promise<JobResumo>
  listarJobs: () => Promise<ListaDeJobs>
  listarMetricas: () => Promise<ListaDeMetricas>
  statusAgendaGoogle: () => Promise<AgendaGoogle>
  conectarAgendaGoogle: () => Promise<AgendaGoogle>
  definirSincronizacaoAgenda: (modo: ModoDeSincronizacao) => Promise<AgendaGoogle>
  listarCompromissos: () => Promise<ListaDeCompromissos>
  criarCompromisso: (novo: NovoCompromisso) => Promise<Compromisso>
  atualizarCompromisso: (compromissoId: number, dados: NovoCompromisso) => Promise<Compromisso>
  cancelarCompromisso: (compromissoId: number) => Promise<Compromisso>
  lembretesVencidos: () => Promise<ListaDeLembretes>
  lerTabelaDePicos: () => Promise<TabelaDePico[]>
  gravarJanelasDePico: (rede: string, janelas: JanelaDePico[]) => Promise<TabelaDePico>
  restaurarPicoPadrao: (rede: string) => Promise<TabelaDePico>
  listarSugestoesPico: () => Promise<ListaDeSugestoesPico>
  decidirSugestaoPico: (id: number, aceitar: boolean) => Promise<SugestaoDePico>
  coletarMetricas: () => Promise<ColetaDeMetricas>
  lerAnaliseComentarios: (
    inicio: string | null,
    fim: string | null,
  ) => Promise<AnaliseDeComentarios>
  analisarComentarios: () => Promise<AnaliseAceita>
  acaoNoJob: (jobId: number, acao: AcaoDaFila) => Promise<JobResumo>
  listarVideos: () => Promise<ListaDeVideos>
  lerRevisao: (videoId: number) => Promise<RevisaoDoVideo>
  editarMetadados: (
    videoId: number,
    rede: string,
    edicao: EdicaoDeMetadados,
  ) => Promise<RevisaoDoVideo>
  aprovarRevisao: (
    videoId: number,
    agendadoPara: string,
    impressoes?: ImpressoesDoTexto,
  ) => Promise<RevisaoDoVideo>
  agendarRedesFaltantes: (videoId: number, agendadoPara: string) => Promise<RevisaoDoVideo>
  descartarRevisao: (videoId: number) => Promise<RevisaoDoVideo>
  listarMiniaturas: (videoId: number) => Promise<ListaDeMiniaturas>
  /** URL do vídeo que seria publicado, atendida pelo main; não revela o caminho do arquivo. */
  urlDoVideo: (videoId: number) => Promise<string>
  escolherMiniatura: (videoId: number, derivadoId: number) => Promise<ListaDeMiniaturas>
  listarEtapas: (videoId: number) => Promise<EtapasDoVideo>
  salvarEtapas: (videoId: number, mudancas: MudancasDeEtapas) => Promise<EtapasDoVideo>
  lerProximoPico: (rede: string, itemId?: number) => Promise<ProximoPico>
  /** Caminho real de um arquivo ou pasta arrastado (Electron `webUtils`; não passa pelo IPC). */
  caminhoDoArquivo: (arquivo: File) => string
  lerConfiguracoes: () => Promise<ConfiguracoesDoUsuario>
  gravarConfiguracoes: (mudancas: MudancasDeConfiguracao) => Promise<ConfiguracoesDoUsuario>
  salvarChaveLlm: (provedor: string, modelo: string | null, chave: string) => Promise<void>
  baixarModeloTranscricao: (modelo: string) => Promise<ImportacaoAceita>
  lerRegraCrosspost: () => Promise<RegraDeCrosspost>
  gravarRegraCrosspost: (regra: RegraDeCrosspost) => Promise<RegraDeCrosspost>
  listarContas: () => Promise<ContaDaRede[]>
  conectarContaYoutube: () => Promise<ContaDaRede>
  conectarContaInstagram: () => Promise<ContaDaRede>
  conectarContaTikTok: () => Promise<ContaDaRede>
  desconectarConta: (id: number) => Promise<void>
  listarPublicacoes: () => Promise<ListaDePublicacoes>
  reagendarPublicacao: (publicacaoId: number, agendadaPara: string) => Promise<PublicacaoResumo>
  cancelarPublicacao: (publicacaoId: number) => Promise<PublicacaoResumo>
  publicarAgora: (publicacaoId: number) => Promise<PublicacaoResumo>
  remarcarParaProximoPico: (publicacaoId: number) => Promise<PublicacaoResumo>
  buscarPublicacao: (publicacaoId: number) => Promise<DetalheDaPublicacao>
}

/** Os canais de consulta não recebem argumentos; qualquer argumento é rejeitado no main. */
export function hasNoArguments(args: readonly unknown[]): boolean {
  return args.length === 0
}

/**
 * Valida a entrada de `videos:import` no main: uma lista de caminhos não vazia, com texto em
 * cada item e no máximo `MAX_CAMINHOS_POR_IMPORTACAO`. Qualquer outra forma é rejeitada.
 */
export function validaCaminhos(args: readonly unknown[]): string[] {
  if (args.length !== 1) throw new Error('videos:import espera uma lista de caminhos')
  const [caminhos] = args
  const valida =
    Array.isArray(caminhos) &&
    caminhos.length > 0 &&
    caminhos.length <= MAX_CAMINHOS_POR_IMPORTACAO &&
    caminhos.every((c) => typeof c === 'string' && c.trim() !== '')
  if (!valida) throw new Error('lista de caminhos inválida')
  return caminhos as string[]
}

/** Valida o ID do job em `jobs:get`: inteiro positivo. */
export function validaJobId(args: readonly unknown[]): number {
  if (args.length !== 1) throw new Error('jobs:get espera o ID do job')
  const [id] = args
  if (typeof id !== 'number' || !Number.isSafeInteger(id) || id <= 0) {
    throw new Error('ID de job inválido')
  }
  return id
}

/** Valida `jobs:action`: ID do job e uma ação conhecida da fila. */
export function validaAcaoNaFila(args: readonly unknown[]): { jobId: number; acao: AcaoDaFila } {
  if (args.length !== 2) throw new Error('jobs:action espera o ID do job e a ação')
  const [jobId, acao] = args
  if (typeof jobId !== 'number' || !Number.isSafeInteger(jobId) || jobId <= 0) {
    throw new Error('ID de job inválido')
  }
  if (typeof acao !== 'string' || !(ACOES_DA_FILA as readonly string[]).includes(acao)) {
    throw new Error('ação de fila inválida')
  }
  return { jobId, acao: acao as AcaoDaFila }
}

/** Valida `publications:reschedule`: ID da publicação e data com fuso (RN-09). */
export function validaReagendamento(args: readonly unknown[]): {
  publicacaoId: number
  agendadaPara: string
} {
  if (args.length !== 2) throw new Error('publications:reschedule espera o ID e a data')
  const [publicacaoId, agendadaPara] = args
  if (!idValido(publicacaoId)) throw new Error('ID de publicação inválido')
  if (typeof agendadaPara !== 'string' || !REGEX_DATA_COM_FUSO.test(agendadaPara)) {
    throw new Error('data de publicação sem fuso')
  }
  return { publicacaoId, agendadaPara }
}

/** Valida o ID da publicação em `publications:cancel`. */
export function janelaDePicoValida(janela: unknown): janela is JanelaDePico {
  if (!objetoSimples(janela)) return false
  const { dia, inicio, fim } = janela
  return (
    [dia, inicio, fim].every((n) => typeof n === 'number' && Number.isInteger(n)) &&
    (dia as number) >= 0 &&
    (dia as number) <= 6 &&
    (inicio as number) >= 0 &&
    (inicio as number) < (fim as number) &&
    (fim as number) <= 24
  )
}

function redeComPico(rede: unknown): string {
  if (typeof rede !== 'string' || !(REDES_COM_PICO as readonly string[]).includes(rede)) {
    throw new Error('rede sem tabela de pico')
  }
  return rede
}

/** Valida `peaks:table:save`: rede com tabela e janelas dentro dos limites do motor (RF-11). */
export function validaJanelasDePico(args: readonly unknown[]): {
  rede: string
  janelas: JanelaDePico[]
} {
  if (args.length !== 2) throw new Error('peaks:table:save espera a rede e as janelas')
  const [rede, janelas] = args
  if (
    !Array.isArray(janelas) ||
    janelas.length > MAXIMO_DE_JANELAS_DE_PICO ||
    !janelas.every(janelaDePicoValida)
  ) {
    throw new Error('janelas de pico inválidas')
  }
  return {
    rede: redeComPico(rede),
    janelas: janelas.map(({ dia, inicio, fim }) => ({ dia, inicio, fim })),
  }
}

/** Valida `peaks:table:restore`: só a rede. */
export function validaRedeDaTabelaDePico(args: readonly unknown[]): string {
  if (args.length !== 1) throw new Error('peaks:table:restore espera a rede')
  return redeComPico(args[0])
}

/** Decisão sobre uma sugestão de pico: aceitar (grava na tabela) ou recusar (RF-28). */
export function validaDecisaoDeSugestao(args: readonly unknown[]): {
  id: number
  aceitar: boolean
} {
  if (args.length !== 2) throw new Error('peaks:suggestions:decide espera o ID e a decisão')
  const [id, aceitar] = args
  if (!idValido(id)) throw new Error('ID de sugestão inválido')
  if (typeof aceitar !== 'boolean') throw new Error('decisão de sugestão inválida')
  return { id, aceitar }
}

/** Valida o pedido de criação de compromisso no canal IPC (RF-30). */
export function validaNovoCompromisso(args: readonly unknown[]): NovoCompromisso {
  if (args.length !== 1) throw new Error('appointments:create espera um compromisso')
  const [dados] = args
  if (typeof dados !== 'object' || dados === null) throw new Error('compromisso inválido')
  const campos = dados as Record<string, unknown>
  const { kind, title, allDay, startsAt, endsAt } = campos
  if (typeof kind !== 'string' || !(TIPOS_DE_COMPROMISSO as readonly string[]).includes(kind)) {
    throw new Error('tipo de compromisso inválido')
  }
  if (typeof title !== 'string' || title.trim() === '' || title.length > 200) {
    throw new Error('título do compromisso inválido')
  }
  if (typeof allDay !== 'boolean') throw new Error('dia inteiro inválido')
  if (typeof startsAt !== 'string' || typeof endsAt !== 'string') {
    throw new Error('datas do compromisso inválidas')
  }
  const inicio = Date.parse(startsAt)
  const fim = Date.parse(endsAt)
  if (Number.isNaN(inicio) || Number.isNaN(fim) || fim <= inicio) {
    throw new Error('o fim precisa ser depois do início')
  }
  const lembrete = campos.reminderMinutes
  if (lembrete !== null && (!Number.isSafeInteger(lembrete) || (lembrete as number) < 0)) {
    throw new Error('lembrete inválido')
  }
  return {
    kind: kind as TipoDeCompromisso,
    title: title.trim(),
    allDay,
    startsAt,
    endsAt,
    location: textoOpcional(campos.location),
    link: textoOpcional(campos.link),
    notes: textoOpcional(campos.notes),
    reminderMinutes: lembrete as number | null,
  }
}

function textoOpcional(valor: unknown): string | null {
  return typeof valor === 'string' && valor.trim() !== '' ? valor.trim() : null
}

/** Valida o pedido de edição de compromisso: ID e dados, com as regras da criação (RF-30). */
export function validaEdicaoDeCompromisso(args: readonly unknown[]): {
  compromissoId: number
  dados: NovoCompromisso
} {
  if (args.length !== 2) throw new Error('appointments:update espera o ID e o compromisso')
  const [compromissoId, dados] = args
  if (!idValido(compromissoId)) throw new Error('ID de compromisso inválido')
  return { compromissoId, dados: validaNovoCompromisso([dados]) }
}

export function validaIdDoCompromisso(args: readonly unknown[]): number {
  if (args.length !== 1) throw new Error('appointments:cancel espera o ID do compromisso')
  const [compromissoId] = args
  if (!idValido(compromissoId)) throw new Error('ID de compromisso inválido')
  return compromissoId
}

export function validaIdDaPublicacao(args: readonly unknown[]): number {
  if (args.length !== 1) throw new Error('publications:cancel espera o ID da publicação')
  const [publicacaoId] = args
  if (!idValido(publicacaoId)) throw new Error('ID de publicação inválido')
  return publicacaoId
}

const MAX_CAMPO_DE_METADADO = 500
const MAX_ITENS_DE_LISTA = 100
const REGEX_DATA_COM_FUSO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/

function idValido(valor: unknown): valor is number {
  return typeof valor === 'number' && Number.isSafeInteger(valor) && valor > 0
}

function listaDeTextos(valor: unknown, maximo: number): valor is string[] {
  return (
    Array.isArray(valor) &&
    valor.length <= maximo &&
    valor.every((t) => typeof t === 'string' && t.length <= MAX_CAMPO_DE_METADADO)
  )
}

/** Valida um ID de vídeo em `review:get` e `review:discard`. */
export function validaVideoDaRevisao(args: readonly unknown[], canal: string): number {
  if (args.length !== 1) throw new Error(`${canal} espera o ID do vídeo`)
  const [videoId] = args
  if (!idValido(videoId)) throw new Error('ID de vídeo inválido')
  return videoId
}

/** Protocolo do main por onde o player da Revisão recebe o vídeo (a CSP o libera em media-src). */
export const PROTOCOLO_DO_VIDEO = 'youchannel-video'

/** Valida `review:next-peak`: o nome da rede e, se houver, o ID do item (R12-11). */
export function validaRedeDoPico(args: readonly unknown[]): { rede: string; itemId?: number } {
  if (args.length < 1 || args.length > 2) throw new Error('review:next-peak espera a rede')
  const [rede, itemId] = args
  if (typeof rede !== 'string' || !/^[a-z_]{1,32}$/.test(rede)) throw new Error('rede inválida')
  if (args.length === 1) return { rede }
  if (!idValido(itemId)) throw new Error('ID de vídeo inválido')
  return { rede, itemId }
}

/** Valida `review:choose-thumbnail`: ID do vídeo e ID do quadro ou da capa escolhida. */
export function validaEscolhaDeMiniatura(args: readonly unknown[]): {
  videoId: number
  derivadoId: number
} {
  if (args.length !== 2) throw new Error('review:choose-thumbnail espera vídeo e miniatura')
  const [videoId, derivadoId] = args
  if (!idValido(videoId)) throw new Error('ID de vídeo inválido')
  if (!idValido(derivadoId)) throw new Error('ID de miniatura inválido')
  return { videoId, derivadoId }
}

/** Valida `review:edit-metadata`: ID do vídeo, rede e os campos editáveis da revisão. */
export function validaEdicaoDeMetadados(args: readonly unknown[]): {
  videoId: number
  rede: string
  edicao: EdicaoDeMetadados
} {
  if (args.length !== 3) throw new Error('review:edit-metadata espera vídeo, rede e metadados')
  const [videoId, rede, edicao] = args
  if (!idValido(videoId)) throw new Error('ID de vídeo inválido')
  if (typeof rede !== 'string' || !/^[a-z_]{1,32}$/.test(rede)) throw new Error('rede inválida')
  const campos = edicao as Partial<Record<keyof EdicaoDeMetadados, unknown>> | null
  const valida =
    typeof campos === 'object' &&
    campos !== null &&
    typeof campos.title === 'string' &&
    campos.title.trim() !== '' &&
    campos.title.length <= MAX_CAMPO_DE_METADADO &&
    typeof campos.description === 'string' &&
    campos.description.length <= MAX_TEXTO_DA_REVISAO &&
    listaDeTextos(campos.hashtags, MAX_ITENS_DE_LISTA) &&
    listaDeTextos(campos.tags, MAX_ITENS_DE_LISTA)
  if (!valida) throw new Error('metadados inválidos')
  return { videoId, rede, edicao: campos as EdicaoDeMetadados }
}

/** Valida `review:approve`: ID do vídeo e horário com fuso (RN-09: o motor guarda em UTC). */
export function validaAprovacao(args: readonly unknown[]): {
  videoId: number
  agendadoPara: string
} {
  if (args.length !== 2) throw new Error('review:approve espera vídeo e horário')
  const [videoId, agendadoPara] = args
  if (!idValido(videoId)) throw new Error('ID de vídeo inválido')
  if (
    typeof agendadoPara !== 'string' ||
    !REGEX_DATA_COM_FUSO.test(agendadoPara) ||
    Number.isNaN(Date.parse(agendadoPara))
  ) {
    throw new Error('horário de agendamento inválido')
  }
  return { videoId, agendadoPara }
}

/** Valida o terceiro argumento de `review:approve`: rede -> impressão do texto (R12-48). */
export function validaImpressoes(valor: unknown): ImpressoesDoTexto {
  if (
    typeof valor !== 'object' ||
    valor === null ||
    Array.isArray(valor) ||
    !Object.values(valor).every((impressao) => typeof impressao === 'string')
  ) {
    throw new Error('impressões do texto inválidas')
  }
  return valor as ImpressoesDoTexto
}

/** Valida `review:save-stages`: ID do vídeo e a escolha de cada etapa (true, false ou null). */
export function validaEtapasDoVideo(args: readonly unknown[]): {
  videoId: number
  mudancas: MudancasDeEtapas
} {
  if (args.length !== 2) throw new Error('review:save-stages espera vídeo e etapas')
  const [videoId, mudancas] = args
  if (!idValido(videoId)) throw new Error('ID de vídeo inválido')
  if (!objetoSimples(mudancas)) throw new Error('etapas inválidas')
  const aceitas: MudancasDeEtapas = {}
  for (const [etapa, valor] of Object.entries(mudancas)) {
    if (!(ETAPAS_DA_EDICAO as readonly string[]).includes(etapa)) {
      throw new Error(`etapa desconhecida: ${etapa}`)
    }
    if (valor !== null && typeof valor !== 'boolean')
      throw new Error(`valor inválido para ${etapa}`)
    aceitas[etapa] = valor
  }
  return { videoId, mudancas: aceitas }
}

// ---- Configurações (RF-22) e contas (RF-07) ----

/** Chaves de configuração que o motor grava. As demais de RF-22 aparecem desligadas na tela. */
export const CHAVES_DE_CONFIGURACAO = [
  'work_folder',
  'llm_provider',
  'llm_model',
  'transcription_model',
  'transcription_language',
  'metadata_language',
  'timezone',
  'review_mode',
  'start_with_windows',
  'silence_cut_enabled',
  'silence_threshold_db',
  'silence_min_duration_s',
  'reframe_enabled',
  'captions_enabled',
  'thumbnails_enabled',
  'cleanup_enabled',
  'cleanup_raw_to_trash',
  'youtube_visibility',
] as const
export type ChaveDeConfiguracao = (typeof CHAVES_DE_CONFIGURACAO)[number]

/** Chaves de configuração que são liga/desliga (o motor guarda as de limpeza como "1"/"0"). */
export const CHAVES_BOOLEANAS: readonly string[] = [
  'start_with_windows',
  'silence_cut_enabled',
  'reframe_enabled',
  'captions_enabled',
  'thumbnails_enabled',
  'cleanup_enabled',
  'cleanup_raw_to_trash',
]

/** Chaves numéricas, com a mesma faixa que o motor valida (RF-18). */
export const FAIXAS_NUMERICAS: Readonly<Record<string, { min: number; max: number }>> = {
  silence_threshold_db: { min: -90, max: 0 },
  silence_min_duration_s: { min: 0.1, max: 60 },
}

/** Número decimal com ponto ou vírgula, dentro da faixa. */
function numeroNaFaixa(texto: string, faixa: { min: number; max: number }): boolean {
  const normalizado = texto.trim().replace(',', '.')
  if (!/^-?\d+(\.\d+)?$/.test(normalizado)) return false
  const numero = Number(normalizado)
  return numero >= faixa.min && numero <= faixa.max
}

/** Etapas de edição escolhíveis por vídeo na Revisão (RF-22, F4-T06). */
export const ETAPAS_DA_EDICAO = ['corte', 'reenquadramento', 'legendas', 'quadros'] as const

export interface EstadoDaEtapa {
  ativa: boolean
  personalizada: boolean
}

/** Estado de cada etapa de um vídeo: se está ligada e se a escolha é deste vídeo. */
export type EtapasDoVideo = Record<string, EstadoDaEtapa>

/** Escolha por etapa: true/false para este vídeo, null para voltar ao padrão. */
export type MudancasDeEtapas = Record<string, boolean | null>

/** Valores como o motor os devolve (texto), com o padrão quando nada foi gravado. */
export interface ConfiguracoesDoUsuario {
  values: Record<string, string>
}

/** Mudanças enviadas à tela Configurações. Só chaves de `CHAVES_DE_CONFIGURACAO`. */
export type MudancasDeConfiguracao = Partial<Record<ChaveDeConfiguracao, string | boolean>>

export const PROVEDORES_DE_LLM = ['anthropic', 'openai', 'gemini'] as const
/** Redes com adaptador de publicação, as únicas que entram na regra de cross-posting (RF-12). */
export const REDES_DE_CROSSPOST = ['youtube', 'instagram', 'tiktok'] as const

/** Mesmo teto do motor: 7 dias. */
export const INTERVALO_MAXIMO_ENTRE_REDES_MIN = 7 * 24 * 60

export interface RegraDeCrosspost {
  /** Redes na ordem de publicação. */
  redes: string[]
  /** Minutos entre uma rede e a seguinte; 0 publica em todas ao mesmo tempo (RN-10). */
  intervaloMinutos: number
}

export const MODELOS_DE_TRANSCRICAO = ['tiny', 'base', 'small', 'medium', 'large-v3'] as const

export interface ContaDaRede {
  /** A rede recusou o token (401): o main força a renovação (R17-03). */
  tokenRecusado?: boolean
  id: number
  network: string
  displayName: string
  externalId: string
  state: string
}

const MAX_CHAVE_LLM = 512

function objetoSimples(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === 'object' && valor !== null && !Array.isArray(valor)
}

/** Valida `settings:save`: só chaves conhecidas, com texto ou booleano. */
export function validaMudancasDeConfiguracao(args: readonly unknown[]): MudancasDeConfiguracao {
  if (args.length !== 1) throw new Error('settings:save espera as mudanças')
  const [mudancas] = args
  if (!objetoSimples(mudancas)) throw new Error('mudanças de configuração inválidas')
  const aceitas: MudancasDeConfiguracao = {}
  for (const [chave, valor] of Object.entries(mudancas)) {
    if (!(CHAVES_DE_CONFIGURACAO as readonly string[]).includes(chave)) {
      throw new Error(`configuração desconhecida: ${chave}`)
    }
    const aceitaTexto = typeof valor === 'string' && valor.length <= 256
    if (CHAVES_BOOLEANAS.includes(chave)) {
      if (typeof valor !== 'boolean') throw new Error(`${chave} precisa ser booleano`)
    } else if (!aceitaTexto) {
      throw new Error(`valor inválido para ${chave}`)
    }
    const faixa = FAIXAS_NUMERICAS[chave]
    if (faixa && !numeroNaFaixa(valor as string, faixa)) {
      throw new Error(`valor inválido para ${chave}`)
    }
    ;(aceitas as Record<string, unknown>)[chave] = valor
  }
  return aceitas
}

/** Valida `settings:save-llm-key`: provedor conhecido, modelo opcional e chave não vazia. */
export function validaChaveLlm(args: readonly unknown[]): {
  provedor: string
  modelo: string | null
  chave: string
} {
  if (args.length !== 3) throw new Error('settings:save-llm-key espera provedor, modelo e chave')
  const [provedor, modelo, chave] = args
  if (
    typeof provedor !== 'string' ||
    !(PROVEDORES_DE_LLM as readonly string[]).includes(provedor)
  ) {
    throw new Error('provedor de LLM inválido')
  }
  if (modelo !== null && (typeof modelo !== 'string' || modelo.length > 128)) {
    throw new Error('modelo de LLM inválido')
  }
  if (typeof chave !== 'string' || chave.trim() === '' || chave.length > MAX_CHAVE_LLM) {
    throw new Error('chave de LLM inválida')
  }
  return { provedor, modelo: modelo === '' ? null : modelo, chave: chave.trim() }
}

/** Valida o download do modelo: precisa de modelo conhecido e do consentimento explícito. */
export function validaDownloadDeModelo(args: readonly unknown[]): { modelo: string } {
  if (args.length !== 2) throw new Error('download de modelo espera modelo e consentimento')
  const [modelo, consentimento] = args
  if (
    typeof modelo !== 'string' ||
    !(MODELOS_DE_TRANSCRICAO as readonly string[]).includes(modelo)
  ) {
    throw new Error('modelo de transcrição inválido')
  }
  if (consentimento !== true) throw new Error('o download precisa do seu consentimento')
  return { modelo }
}

/** Valida o ID da conta em `accounts:disconnect`. */
export function validaIdDeConta(args: readonly unknown[]): number {
  if (args.length !== 1) throw new Error('accounts:disconnect espera o ID da conta')
  const [id] = args
  if (typeof id !== 'number' || !Number.isSafeInteger(id) || id <= 0) {
    throw new Error('ID de conta inválido')
  }
  return id
}

/** Valida `calendar:sync`: um dos três modos conhecidos. */
export function validaModoDeSincronizacao(args: readonly unknown[]): ModoDeSincronizacao {
  if (args.length !== 1) throw new Error('calendar:sync espera o modo de sincronização')
  const [modo] = args
  if (typeof modo !== 'string' || !(MODOS_DE_SINCRONIZACAO as readonly string[]).includes(modo)) {
    throw new Error('modo de sincronização inválido')
  }
  return modo as ModoDeSincronizacao
}

/** Valida `crosspost:save`: redes conhecidas, sem repetição, e intervalo inteiro (RF-12, RN-10). */
export function validaRegraDeCrosspost(args: readonly unknown[]): RegraDeCrosspost {
  if (args.length !== 1) throw new Error('crosspost:save espera a regra')
  const [regra] = args
  if (!objetoSimples(regra)) throw new Error('regra de cross-posting inválida')
  const { redes, intervaloMinutos } = regra
  if (
    !Array.isArray(redes) ||
    redes.length === 0 ||
    new Set(redes).size !== redes.length ||
    !redes.every(
      (rede): rede is string =>
        typeof rede === 'string' && (REDES_DE_CROSSPOST as readonly string[]).includes(rede),
    )
  ) {
    throw new Error('redes da regra inválidas')
  }
  if (
    typeof intervaloMinutos !== 'number' ||
    !Number.isInteger(intervaloMinutos) ||
    intervaloMinutos < 0 ||
    intervaloMinutos > INTERVALO_MAXIMO_ENTRE_REDES_MIN
  ) {
    throw new Error('intervalo entre redes inválido')
  }
  return { redes, intervaloMinutos }
}
