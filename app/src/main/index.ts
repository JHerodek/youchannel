import './global-performance'
import {
  app,
  BrowserWindow,
  dialog,
  ipcMain,
  Menu,
  Notification,
  type OpenDialogOptions,
  protocol,
  safeStorage,
  shell,
  Tray,
} from 'electron'
import { autoUpdater } from 'electron-updater'
import { join } from 'node:path'
import { IPC_CHANNELS, PROTOCOLO_DO_VIDEO } from '../shared/ipc'
import { repassarVideo } from './video/protocolo'
import { type EngineSupervisor, superviseEngine } from './engine/lifecycle'
import { EngineStatusStore } from './engine/status'
import { createSystemEngineDeps } from './engine/system'
import { AppLog, pastaDeLogs } from './logging/app-log'
import {
  registerEngineHandlers,
  registerImportHandlers,
  registerQueueHandlers,
  registerReviewHandlers,
  registerVideoHandlers,
  registerSettingsHandlers,
  registerCrosspostHandlers,
  registerAccountHandlers,
  registerIpcHandlers,
  registerLogsHandlers,
  registerAgendaHandlers,
  registerAppointmentHandlers,
  registerCommentsHandlers,
  registerMetricsHandlers,
  registerPeakSuggestionHandlers,
  registerPeakTableHandlers,
  registerPublicationHandlers,
} from './ipc'
import { EngineHttp } from './engine/http'
import { ContaYoutube } from './conta/contaYoutube'
import { ContaInstagram } from './conta/contaInstagram'
import { ContaTikTok } from './conta/contaTikTok'
import { ContaAgenda } from './conta/contaAgenda'
import { EntregadorDeTokens } from './conta/entregaDeTokens'
import { TokensPorConta } from './conta/tokensPorConta'
import { SincronizadorDaAgenda } from './conta/sincronizacaoAgenda'
import {
  ativoModoDeTesteOAuth,
  fetchCanalFalso,
  fetchPerfilMetaFalso,
  oauthFalso,
  oauthTikTokFalso,
} from './conta/fakes'
import {
  entregarChaveSalva,
  reentregarAoTrocarProvedor,
  salvarChaveLlm,
} from './configuracao/chaveLlm'
import { MetaOAuth, VAULT_KEY_META } from './oauth/meta'
import { TikTokOAuth, VAULT_KEY_TIKTOK, type FetchLikeTikTok } from './oauth/tiktok'
import {
  GoogleOAuth,
  VAULT_KEY_AGENDA,
  VAULT_KEY_GOOGLE,
  agendaConectadaNoCofre,
  migrarChaveDaAgenda,
  type FetchLike,
} from './oauth/google'
import { idsOAuth, mesclaIds, type IdsOAuth } from './oauth/ids'
import { Vault } from './vault/vault'
import { TEXTOS_MAIN } from './textos'
import { mensagemDoAviso, type AvisoDePublicacao } from './notifications/avisos'
import { MonitorDePublicacoes } from './notifications/monitor'
import { MonitorDeLembretes, type AvisoDeLembrete } from './notifications/lembretes'
import { UpdaterController } from './updater/updater'
import { buildSecureWebPreferences } from './window-options'
import { showWhenLoaded } from './show-window'
import {
  abreOcultoAoIniciar,
  ControladorDaBandeja,
  CicloDeVida,
  estadoDaBandeja,
  opcoesDeInicio,
} from './bandeja/bandeja'

// Uma instância só: a segunda abre a janela da primeira (o motor não pode rodar duas vezes).
if (!app.requestSingleInstanceLock()) app.exit(0)

// Precisa vir antes do `ready`. `stream` deixa o <video> pedir trechos (Range) e avançar.
protocol.registerSchemesAsPrivileged([
  { scheme: PROTOCOLO_DO_VIDEO, privileges: { standard: true, secure: true, stream: true } },
])

