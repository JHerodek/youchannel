import {
  type AgendaGoogle,
  type ModoDeSincronizacao,
  type AnaliseAceita,
  type AnaliseDeComentarios,
  validaModoDeSincronizacao,
  validaPeriodoDeComentarios,
  type RegraDeCrosspost,
  validaRegraDeCrosspost,
} from '../shared/ipc'
import {
  type AppVersionResult,
  type ConfiguracoesDoUsuario,
  type ContaDaRede,
  type EngineStatus,
  hasNoArguments,
  type ImportacaoAceita,
  IPC_CHANNELS,
  type JobResumo,
  type ListaDeJobs,
  type DetalheDaPublicacao,
  type ListaDePublicacoes,
  type ListaDeVideos,
  type MudancasDeConfiguracao,
  type PublicacaoResumo,
  type ListaDeMiniaturas,
  type EtapasDoVideo,
  type ProximoPico,
  type MudancasDeEtapas,
  type RevisaoDoVideo,
  validaAcaoNaFila,
  validaAprovacao,
  validaImpressoes,
  type ImpressoesDoTexto,
  validaCaminhos,
  validaChaveLlm,
  validaDownloadDeModelo,
  validaEdicaoDeMetadados,
  validaIdDeConta,
  validaJobId,
  validaMudancasDeConfiguracao,
  validaIdDaPublicacao,
  validaReagendamento,
  validaEscolhaDeMiniatura,
  validaEtapasDoVideo,
  validaRedeDoPico,
  validaVideoDaRevisao,
  ColetaDeMetricas,
  ListaDeSugestoesPico,
  SugestaoDePico,
  validaDecisaoDeSugestao,
  type JanelaDePico,
  type TabelaDePico,
  validaJanelasDePico,
  validaRedeDaTabelaDePico,
  Compromisso,
  ListaDeCompromissos,
  ListaDeLembretes,
  NovoCompromisso,
  validaNovoCompromisso,
  validaEdicaoDeCompromisso,
  validaIdDoCompromisso,
  ListaDeMetricas,
} from '../shared/ipc'
import { urlDoVideo } from './video/protocolo'

// Subconjunto de ipcMain usado aqui; permite testar sem o Electron.
export interface IpcMainLike {
  handle: (channel: string, listener: (event: unknown, ...args: unknown[]) => unknown) => void
}

function handleWithoutArguments(ipc: IpcMainLike, channel: string, handler: () => unknown): void {
  ipc.handle(channel, (_event, ...args) => {
    if (!hasNoArguments(args)) {
      throw new Error(`IPC ${channel} takes no arguments`)
    }
    return handler()
  })
}

export function registerIpcHandlers(ipc: IpcMainLike, getVersion: () => string): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.getVersion, (): AppVersionResult => ({
    version: getVersion(),
  }))
}

export function registerLogsHandlers(ipc: IpcMainLike, abrirPasta: () => Promise<void>): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.openLogsFolder, abrirPasta)
}

export function registerEngineHandlers(ipc: IpcMainLike, getStatus: () => EngineStatus): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.engineGetStatus, getStatus)
}

export interface ImportHandlers {
  importar: (caminhos: string[]) => Promise<ImportacaoAceita>
  buscarJob: (jobId: number) => Promise<JobResumo>
  escolherArquivos: () => Promise<string[]>
  escolherPasta: () => Promise<string[]>
}

/** Canais da importação (RF-01). A entrada é validada aqui, antes de chegar ao motor. */
export function registerImportHandlers(ipc: IpcMainLike, handlers: ImportHandlers): void {
  ipc.handle(IPC_CHANNELS.importarCaminhos, (_event, ...args) =>
    handlers.importar(validaCaminhos(args)),
  )
  ipc.handle(IPC_CHANNELS.buscarJob, (_event, ...args) => handlers.buscarJob(validaJobId(args)))
  ipc.handle(IPC_CHANNELS.escolherItensParaImportar, (_event, ...args) => {
    if (!hasNoArguments(args)) throw new Error('videos:choose-items não recebe argumentos')
    return handlers.escolherArquivos()
  })
  ipc.handle(IPC_CHANNELS.escolherPastaParaImportar, (_event, ...args) => {
    if (!hasNoArguments(args)) throw new Error('videos:choose-folder não recebe argumentos')
    return handlers.escolherPasta()
  })
}

/** Canais da tela Métricas (RF-26): ler a última coleta e pedir uma nova. */
export interface MetricsHandlers {
  listar: () => Promise<ListaDeMetricas>
  coletar: () => Promise<ColetaDeMetricas>
}

export function registerMetricsHandlers(ipc: IpcMainLike, handlers: MetricsHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.listarMetricas, () => handlers.listar())
  handleWithoutArguments(ipc, IPC_CHANNELS.coletarMetricas, () => handlers.coletar())
}

