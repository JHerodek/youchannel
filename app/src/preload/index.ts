import { contextBridge, ipcRenderer, type IpcRendererEvent, webUtils } from 'electron'
import {
  type AcaoDaFila,
  type ConfiguracoesDoUsuario,
  type ContaDaRede,
  type MudancasDeConfiguracao,
  type AppVersionResult,
  type EngineStatus,
  type ImportacaoAceita,
  IPC_CHANNELS,
  type JobResumo,
  type EdicaoDeMetadados,
  type ImpressoesDoTexto,
  type ListaDeJobs,
  type ListaDeMetricas,
  type ListaDeSugestoesPico,
  type JanelaDePico,
  type TabelaDePico,
  type SugestaoDePico,
  type AgendaGoogle,
  type ModoDeSincronizacao,
  type Compromisso,
  type ListaDeCompromissos,
  type ListaDeLembretes,
  type NovoCompromisso,
  type ColetaDeMetricas,
  type DetalheDaPublicacao,
  type ListaDePublicacoes,
  type ListaDeMiniaturas,
  type EtapasDoVideo,
  type ProximoPico,
  type MudancasDeEtapas,
  type ListaDeVideos,
  type PublicacaoResumo,
  type RevisaoDoVideo,
  type YouChannelApi,
  type AnaliseAceita,
  type AnaliseDeComentarios,
  type RegraDeCrosspost,
} from '../shared/ipc'