// IDs do build (padrão, R15-09) e os usados de fato: a tela Configurações (motor) sobrescreve.
const idsDoBuild = idsOAuth()
const ids: IdsOAuth = { ...idsDoBuild }
function aplicaIdsDoMotor(valores: Record<string, string>): void {
  Object.assign(ids, mesclaIds(idsDoBuild, valores))
}
const engineStatus = new EngineStatusStore()
const ciclo = new CicloDeVida()
const ocultoAoIniciar = abreOcultoAoIniciar(process.argv)
let janela: BrowserWindow | undefined
let bandeja: ControladorDaBandeja | undefined
let engine: EngineSupervisor | undefined
let motor: EngineHttp | undefined
let cofre: Vault | undefined
let contaYoutubeServico: ContaYoutube | undefined
let contaAgendaServico: ContaAgenda | undefined
let oauthAgendaServico: ReturnType<typeof oauthFalso> | GoogleOAuth | undefined
let contaInstagramServico: ContaInstagram | undefined
let sincronizadorDaAgenda: SincronizadorDaAgenda | undefined
let contaTikTokServico: ContaTikTok | undefined
let tokensPorContaServico: TokensPorConta | undefined

/** Cofre do sistema (RN-08): criado depois que o app está pronto, ao primeiro uso. */
function cofreDoApp(): Vault {
  if (!cofre) {
    cofre = new Vault(safeStorage, join(app.getPath('userData'), 'segredos.bin'))
    // Antes de qualquer conexão: leva o token da Agenda para a chave própria (R10-5).
    migrarChaveDaAgenda(cofre)
  }
  return cofre
}

/** Tokens por conta (FC2-T10): cada conta tem a sua sessão OAuth no cofre; no modo de teste, sem cofre. */
function tokensPorConta(): TokensPorConta {
  if (!tokensPorContaServico) {
    const modoDeTeste = ativoModoDeTesteOAuth(process.env)
    tokensPorContaServico = new TokensPorConta({
      cofre: () => (modoDeTeste ? undefined : cofreDoApp()),
      redes: {
        youtube: {
          chaveDoCofre: VAULT_KEY_GOOGLE,
          criar: (vault) =>
            modoDeTeste || !vault
              ? oauthFalso()
              : new GoogleOAuth({
                  clientId: ids.googleClientId,
                  vault,
                  openExternal: (url) => shell.openExternal(url),
                  fetch: globalThis.fetch as unknown as FetchLike,
                  // Com a mesma conta Google, revogar derrubaria a Agenda também (R5-B2). Sem saber
                  // qual conta é a dela, não se revoga enquanto a Agenda estiver conectada.
                  concessaoEmUso: () => {
                    const global = cofreDoApp()
                    return global ? agendaConectadaNoCofre(global) : false
                  },
                }),
        },
        instagram: {
          chaveDoCofre: VAULT_KEY_META,
          criar: (vault) =>
            modoDeTeste || !vault
              ? oauthFalso()
              : new MetaOAuth({
                  appId: ids.metaAppId,
                  callbackUrl: ids.callbackUrl,
                  vault,
                  openExternal: (url) => shell.openExternal(url),
                }),
        },
        tiktok: {
          chaveDoCofre: VAULT_KEY_TIKTOK,
          criar: (vault) =>
            modoDeTeste || !vault
              ? oauthTikTokFalso()
              : new TikTokOAuth({
                  clientKey: ids.tiktokClientKey,
                  callbackUrl: ids.callbackUrl,
                  vault,
                  openExternal: (url) => shell.openExternal(url),
                  fetch: globalThis.fetch as unknown as FetchLikeTikTok,
                }),
        },
      },
    })
  }
  return tokensPorContaServico
}

/** Conta YouTube: OAuth real pelo navegador, ou o modo de teste (e2e) sem rede. */
function contaYoutube(): ContaYoutube {
  if (!contaYoutubeServico) {
    const modoDeTeste = ativoModoDeTesteOAuth(process.env)
    contaYoutubeServico = new ContaYoutube({
      oauth: modoDeTeste
        ? oauthFalso()
        : new GoogleOAuth({
            clientId: ids.googleClientId,
            vault: cofreDoApp(),
            openExternal: (url) => shell.openExternal(url),
            fetch: globalThis.fetch as unknown as FetchLike,
          }),
      fetch: modoDeTeste ? fetchCanalFalso : (globalThis.fetch as unknown as FetchLike),
      motor: motorPronto,
      porConta: tokensPorConta(),
    })
  }
  return contaYoutubeServico
}