/** Canais da aba Comentários (RF-34): ler a análise por período e pedir uma nova. */
export interface CommentsHandlers {
  ler: (inicio: string | null, fim: string | null) => Promise<AnaliseDeComentarios>
  analisar: () => Promise<AnaliseAceita>
}

export function registerCommentsHandlers(ipc: IpcMainLike, handlers: CommentsHandlers): void {
  ipc.handle(IPC_CHANNELS.lerAnaliseComentarios, (_event, ...args) => {
    const { inicio, fim } = validaPeriodoDeComentarios(args)
    return handlers.ler(inicio, fim)
  })
  handleWithoutArguments(ipc, IPC_CHANNELS.analisarComentarios, () => handlers.analisar())
}

export interface AppointmentHandlers {
  listar: () => Promise<ListaDeCompromissos>
  criar: (novo: NovoCompromisso) => Promise<Compromisso>
  atualizar: (compromissoId: number, dados: NovoCompromisso) => Promise<Compromisso>
  cancelar: (compromissoId: number) => Promise<Compromisso>
  lembretes: () => Promise<ListaDeLembretes>
}

/** Canais de compromissos (RF-30): validam a entrada e enviam ao motor. */
export function registerAppointmentHandlers(ipc: IpcMainLike, handlers: AppointmentHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.listarCompromissos, () => handlers.listar())
  ipc.handle(IPC_CHANNELS.criarCompromisso, (_event, ...args) =>
    handlers.criar(validaNovoCompromisso(args)),
  )
  ipc.handle(IPC_CHANNELS.atualizarCompromisso, (_event, ...args) => {
    const { compromissoId, dados } = validaEdicaoDeCompromisso(args)
    return handlers.atualizar(compromissoId, dados)
  })
  ipc.handle(IPC_CHANNELS.cancelarCompromisso, (_event, ...args) =>
    handlers.cancelar(validaIdDoCompromisso(args)),
  )
  handleWithoutArguments(ipc, IPC_CHANNELS.lembretesVencidos, () => handlers.lembretes())
}

export interface AgendaHandlers {
  status: () => Promise<AgendaGoogle>
  conectar: () => Promise<AgendaGoogle>
  sincronizar: (modo: ModoDeSincronizacao) => Promise<AgendaGoogle>
}

/** Canais do Google Agenda (RF-31): sem argumentos; o token nunca volta ao renderer. */
export function registerAgendaHandlers(ipc: IpcMainLike, handlers: AgendaHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.statusAgendaGoogle, () => handlers.status())
  handleWithoutArguments(ipc, IPC_CHANNELS.conectarAgendaGoogle, () => handlers.conectar())
  ipc.handle(IPC_CHANNELS.definirSincronizacaoAgenda, (_event, ...args) =>
    handlers.sincronizar(validaModoDeSincronizacao(args)),
  )
}

export interface PeakTableHandlers {
  ler: () => Promise<TabelaDePico[]>
  gravar: (rede: string, janelas: JanelaDePico[]) => Promise<TabelaDePico>
  restaurar: (rede: string) => Promise<TabelaDePico>
}

/** Canais da tabela de horários de pico (RF-11). A entrada é validada antes de chegar ao motor. */
export function registerPeakTableHandlers(ipc: IpcMainLike, handlers: PeakTableHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.lerTabelaDePicos, () => handlers.ler())
  ipc.handle(IPC_CHANNELS.gravarJanelasDePico, (_event, ...args) => {
    const { rede, janelas } = validaJanelasDePico(args)
    return handlers.gravar(rede, janelas)
  })
  ipc.handle(IPC_CHANNELS.restaurarPicoPadrao, (_event, ...args) =>
    handlers.restaurar(validaRedeDaTabelaDePico(args)),
  )
}

export interface PeakSuggestionHandlers {
  listar: () => Promise<ListaDeSugestoesPico>
  decidir: (id: number, aceitar: boolean) => Promise<SugestaoDePico>
}

/** Sugestões de pico (RF-28): listar e decidir. Só lê e envia ao motor. */
export function registerPeakSuggestionHandlers(
  ipc: IpcMainLike,
  handlers: PeakSuggestionHandlers,
): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.listarSugestoesPico, () => handlers.listar())
  ipc.handle(IPC_CHANNELS.decidirSugestaoPico, (_event, ...args) => {
    const { id, aceitar } = validaDecisaoDeSugestao(args)
    return handlers.decidir(id, aceitar)
  })
}

export interface QueueHandlers {
  listar: () => Promise<ListaDeJobs>
  acao: (jobId: number, acao: ReturnType<typeof validaAcaoNaFila>['acao']) => Promise<JobResumo>
}