// Única ponte entre renderer e main: só os métodos tipados em shared/ipc.ts.
const api: YouChannelApi = {
  getVersion: (): Promise<AppVersionResult> => ipcRenderer.invoke(IPC_CHANNELS.getVersion),
  getEngineStatus: (): Promise<EngineStatus> => ipcRenderer.invoke(IPC_CHANNELS.engineGetStatus),
  openLogsFolder: (): Promise<void> => ipcRenderer.invoke(IPC_CHANNELS.openLogsFolder),
  importarCaminhos: (caminhos: string[]): Promise<ImportacaoAceita> =>
    ipcRenderer.invoke(IPC_CHANNELS.importarCaminhos, caminhos),
  escolherItensParaImportar: (): Promise<string[]> =>
    ipcRenderer.invoke(IPC_CHANNELS.escolherItensParaImportar),
  escolherPastaParaImportar: (): Promise<string[]> =>
    ipcRenderer.invoke(IPC_CHANNELS.escolherPastaParaImportar),
  buscarJob: (jobId: number): Promise<JobResumo> =>
    ipcRenderer.invoke(IPC_CHANNELS.buscarJob, jobId),
  listarJobs: (): Promise<ListaDeJobs> => ipcRenderer.invoke(IPC_CHANNELS.listarJobs),
  listarMetricas: (): Promise<ListaDeMetricas> => ipcRenderer.invoke(IPC_CHANNELS.listarMetricas),
  coletarMetricas: (): Promise<ColetaDeMetricas> =>
    ipcRenderer.invoke(IPC_CHANNELS.coletarMetricas),
  lerAnaliseComentarios: (
    inicio: string | null,
    fim: string | null,
  ): Promise<AnaliseDeComentarios> =>
    ipcRenderer.invoke(IPC_CHANNELS.lerAnaliseComentarios, inicio, fim),
  analisarComentarios: (): Promise<AnaliseAceita> =>
    ipcRenderer.invoke(IPC_CHANNELS.analisarComentarios),
  lerTabelaDePicos: (): Promise<TabelaDePico[]> =>
    ipcRenderer.invoke(IPC_CHANNELS.lerTabelaDePicos),
  gravarJanelasDePico: (rede: string, janelas: JanelaDePico[]): Promise<TabelaDePico> =>
    ipcRenderer.invoke(IPC_CHANNELS.gravarJanelasDePico, rede, janelas),
  restaurarPicoPadrao: (rede: string): Promise<TabelaDePico> =>
    ipcRenderer.invoke(IPC_CHANNELS.restaurarPicoPadrao, rede),
  listarSugestoesPico: (): Promise<ListaDeSugestoesPico> =>
    ipcRenderer.invoke(IPC_CHANNELS.listarSugestoesPico),
  listarCompromissos: (): Promise<ListaDeCompromissos> =>
    ipcRenderer.invoke(IPC_CHANNELS.listarCompromissos),
  criarCompromisso: (novo: NovoCompromisso): Promise<Compromisso> =>
    ipcRenderer.invoke(IPC_CHANNELS.criarCompromisso, novo),
  atualizarCompromisso: (compromissoId: number, dados: NovoCompromisso): Promise<Compromisso> =>
    ipcRenderer.invoke(IPC_CHANNELS.atualizarCompromisso, compromissoId, dados),
  cancelarCompromisso: (compromissoId: number): Promise<Compromisso> =>
    ipcRenderer.invoke(IPC_CHANNELS.cancelarCompromisso, compromissoId),
  lembretesVencidos: (): Promise<ListaDeLembretes> =>
    ipcRenderer.invoke(IPC_CHANNELS.lembretesVencidos),
  statusAgendaGoogle: (): Promise<AgendaGoogle> =>
    ipcRenderer.invoke(IPC_CHANNELS.statusAgendaGoogle),
  conectarAgendaGoogle: (): Promise<AgendaGoogle> =>
    ipcRenderer.invoke(IPC_CHANNELS.conectarAgendaGoogle),
  definirSincronizacaoAgenda: (modo: ModoDeSincronizacao): Promise<AgendaGoogle> =>
    ipcRenderer.invoke(IPC_CHANNELS.definirSincronizacaoAgenda, modo),
  decidirSugestaoPico: (id: number, aceitar: boolean): Promise<SugestaoDePico> =>
    ipcRenderer.invoke(IPC_CHANNELS.decidirSugestaoPico, id, aceitar),
  acaoNoJob: (jobId: number, acao: AcaoDaFila): Promise<JobResumo> =>
    ipcRenderer.invoke(IPC_CHANNELS.acaoNoJob, jobId, acao),
  listarVideos: (): Promise<ListaDeVideos> => ipcRenderer.invoke(IPC_CHANNELS.listarVideos),
  lerRevisao: (videoId: number): Promise<RevisaoDoVideo> =>
    ipcRenderer.invoke(IPC_CHANNELS.lerRevisao, videoId),
  editarMetadados: (
    videoId: number,
    rede: string,
    edicao: EdicaoDeMetadados,
  ): Promise<RevisaoDoVideo> =>
    ipcRenderer.invoke(IPC_CHANNELS.editarMetadados, videoId, rede, edicao),
  aprovarRevisao: (
    videoId: number,
    agendadoPara: string,
    impressoes?: ImpressoesDoTexto,
  ): Promise<RevisaoDoVideo> =>
    ipcRenderer.invoke(
      IPC_CHANNELS.aprovarRevisao,
      videoId,
      agendadoPara,
      ...(impressoes ? [impressoes] : []),
    ),
  agendarRedesFaltantes: (videoId: number, agendadoPara: string): Promise<RevisaoDoVideo> =>
    ipcRenderer.invoke(IPC_CHANNELS.agendarRedesFaltantes, videoId, agendadoPara),
  descartarRevisao: (videoId: number): Promise<RevisaoDoVideo> =>
    ipcRenderer.invoke(IPC_CHANNELS.descartarRevisao, videoId),
  listarMiniaturas: (videoId: number): Promise<ListaDeMiniaturas> =>
    ipcRenderer.invoke(IPC_CHANNELS.listarMiniaturas, videoId),
  escolherMiniatura: (videoId: number, derivadoId: number): Promise<ListaDeMiniaturas> =>
    ipcRenderer.invoke(IPC_CHANNELS.escolherMiniatura, videoId, derivadoId),
  urlDoVideo: (videoId: number): Promise<string> =>
    ipcRenderer.invoke(IPC_CHANNELS.urlDoVideo, videoId),
  listarEtapas: (videoId: number): Promise<EtapasDoVideo> =>
    ipcRenderer.invoke(IPC_CHANNELS.listarEtapas, videoId),
  salvarEtapas: (videoId: number, mudancas: MudancasDeEtapas): Promise<EtapasDoVideo> =>
    ipcRenderer.invoke(IPC_CHANNELS.salvarEtapas, videoId, mudancas),
  lerProximoPico: (rede: string, itemId?: number): Promise<ProximoPico> =>
    itemId === undefined
      ? ipcRenderer.invoke(IPC_CHANNELS.lerProximoPico, rede)
      : ipcRenderer.invoke(IPC_CHANNELS.lerProximoPico, rede, itemId),
  lerConfiguracoes: (): Promise<ConfiguracoesDoUsuario> =>
    ipcRenderer.invoke(IPC_CHANNELS.lerConfiguracoes),
  gravarConfiguracoes: (mudancas: MudancasDeConfiguracao): Promise<ConfiguracoesDoUsuario> =>
    ipcRenderer.invoke(IPC_CHANNELS.gravarConfiguracoes, mudancas),
  salvarChaveLlm: (provedor: string, modelo: string | null, chave: string): Promise<void> =>
    ipcRenderer.invoke(IPC_CHANNELS.salvarChaveLlm, provedor, modelo, chave),
  baixarModeloTranscricao: (modelo: string): Promise<ImportacaoAceita> =>
    ipcRenderer.invoke(IPC_CHANNELS.baixarModeloTranscricao, modelo, true),
  lerRegraCrosspost: (): Promise<RegraDeCrosspost> =>
    ipcRenderer.invoke(IPC_CHANNELS.lerRegraCrosspost),
  gravarRegraCrosspost: (regra: RegraDeCrosspost): Promise<RegraDeCrosspost> =>
    ipcRenderer.invoke(IPC_CHANNELS.gravarRegraCrosspost, regra),
  listarContas: (): Promise<ContaDaRede[]> => ipcRenderer.invoke(IPC_CHANNELS.listarContas),
  conectarContaYoutube: (): Promise<ContaDaRede> =>
    ipcRenderer.invoke(IPC_CHANNELS.conectarContaYoutube),
  conectarContaInstagram: (): Promise<ContaDaRede> =>
    ipcRenderer.invoke(IPC_CHANNELS.conectarContaInstagram),
  conectarContaTikTok: (): Promise<ContaDaRede> =>
    ipcRenderer.invoke(IPC_CHANNELS.conectarContaTikTok),
  desconectarConta: (id: number): Promise<void> =>
    ipcRenderer.invoke(IPC_CHANNELS.desconectarConta, id),
  listarPublicacoes: (): Promise<ListaDePublicacoes> =>
    ipcRenderer.invoke(IPC_CHANNELS.listarPublicacoes),
  reagendarPublicacao: (publicacaoId: number, agendadaPara: string): Promise<PublicacaoResumo> =>
    ipcRenderer.invoke(IPC_CHANNELS.reagendarPublicacao, publicacaoId, agendadaPara),
  cancelarPublicacao: (publicacaoId: number): Promise<PublicacaoResumo> =>
    ipcRenderer.invoke(IPC_CHANNELS.cancelarPublicacao, publicacaoId),
  publicarAgora: (publicacaoId: number): Promise<PublicacaoResumo> =>
    ipcRenderer.invoke(IPC_CHANNELS.publicarAgora, publicacaoId),
  remarcarParaProximoPico: (publicacaoId: number): Promise<PublicacaoResumo> =>
    ipcRenderer.invoke(IPC_CHANNELS.remarcarParaProximoPico, publicacaoId),
  buscarPublicacao: (publicacaoId: number): Promise<DetalheDaPublicacao> =>
    ipcRenderer.invoke(IPC_CHANNELS.buscarPublicacao, publicacaoId),
  // webUtils lê o caminho real do arquivo arrastado; o File do navegador não o expõe mais.
  caminhoDoArquivo: (arquivo: File): string => webUtils.getPathForFile(arquivo),
  onEngineStatusChanged: (listener) => {
    const handler = (_event: IpcRendererEvent, status: EngineStatus): void => listener(status)
    ipcRenderer.on(IPC_CHANNELS.engineStatusChanged, handler)
    return () => {
      ipcRenderer.removeListener(IPC_CHANNELS.engineStatusChanged, handler)
    }
  },
}

contextBridge.exposeInMainWorld('youchannel', api)