/** OAuth da agenda: o mesmo cliente Google do YouTube, com escopo à parte e chave própria. */
function oauthDaAgenda(): GoogleOAuth | ReturnType<typeof oauthFalso> {
  if (!oauthAgendaServico) {
    oauthAgendaServico = ativoModoDeTesteOAuth(process.env)
      ? oauthFalso()
      : new GoogleOAuth({
          clientId: ids.googleClientId,
          vault: cofreDoApp(),
          chaveDoCofre: VAULT_KEY_AGENDA,
          openExternal: (url) => shell.openExternal(url),
          fetch: globalThis.fetch as unknown as FetchLike,
        })
  }
  return oauthAgendaServico
}

/** Google Agenda (RF-31): mesmo OAuth do YouTube, com o escopo da agenda pedido à parte. */
function contaAgenda(): ContaAgenda {
  if (!contaAgendaServico) {
    contaAgendaServico = new ContaAgenda({
      oauth: oauthDaAgenda(),
      motor: motorPronto,
      aoConectar: () => sincronizadorDaAgenda?.iniciar(),
    })
  }
  return contaAgendaServico
}

/** Conta do Instagram: OAuth da Meta pelo callback (RN-15), ou o modo de teste (e2e) sem rede. */
function contaInstagram(): ContaInstagram {
  if (!contaInstagramServico) {
    const modoDeTeste = ativoModoDeTesteOAuth(process.env)
    contaInstagramServico = new ContaInstagram({
      oauth: modoDeTeste
        ? oauthFalso()
        : new MetaOAuth({
            appId: ids.metaAppId,
            callbackUrl: ids.callbackUrl,
            vault: cofreDoApp(),
            openExternal: (url) => shell.openExternal(url),
          }),
      fetch: modoDeTeste ? fetchPerfilMetaFalso : (globalThis.fetch as unknown as FetchLike),
      motor: motorPronto,
      porConta: tokensPorConta(),
    })
  }
  return contaInstagramServico
}

/** Conta do TikTok: OAuth pelo callback (RN-15; renovação no Worker), ou o modo de teste (e2e). */
function contaTikTok(): ContaTikTok {
  if (!contaTikTokServico) {
    const modoDeTeste = ativoModoDeTesteOAuth(process.env)
    const oauth = modoDeTeste
      ? oauthTikTokFalso()
      : new TikTokOAuth({
          clientKey: ids.tiktokClientKey,
          callbackUrl: ids.callbackUrl,
          vault: cofreDoApp(),
          openExternal: (url) => shell.openExternal(url),
          fetch: globalThis.fetch as unknown as FetchLikeTikTok,
        })
    contaTikTokServico = new ContaTikTok({ oauth, motor: motorPronto, porConta: tokensPorConta() })
  }
  return contaTikTokServico
}

let entregador: EntregadorDeTokens | undefined

/** Empurra os tokens para o motor logo após conectar uma conta; o resultado passa adiante. */
async function entregarTokensAgora<T>(resultado: T): Promise<T> {
  await entregador?.ciclo()
  return resultado
}

/** Tokens das redes para a publicação em segundo plano: no início, ao conectar e a cada renovação. */
function iniciarEntregaDeTokens(logs: AppLog): void {
  const porConta = tokensPorConta()
  entregador = new EntregadorDeTokens({
    motor: motorPronto,
    fontes: {
      youtube: porConta,
      instagram: porConta,
      tiktok: porConta,
    },
    registrar: (mensagem) => logs.escrever('erro', mensagem),
  })
  entregador.iniciar()
  app.on('will-quit', () => entregador?.parar())
}

function motorPronto(): EngineHttp {
  if (!motor) throw new Error('o motor ainda não está pronto')
  return motor
}