/** Canais da tela Fila (RF-02). A ação é validada aqui antes de chegar ao motor. */
export function registerQueueHandlers(ipc: IpcMainLike, handlers: QueueHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.listarJobs, () => handlers.listar())
  ipc.handle(IPC_CHANNELS.acaoNoJob, (_event, ...args) => {
    const { jobId, acao } = validaAcaoNaFila(args)
    return handlers.acao(jobId, acao)
  })
}

export interface ReviewHandlers {
  listarVideos: () => Promise<ListaDeVideos>
  lerRevisao: (videoId: number) => Promise<RevisaoDoVideo>
  editarMetadados: (
    videoId: number,
    rede: string,
    edicao: ReturnType<typeof validaEdicaoDeMetadados>['edicao'],
  ) => Promise<RevisaoDoVideo>
  aprovar: (
    videoId: number,
    agendadoPara: string,
    impressoes?: ImpressoesDoTexto,
  ) => Promise<RevisaoDoVideo>
  agendarRedesFaltantes: (videoId: number, agendadoPara: string) => Promise<RevisaoDoVideo>
  descartar: (videoId: number) => Promise<RevisaoDoVideo>
  listarMiniaturas: (videoId: number) => Promise<ListaDeMiniaturas>
  escolherMiniatura: (videoId: number, derivadoId: number) => Promise<ListaDeMiniaturas>
  listarEtapas: (videoId: number) => Promise<EtapasDoVideo>
  salvarEtapas: (videoId: number, mudancas: MudancasDeEtapas) => Promise<EtapasDoVideo>
  lerProximoPico: (rede: string, itemId?: number) => Promise<ProximoPico>
}

/** Canais da tela Revisão (RF-05). Cada entrada é validada aqui antes de chegar ao motor. */
export function registerReviewHandlers(ipc: IpcMainLike, handlers: ReviewHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.listarVideos, () => handlers.listarVideos())
  ipc.handle(IPC_CHANNELS.lerRevisao, (_event, ...args) =>
    handlers.lerRevisao(validaVideoDaRevisao(args, IPC_CHANNELS.lerRevisao)),
  )
  ipc.handle(IPC_CHANNELS.editarMetadados, (_event, ...args) => {
    const { videoId, rede, edicao } = validaEdicaoDeMetadados(args)
    return handlers.editarMetadados(videoId, rede, edicao)
  })
  ipc.handle(IPC_CHANNELS.aprovarRevisao, (_event, ...args) => {
    const { videoId, agendadoPara } = validaAprovacao(args.slice(0, 2))
    if (args.length <= 2) return handlers.aprovar(videoId, agendadoPara)
    return handlers.aprovar(videoId, agendadoPara, validaImpressoes(args[2]))
  })
  ipc.handle(IPC_CHANNELS.agendarRedesFaltantes, (_event, ...args) => {
    const { videoId, agendadoPara } = validaAprovacao(args)
    return handlers.agendarRedesFaltantes(videoId, agendadoPara)
  })
  ipc.handle(IPC_CHANNELS.descartarRevisao, (_event, ...args) =>
    handlers.descartar(validaVideoDaRevisao(args, IPC_CHANNELS.descartarRevisao)),
  )
  ipc.handle(IPC_CHANNELS.listarMiniaturas, (_event, ...args) =>
    handlers.listarMiniaturas(validaVideoDaRevisao(args, IPC_CHANNELS.listarMiniaturas)),
  )
  ipc.handle(IPC_CHANNELS.escolherMiniatura, (_event, ...args) => {
    const { videoId, derivadoId } = validaEscolhaDeMiniatura(args)
    return handlers.escolherMiniatura(videoId, derivadoId)
  })
  ipc.handle(IPC_CHANNELS.lerProximoPico, (_event, ...args) => {
    const { rede, itemId } = validaRedeDoPico(args)
    return itemId === undefined
      ? handlers.lerProximoPico(rede)
      : handlers.lerProximoPico(rede, itemId)
  })
  ipc.handle(IPC_CHANNELS.listarEtapas, (_event, ...args) =>
    handlers.listarEtapas(validaVideoDaRevisao(args, IPC_CHANNELS.listarEtapas)),
  )
  ipc.handle(IPC_CHANNELS.salvarEtapas, (_event, ...args) => {
    const { videoId, mudancas } = validaEtapasDoVideo(args)
    return handlers.salvarEtapas(videoId, mudancas)
  })
}

/** Player da Revisão: o renderer só recebe a URL do protocolo próprio, nunca o caminho. */
export function registerVideoHandlers(ipc: IpcMainLike): void {
  ipc.handle(IPC_CHANNELS.urlDoVideo, (_event, ...args) =>
    urlDoVideo(validaVideoDaRevisao(args, IPC_CHANNELS.urlDoVideo)),
  )
}