function createWindow(): void {
  const window = new BrowserWindow({
    width: 1000,
    height: 700,
    show: false,
    icon: join(app.getAppPath(), 'resources', 'icon.png'),
    webPreferences: buildSecureWebPreferences(join(__dirname, '../preload/index.js')),
  })
  janela = window
  // Abrir a janela limpa a marca de resultado do ícone da bandeja (RF-15).
  window.on('show', () => bandeja?.janelaAberta())
  window.on('restore', () => bandeja?.janelaAberta())
  // Fechar a janela esconde o app na bandeja: o motor segue publicando (RF-15).
  window.on('close', (evento) => {
    if (ciclo.aoFecharJanela() === 'ocultar') {
      evento.preventDefault()
      window.hide()
    }
  })
  showWhenLoaded(window, ocultoAoIniciar)

  const rendererUrl = process.env['ELECTRON_RENDERER_URL']
  if (rendererUrl) {
    void window.loadURL(rendererUrl)
  } else {
    void window.loadFile(join(__dirname, '../renderer/index.html'))
  }
}

function mostrarJanela(): void {
  if (!janela) createWindow()
  janela?.show()
  janela?.focus()
  bandeja?.janelaAberta()
}

function criarBandeja(): void {
  const icones = {
    normal: join(app.getAppPath(), 'resources', 'tray.png'),
    publicado: join(app.getAppPath(), 'resources', 'tray-publicado.png'),
    falhou: join(app.getAppPath(), 'resources', 'tray-falhou.png'),
  }
  const tray = new Tray(join(app.getAppPath(), 'resources', 'tray.png'))
  bandeja = new ControladorDaBandeja(
    tray,
    {
      abrir: mostrarJanela,
      sair: () => {
        ciclo.sinalizarSaida()
        app.quit()
      },
    },
    TEXTOS_MAIN.bandeja,
    (modelo) => Menu.buildFromTemplate(modelo),
    icones,
  )
  bandeja.iniciar()
}

/** Início com o Windows: aplica a escolha salva (só no app instalado, nunca em desenvolvimento). */
async function sincronizarInicioComWindows(logs: AppLog): Promise<void> {
  if (!app.isPackaged) return
  try {
    const { values } = await motorPronto().lerConfiguracoes()
    app.setLoginItemSettings(opcoesDeInicio(values['start_with_windows'] !== 'false'))
  } catch (erro) {
    logs.escrever('erro', `início com o Windows não aplicado: ${String(erro)}`)
  }
}

/** Ao subir o motor, entrega a chave salva do provedor escolhido (RN-08: só em memória). */
/** Ao subir o motor, lê os IDs digitados na tela Configurações (sobrescrevem os do build). */
async function aplicarIdsNoInicio(logs: AppLog): Promise<void> {
  try {
    const { values } = await motorPronto().lerConfiguracoes()
    aplicaIdsDoMotor(values)
  } catch (erro) {
    logs.escrever('erro', `IDs OAuth da tela não aplicados: ${String(erro)}`)
  }
}

async function entregarChaveNoInicio(logs: AppLog): Promise<void> {
  try {
    const { values } = await motorPronto().lerConfiguracoes()
    await entregarChaveSalva(
      { cofre: cofreDoApp(), motor: motorPronto() },
      values['llm_provider'] ?? 'anthropic',
    )
  } catch (erro) {
    logs.escrever('erro', `chave do LLM não entregue ao motor: ${String(erro)}`)
  }
}

async function startMotor(logs: AppLog): Promise<void> {
  try {
    let primeiraSubida = true
    engine = await superviseEngine(
      createSystemEngineDeps(
        {
          isPackaged: app.isPackaged,
          devEngineDir: join(app.getAppPath(), '..', 'engine'),
          resourcesPath: process.resourcesPath,
        },
        (linha, segredos) => logs.escrever('erro', `motor: ${linha}`, segredos),
      ),
      {
        onReady: async (handle) => {
          motor = new EngineHttp({
            baseUrl: `http://127.0.0.1:${handle.port}`,
            token: handle.token,
          })
          engineStatus.set({ state: 'ready' })
          await aplicarIdsNoInicio(logs)
          await entregarChaveNoInicio(logs)
          if (primeiraSubida) {
            primeiraSubida = false
            iniciarEntregaDeTokens(logs)
            await sincronizarInicioComWindows(logs)
          }
        },
        onRestarting: (tentativa) => {
          logs.escrever('erro', `motor caiu; reiniciando (tentativa ${tentativa})`)
          engineStatus.set({ state: 'starting' })
        },
        onFailed: (motivo) => {
          logs.escrever('erro', `motor caiu e não voltou: ${motivo}`)
          engineStatus.set({ state: 'failed' })
          dialog.showErrorBox(TEXTOS_MAIN.motorCaiuTitulo, TEXTOS_MAIN.motorCaiuMensagem)
        },
      },
    )
  } catch (error) {
    console.error(error)
    logs.escrever('erro', `falha ao iniciar o motor: ${String(error)}`)
    engineStatus.set({ state: 'failed' })
    dialog.showErrorBox(TEXTOS_MAIN.motorFalhouTitulo, TEXTOS_MAIN.motorFalhouMensagem)
  }
}

engineStatus.subscribe((status) => {
  for (const window of BrowserWindow.getAllWindows()) {
    window.webContents.send(IPC_CHANNELS.engineStatusChanged, status)
  }
  bandeja?.atualizarEstado(estadoDaBandeja(status.state))
})

app.on('second-instance', () => mostrarJanela())
app.on('before-quit', () => ciclo.sinalizarSaida())