export interface SettingsHandlers {
  ler: () => Promise<ConfiguracoesDoUsuario>
  gravar: (mudancas: MudancasDeConfiguracao) => Promise<ConfiguracoesDoUsuario>
  salvarChave: (provedor: string, modelo: string | null, chave: string) => Promise<void>
  baixarModelo: (modelo: string) => Promise<ImportacaoAceita>
}

/** Canais de Configurações (RF-22). Cada entrada é validada aqui antes de chegar ao motor. */
export function registerSettingsHandlers(ipc: IpcMainLike, handlers: SettingsHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.lerConfiguracoes, () => handlers.ler())
  ipc.handle(IPC_CHANNELS.gravarConfiguracoes, (_event, ...args) =>
    handlers.gravar(validaMudancasDeConfiguracao(args)),
  )
  ipc.handle(IPC_CHANNELS.salvarChaveLlm, (_event, ...args) => {
    const { provedor, modelo, chave } = validaChaveLlm(args)
    return handlers.salvarChave(provedor, modelo, chave)
  })
  ipc.handle(IPC_CHANNELS.baixarModeloTranscricao, (_event, ...args) => {
    const { modelo } = validaDownloadDeModelo(args)
    return handlers.baixarModelo(modelo)
  })
}

export interface CrosspostHandlers {
  ler: () => Promise<RegraDeCrosspost>
  gravar: (regra: RegraDeCrosspost) => Promise<RegraDeCrosspost>
}

/** Canais da regra de cross-posting (RF-12). A regra é validada aqui antes de chegar ao motor. */
export function registerCrosspostHandlers(ipc: IpcMainLike, handlers: CrosspostHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.lerRegraCrosspost, () => handlers.ler())
  ipc.handle(IPC_CHANNELS.gravarRegraCrosspost, (_event, ...args) =>
    handlers.gravar(validaRegraDeCrosspost(args)),
  )
}

export interface AccountHandlers {
  listar: () => Promise<ContaDaRede[]>
  conectarYoutube: () => Promise<ContaDaRede>
  conectarInstagram: () => Promise<ContaDaRede>
  conectarTikTok: () => Promise<ContaDaRede>
  desconectar: (id: number) => Promise<void>
}

/** Canais de contas (RF-07). O ID é validado aqui antes de chegar ao motor. */
export function registerAccountHandlers(ipc: IpcMainLike, handlers: AccountHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.listarContas, () => handlers.listar())
  handleWithoutArguments(ipc, IPC_CHANNELS.conectarContaYoutube, () => handlers.conectarYoutube())
  handleWithoutArguments(ipc, IPC_CHANNELS.conectarContaInstagram, () =>
    handlers.conectarInstagram(),
  )
  handleWithoutArguments(ipc, IPC_CHANNELS.conectarContaTikTok, () => handlers.conectarTikTok())
  ipc.handle(IPC_CHANNELS.desconectarConta, (_event, ...args) =>
    handlers.desconectar(validaIdDeConta(args)),
  )
}

export interface PublicationHandlers {
  listar: () => Promise<ListaDePublicacoes>
  buscar: (publicacaoId: number) => Promise<DetalheDaPublicacao>
  reagendar: (publicacaoId: number, agendadaPara: string) => Promise<PublicacaoResumo>
  cancelar: (publicacaoId: number) => Promise<PublicacaoResumo>
  publicarAgora: (publicacaoId: number) => Promise<PublicacaoResumo>
  remarcarParaProximoPico: (publicacaoId: number) => Promise<PublicacaoResumo>
}

/** Canais do Calendário e da Lista de publicações (RF-13). Só leem e enviam ao motor. */
export function registerPublicationHandlers(ipc: IpcMainLike, handlers: PublicationHandlers): void {
  handleWithoutArguments(ipc, IPC_CHANNELS.listarPublicacoes, () => handlers.listar())
  ipc.handle(IPC_CHANNELS.buscarPublicacao, (_event, ...args) =>
    handlers.buscar(validaIdDaPublicacao(args)),
  )
  ipc.handle(IPC_CHANNELS.reagendarPublicacao, (_event, ...args) => {
    const { publicacaoId, agendadaPara } = validaReagendamento(args)
    return handlers.reagendar(publicacaoId, agendadaPara)
  })
  ipc.handle(IPC_CHANNELS.cancelarPublicacao, (_event, ...args) =>
    handlers.cancelar(validaIdDaPublicacao(args)),
  )
  ipc.handle(IPC_CHANNELS.publicarAgora, (_event, ...args) =>
    handlers.publicarAgora(validaIdDaPublicacao(args)),
  )
  ipc.handle(IPC_CHANNELS.remarcarParaProximoPico, (_event, ...args) =>
    handlers.remarcarParaProximoPico(validaIdDaPublicacao(args)),
  )
}