void app.whenReady().then(() => {
  const logs = new AppLog(pastaDeLogs(app.getPath('appData')))
  logs.escrever('info', `app ${app.getVersion()} iniciado`)
  try {
    criarBandeja()
  } catch (erro) {
    // Sem o ícone o app ainda precisa da janela, do IPC e do motor (R15-07).
    logs.escrever('erro', `bandeja não criada: ${String(erro)}`)
  }
  registerIpcHandlers(ipcMain, () => app.getVersion())
  registerEngineHandlers(ipcMain, () => engineStatus.get())
  protocol.handle(PROTOCOLO_DO_VIDEO, (pedido) => repassarVideo(pedido, motorPronto))
  registerVideoHandlers(ipcMain)
  registerLogsHandlers(ipcMain, async () => {
    const erro = await shell.openPath(pastaDeLogs(app.getPath('appData')))
    if (erro) throw new Error(erro)
  })
  registerQueueHandlers(ipcMain, {
    listar: () => motorPronto().listarJobs(),
    acao: (jobId, acao) => motorPronto().acaoNoJob(jobId, acao),
  })
  registerAppointmentHandlers(ipcMain, {
    listar: () => motorPronto().listarCompromissos(),
    criar: (novo) => motorPronto().criarCompromisso(novo),
    atualizar: (compromissoId, dados) => motorPronto().atualizarCompromisso(compromissoId, dados),
    cancelar: (compromissoId) => motorPronto().cancelarCompromisso(compromissoId),
  })
  registerAgendaHandlers(ipcMain, {
    status: () => motorPronto().statusAgendaGoogle(),
    conectar: () => contaAgenda().conectar(),
    sincronizar: (modo) => motorPronto().definirSincronizacaoAgenda(modo),
  })
  registerPeakTableHandlers(ipcMain, {
    ler: () => motorPronto().lerTabelaDePicos(),
    gravar: (rede, janelas) => motorPronto().gravarJanelasDePico(rede, janelas),
    restaurar: (rede) => motorPronto().restaurarPicoPadrao(rede),
  })
  registerPeakSuggestionHandlers(ipcMain, {
    listar: () => motorPronto().listarSugestoesPico(),
    decidir: (id, aceitar) => motorPronto().decidirSugestaoPico(id, aceitar),
  })
  registerCommentsHandlers(ipcMain, {
    ler: (inicio, fim) => motorPronto().lerAnaliseComentarios(inicio, fim),
    analisar: () => motorPronto().analisarComentarios(),
  })
  registerMetricsHandlers(ipcMain, {
    listar: () => motorPronto().listarMetricas(),
    coletar: () => motorPronto().coletarMetricas(),
  })
  registerCrosspostHandlers(ipcMain, {
    ler: () => motorPronto().lerRegraCrosspost(),
    gravar: (regra) => motorPronto().gravarRegraCrosspost(regra),
  })
  registerSettingsHandlers(ipcMain, {
    ler: () => motorPronto().lerConfiguracoes(),
    gravar: async (mudancas) => {
      const atual = await motorPronto().gravarConfiguracoes(mudancas)
      aplicaIdsDoMotor(atual.values)
      if (typeof mudancas.start_with_windows === 'boolean' && app.isPackaged) {
        app.setLoginItemSettings(opcoesDeInicio(mudancas.start_with_windows))
      }
      try {
        await reentregarAoTrocarProvedor({ cofre: cofreDoApp(), motor: motorPronto() }, mudancas)
      } catch (erro) {
        logs.escrever('erro', `chave do LLM não entregue ao motor: ${String(erro)}`)
      }
      return atual
    },
    salvarChave: (provedor, modelo, chave) =>
      salvarChaveLlm({ cofre: cofreDoApp(), motor: motorPronto() }, provedor, modelo, chave),
    baixarModelo: (modelo) => motorPronto().baixarModeloTranscricao(modelo),
  })
  registerAccountHandlers(ipcMain, {
    listar: () => motorPronto().listarContas(),
    conectarYoutube: () => contaYoutube().conectar().then(entregarTokensAgora),
    conectarInstagram: () => contaInstagram().conectar().then(entregarTokensAgora),
    conectarTikTok: () => contaTikTok().conectar().then(entregarTokensAgora),
    desconectar: async (id) => {
      const conta = (await motorPronto().listarContas()).find((c) => c.id === id)
      if (conta?.network === 'instagram') return contaInstagram().desconectar(id)
      if (conta?.network === 'tiktok') return contaTikTok().desconectar(id)
      return contaYoutube().desconectar(id)
    },
  })
  registerReviewHandlers(ipcMain, {
    listarVideos: () => motorPronto().listarVideos(),
    lerRevisao: (videoId) => motorPronto().lerRevisao(videoId),
    editarMetadados: (videoId, rede, edicao) =>
      motorPronto().editarMetadados(videoId, rede, edicao),
    aprovar: (videoId, agendadoPara, impressoes) =>
      motorPronto().aprovarRevisao(videoId, agendadoPara, impressoes),
    agendarRedesFaltantes: (videoId, agendadoPara) =>
      motorPronto().agendarRedesFaltantes(videoId, agendadoPara),
    descartar: (videoId) => motorPronto().descartarRevisao(videoId),
    listarMiniaturas: (videoId) => motorPronto().listarMiniaturas(videoId),
    escolherMiniatura: (videoId, derivadoId) =>
      motorPronto().escolherMiniatura(videoId, derivadoId),
    listarEtapas: (videoId) => motorPronto().listarEtapas(videoId),
    lerProximoPico: (rede, itemId) => motorPronto().lerProximoPico(rede, itemId),
    salvarEtapas: (videoId, mudancas) => motorPronto().salvarEtapas(videoId, mudancas),
  })
  registerPublicationHandlers(ipcMain, {
    listar: () => motorPronto().listarPublicacoes(),
    buscar: (publicacaoId) => motorPronto().buscarPublicacao(publicacaoId),
    reagendar: (publicacaoId, agendadaPara) =>
      motorPronto().reagendarPublicacao(publicacaoId, agendadaPara),
    cancelar: (publicacaoId) => motorPronto().cancelarPublicacao(publicacaoId),
    publicarAgora: (publicacaoId) => motorPronto().publicarAgora(publicacaoId),
    remarcarParaProximoPico: (publicacaoId) => motorPronto().remarcarParaProximoPico(publicacaoId),
  })
  registerImportHandlers(ipcMain, {
    importar: (caminhos) => motorPronto().importar(caminhos),
    buscarJob: (jobId) => motorPronto().buscarJob(jobId),
    // Um diálogo por tipo: no Windows e no Linux, openFile com openDirectory só mostra pastas.
    escolherArquivos: () => escolherCaminhos(['openFile', 'multiSelections']),
    escolherPasta: () => escolherCaminhos(['openDirectory']),
  })
  createWindow()
  void startMotor(logs)
  iniciarAtualizacao(logs)
  iniciarAvisosDePublicacoes(logs)
  iniciarLembretesDeCompromissos(logs)
  iniciarSincronizacaoDaAgenda(logs)
})

async function escolherCaminhos(
  properties: NonNullable<OpenDialogOptions['properties']>,
): Promise<string[]> {
  const escolha = await dialog.showOpenDialog({ properties })
  return escolha.canceled ? [] : escolha.filePaths
}

// Avisa no Windows quando uma publicação é concluída, falha de vez ou atrasa (RF-16).
function iniciarAvisosDePublicacoes(logs: AppLog): void {
  const monitor = new MonitorDePublicacoes({
    listar: async () => (await motorPronto().listarPublicacoes()).items,
    listarContas: () => motorPronto().listarContas(),
    notificar: mostrarAvisoDePublicacao,
    registrar: (mensagem) => logs.escrever('erro', mensagem),
  })
  monitor.iniciar()
  app.on('will-quit', () => monitor.parar())
}

function iniciarLembretesDeCompromissos(logs: AppLog): void {
  const monitor = new MonitorDeLembretes({
    buscar: async () => (await motorPronto().lembretesVencidos()).items,
    lerFuso: async () => (await motorPronto().lerConfiguracoes()).values.timezone,
    notificar: mostrarLembrete,
    registrar: (mensagem) => logs.escrever('erro', mensagem),
  })
  monitor.iniciar()
  app.on('will-quit', () => monitor.parar())
}

// Sincroniza a agenda a cada 5 minutos enquanto ela estiver conectada (RF-31, F6-1-T06).
function iniciarSincronizacaoDaAgenda(logs: AppLog): void {
  const sincronizador = new SincronizadorDaAgenda({
    oauth: oauthDaAgenda(),
    motor: motorPronto,
    registrar: (mensagem) => logs.escrever('erro', mensagem),
    notificar: mostrarLembrete,
  })
  sincronizadorDaAgenda = sincronizador
  sincronizador.iniciar()
  app.on('will-quit', () => sincronizador.parar())
}

function mostrarLembrete(aviso: AvisoDeLembrete): void {
  if (!Notification.isSupported()) return
  new Notification({ title: aviso.titulo, body: aviso.mensagem }).show()
}

function mostrarAvisoDePublicacao(aviso: AvisoDePublicacao): void {
  bandeja?.registrarPublicacao(aviso.tipo)
  if (!Notification.isSupported()) return
  new Notification(mensagemDoAviso(aviso)).show()
}

// Em desenvolvimento não há release para comparar: o auto-update só roda no app instalado.
function iniciarAtualizacao(logs: AppLog): void {
  if (!app.isPackaged) return
  const controller = new UpdaterController(autoUpdater, {
    avisarVersaoBaixada: (versao) => {
      new Notification({
        title: TEXTOS_MAIN.atualizacaoBaixadaTitulo,
        body: TEXTOS_MAIN.atualizacaoBaixadaMensagem(versao),
      }).show()
    },
    registrar: (mensagem) => logs.escrever('info', mensagem),
  })
  controller.iniciar()
  app.on('will-quit', () => controller.parar())
}

// Sem `window-all-closed`: fechar a janela não encerra o app; a saída é pelo menu da bandeja.

// O motor encerra primeiro de forma graciosa e, só se não sair a tempo, à força com a árvore de
// processos (FFmpeg incluso); por isso a saída espera por ele (FC1-T22).
let motorEncerrado = false
app.on('will-quit', (event) => {
  if (motorEncerrado || engine === undefined) return
  motorEncerrado = true
  event.preventDefault()
  void engine.stop().finally(() => app.quit())
})
