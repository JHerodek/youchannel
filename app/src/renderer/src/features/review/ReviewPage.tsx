import { useEffect, useRef, useState } from 'react'
import type {
  EdicaoDeMetadados,
  EstadoDaEtapa,
  EtapasDoVideo,
  ImpressoesDoTexto,
  MetadadosDaRede,
  MiniaturaDaRevisao,
  RevisaoDoVideo,
  VideoResumo,
} from '../../../../shared/ipc'
import { AvisosDoItem } from '../../lib/AvisosDoItem'
import { TEXTOS } from '../../lib/strings'
import { EVENTO_CONFIGURACOES_SALVAS } from '../settings/eventoDeConfiguracoes'
import { EVENTO_PICOS_MUDARAM } from '../settings/eventoDePicos'
import {
  contadoresDaRede,
  motivoDoMotor,
  type Contador,
  edicaoDoFormulario,
  foiRecusaPorConflito,
  horarioParaUtc,
  impressoesDe,
  itemEncerrado,
  podeAprovar,
  podeDescartar,
  rotuloDaRede,
  textoDaLista,
  utcParaHorarioLocal,
} from './revisaoLogica'

/** Etapas de edição escolhíveis por vídeo (RF-22). A ordem é a da tela. */
const ETAPAS = ['corte', 'reenquadramento', 'legendas', 'quadros'] as const
type EscolhaDeEtapa = 'padrao' | 'ligada' | 'desligada'

function escolhaDaEtapa(estado: EstadoDaEtapa): EscolhaDeEtapa {
  if (!estado.personalizada) return 'padrao'
  return estado.ativa ? 'ligada' : 'desligada'
}

/** Fuso das Configurações que não definem um (igual ao do Calendário). */
const FUSO_PADRAO = 'America/Sao_Paulo'

/** Intervalo entre novas tentativas de ler o fuso enquanto o motor não responde. */
const INTERVALO_LEITURA_FUSO_MS = 1000

/** Edição digitada e ainda não salva no formulário de uma rede. */
interface EdicaoPendente {
  edicao: EdicaoDeMetadados
  salvavel: boolean
}

/** Intervalo entre consultas da lista de vídeos da tela Revisão. */
export const INTERVALO_LISTA_VIDEOS_MS = 2000

/** Tela Revisão (RF-05): nada é agendado sem clique explícito em "Aprovar e agendar" (RN-03). */
function mensagemDaFalha(falha: unknown): string {
  const motivo = motivoDoMotor(falha)
  return motivo === null ? TEXTOS.revisao.erroAcao : TEXTOS.revisao.recusadoPeloMotor(motivo)
}

export function ReviewPage() {
  const [videos, setVideos] = useState<VideoResumo[] | null>(null)
  const [erroLista, setErroLista] = useState(false)
  const [revisao, setRevisao] = useState<RevisaoDoVideo | null>(null)
  const [versao, setVersao] = useState(0)
  // Gravações por rede: o formulário salvo renasce com o que o motor guardou (R12-54).
  const [gravacoes, setGravacoes] = useState<Record<string, number>>({})
  const [agendandoFaltantes, setAgendandoFaltantes] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [semConta, setSemConta] = useState<string[]>([])
  // null: o usuário não tocou no campo desde a abertura, e vale a sugestão.
  const [horarioDigitado, setHorarioDigitado] = useState<string | null>(null)
  // null: ainda não lido. Sem ele não se sugere nem se agenda (RN-09).
  const [fuso, setFuso] = useState<string | null>(null)
  // Cada carga recria o player: a edição refeita troca o arquivo sem mudar a URL.
  const [video, setVideo] = useState<{ url: string; carga: number } | null>(null)
  const [erroVideo, setErroVideo] = useState(false)
  const cargaDoVideoRef = useRef(0)
  const [miniaturas, setMiniaturas] = useState<MiniaturaDaRevisao[]>([])
  const [erroMiniaturas, setErroMiniaturas] = useState(false)
  const [etapas, setEtapas] = useState<EtapasDoVideo | null>(null)
  const [escolhasDeEtapa, setEscolhasDeEtapa] = useState<Record<string, EscolhaDeEtapa>>({})
  const [mensagemEtapas, setMensagemEtapas] = useState<string | null>(null)
  // Etapas como o motor as mandou por último, para a releitura saber o que não foi salvo.
  const etapasRef = useRef<EtapasDoVideo | null>(null)
  // Cada leitura ou gravação de etapas tem um número: resposta ultrapassada é descartada.
  const pedidoDeEtapasRef = useRef(0)
  const [decidindo, setDecidindo] = useState(false)
  const [picoUtc, setPicoUtc] = useState<string | null>(null)
  // Cada abertura de vídeo tem um número: resposta de outra abertura é descartada.
  const aberturaRef = useRef(0)
  const pendentesRef = useRef(new Map<string, EdicaoPendente>())
  // Vídeo carregado na tela, para o que roda fora da renderização.
  const revisaoAbertaRef = useRef<RevisaoDoVideo | null>(null)
  // Cada texto de revisão mostrado conta: releitura periódica ultrapassada é descartada.
  const mostradasRef = useRef(0)
  // Última versão de `acompanharAberta`, para o laço de consulta montado uma vez só.
  const acompanharRef = useRef<((lista: VideoResumo[]) => Promise<void>) | null>(null)
  // O que já foi visto do vídeo aberto, para reler só quando o motor avançar (R14-05).
  const acompanhadoRef = useRef<{ abertura: number; estado: string; concluidos: string } | null>(
    null,
  )
  // Cada pedido de pico tem um número: resposta de um pedido anterior é descartada.
  const pedidoDePicoRef = useRef(0)

  useEffect(() => {
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    // A biblioteca muda com as importações: a lista se atualiza sozinha, como a Fila (RF-05).
    const consultar = async (): Promise<void> => {
      try {
        const lista = await window.youchannel.listarVideos()
        if (!ativo) return
        setVideos(lista.items)
        setErroLista(false)
        await acompanharRef.current?.(lista.items)
      } catch {
        if (ativo) setErroLista(true)
      }
      if (ativo) timer = setTimeout(() => void consultar(), INTERVALO_LISTA_VIDEOS_MS)
    }
    void consultar()
    return () => {
      ativo = false
      clearTimeout(timer)
    }
  }, [])

  function mostrar(nova: RevisaoDoVideo): void {
    mostradasRef.current += 1
    revisaoAbertaRef.current = nova
    setRevisao(nova)
  }

  /** RF-11: sugere o próximo pico da primeira rede da regra e o usa como horário inicial. */
  async function sugerirPico(carregada: RevisaoDoVideo, abertura: number): Promise<void> {
    const pedido = ++pedidoDePicoRef.current
    const rede = carregada.redesDaRegra[0]
    if (!rede) return
    try {
      // As publicações do próprio item não ocupam o horário dele (R12-11). Item em revisão
      // também pode tê-las, se voltou de aprovado (R12-30), então o id vai sempre (R12-32).
      const pico = await window.youchannel.lerProximoPico(rede, carregada.item.id)
      if (abertura === aberturaRef.current && pedido === pedidoDePicoRef.current) {
        setPicoUtc(pico.momentoUtc)
      }
    } catch {
      // sem sugestão: o horário continua em branco para o usuário escolher
    }
  }

  useEffect(() => {
    // O horário é sugerido e aprovado no fuso das Configurações (RN-09). O motor pode ainda não
    // estar pronto: tenta até ler, e relê quando as Configurações são salvas.
    let ativo = true
    let leitura = 0
    let timer: ReturnType<typeof setTimeout> | undefined
    const ler = async (atual: number): Promise<void> => {
      try {
        const configuracoes = await window.youchannel.lerConfiguracoes()
        if (ativo && atual === leitura) setFuso(configuracoes.values.timezone || FUSO_PADRAO)
      } catch {
        if (ativo && atual === leitura) {
          timer = setTimeout(() => void ler(atual), INTERVALO_LEITURA_FUSO_MS)
        }
      }
    }
    // O pico guardado deixou de valer: pede outro. O horário digitado não muda (RF-11).
    const pedirPicoDeNovo = (): void => {
      setPicoUtc(null)
      const aberta = revisaoAbertaRef.current
      if (aberta) void sugerirPico(aberta, aberturaRef.current)
    }
    const reler = (): void => {
      clearTimeout(timer)
      setFuso(null)
      void ler(++leitura)
      pedirPicoDeNovo()
      const aberta = revisaoAbertaRef.current
      if (!aberta) return
      // O padrão das etapas vem das Configurações.
      void recarregarEtapas(aberta.item.id, aberturaRef.current)
    }
    void ler(leitura)
    window.addEventListener(EVENTO_CONFIGURACOES_SALVAS, reler)
    window.addEventListener(EVENTO_PICOS_MUDARAM, pedirPicoDeNovo)
    return () => {
      ativo = false
      clearTimeout(timer)
      window.removeEventListener(EVENTO_CONFIGURACOES_SALVAS, reler)
      window.removeEventListener(EVENTO_PICOS_MUDARAM, pedirPicoDeNovo)
    }
  }, [])

  function registrarPendente(rede: string, pendente: EdicaoPendente | null): void {
    if (pendente) pendentesRef.current.set(rede, pendente)
    else pendentesRef.current.delete(rede)
  }

  function contarGravacao(rede: string): void {
    setGravacoes((atual) => ({ ...atual, [rede]: (atual[rede] ?? 0) + 1 }))
  }

  async function abrir(videoId: number): Promise<void> {
    const abertura = ++aberturaRef.current
    let carregada: RevisaoDoVideo
    try {
      const novaRevisao = await window.youchannel.lerRevisao(videoId)
      if (abertura !== aberturaRef.current) return
      mostrar(novaRevisao)
      etapasRef.current = null
      acompanhadoRef.current = { abertura, estado: novaRevisao.item.state, concluidos: '' }
      setVersao((v) => v + 1)
      setHorarioDigitado(null)
      setPicoUtc(null)
      setSemConta([])
      setErro(null)
      carregada = novaRevisao
      setVideo(null)
      void carregarVideo(videoId, abertura)
    } catch {
      if (abertura === aberturaRef.current) setErro(TEXTOS.revisao.erroCarregar)
      return
    }
    await sugerirPico(carregada, abertura)
    if (abertura !== aberturaRef.current) return
    await carregarMiniaturas(videoId, abertura)
    if (abertura !== aberturaRef.current) return
    await carregarEtapas(videoId, abertura)
  }

  function mostrarEtapas(estados: EtapasDoVideo, anteriores: EtapasDoVideo | null): void {
    etapasRef.current = estados
    setEtapas(estados)
    setEscolhasDeEtapa((escolhas) =>
      Object.fromEntries(
        Object.entries(estados).map(([etapa, estado]) => {
          const antes = anteriores?.[etapa as keyof EtapasDoVideo]
          // A escolha mudada na tela e ainda não salva fica.
          const pendente = antes !== undefined && escolhas[etapa] !== escolhaDaEtapa(antes)
          return [etapa, pendente ? escolhas[etapa] : escolhaDaEtapa(estado)]
        }),
      ),
    )
  }

  async function carregarEtapas(videoId: number, abertura: number): Promise<void> {
    const pedido = ++pedidoDeEtapasRef.current
    try {
      const estados = await window.youchannel.listarEtapas(videoId)
      if (abertura !== aberturaRef.current || pedido !== pedidoDeEtapasRef.current) return
      mostrarEtapas(estados, null)
      setMensagemEtapas(null)
    } catch {
      if (abertura === aberturaRef.current) setEtapas(null)
    }
  }

  /** Relê as etapas do vídeo já aberto, sem perder o que não foi salvo nem a mensagem. */
  async function recarregarEtapas(videoId: number, abertura: number): Promise<void> {
    const anteriores = etapasRef.current
    // Sem a primeira leitura, quem mostra as etapas é a abertura.
    if (!anteriores) return
    const pedido = ++pedidoDeEtapasRef.current
    try {
      const estados = await window.youchannel.listarEtapas(videoId)
      if (abertura !== aberturaRef.current || pedido !== pedidoDeEtapasRef.current) return
      mostrarEtapas(estados, anteriores)
    } catch {
      // fica o que está na tela
    }
  }

  async function salvarEtapas(): Promise<void> {
    if (!revisao || !etapas) return
    const mudancas: Record<string, boolean | null> = {}
    for (const etapa of ETAPAS) {
      const atual = escolhaDaEtapa(etapas[etapa] ?? { ativa: false, personalizada: false })
      const nova = escolhasDeEtapa[etapa] ?? 'padrao'
      if (nova === atual) continue
      mudancas[etapa] = nova === 'padrao' ? null : nova === 'ligada'
    }
    if (Object.keys(mudancas).length === 0) {
      setMensagemEtapas(TEXTOS.revisao.etapasNadaMudou)
      return
    }
    const abertura = aberturaRef.current
    try {
      const novas = await window.youchannel.salvarEtapas(revisao.item.id, mudancas)
      if (abertura !== aberturaRef.current) return
      // Releitura pedida antes da gravação não pode passar por cima dela.
      pedidoDeEtapasRef.current += 1
      mostrarEtapas(novas, null)
      setMensagemEtapas(TEXTOS.revisao.etapasSalvas)
      // Ligar ou desligar uma etapa já muda qual arquivo será publicado.
      void carregarVideo(revisao.item.id, abertura)
      // A edição roda de novo: os quadros e a capa podem ter mudado.
      await carregarMiniaturas(revisao.item.id, abertura)
    } catch {
      if (abertura === aberturaRef.current) setMensagemEtapas(TEXTOS.revisao.erroEtapas)
    }
  }

  async function carregarVideo(videoId: number, abertura: number): Promise<void> {
    const carga = ++cargaDoVideoRef.current
    try {
      const url = await window.youchannel.urlDoVideo(videoId)
      if (abertura !== aberturaRef.current || carga !== cargaDoVideoRef.current) return
      setVideo({ url, carga })
      setErroVideo(false)
    } catch {
      // sem a URL não há player; a próxima abertura ou mudança do item tenta de novo
    }
  }

  async function carregarMiniaturas(videoId: number, abertura: number): Promise<void> {
    try {
      const lista = await window.youchannel.listarMiniaturas(videoId)
      if (abertura !== aberturaRef.current) return
      setMiniaturas(lista.items)
      setErroMiniaturas(false)
    } catch {
      if (abertura !== aberturaRef.current) return
      setMiniaturas([])
      setErroMiniaturas(true)
    }
  }

  /**
   * RF-05, FL-01: o vídeo aberto ainda pode estar em processamento. Quando o estado muda ou um
   * job dele termina, relê a revisão e os quadros. O digitado e não salvo fica (R12-54).
   */
  async function acompanharAberta(lista: VideoResumo[]): Promise<void> {
    const visto = acompanhadoRef.current
    const aberta = revisaoAbertaRef.current
    if (!visto || !aberta || visto.abertura !== aberturaRef.current) return
    const videoId = aberta.item.id
    const estado = lista.find((video) => video.id === videoId)?.state ?? visto.estado
    let concluidos = visto.concluidos
    try {
      const jobs = await window.youchannel.listarJobs()
      concluidos = jobs.items
        .filter((job) => job.itemId === videoId && job.state === 'concluido')
        .map((job) => job.id)
        .join()
    } catch {
      // sem a fila, vale só o estado; a próxima consulta tenta de novo
    }
    if (estado === visto.estado && concluidos === visto.concluidos) return
    const mostradas = mostradasRef.current
    try {
      const atual = await window.youchannel.lerRevisao(videoId)
      // Outro vídeo aberto ou texto mais novo na tela: fica para a próxima consulta.
      if (visto.abertura !== aberturaRef.current || mostradas !== mostradasRef.current) return
      mostrar(atual)
    } catch {
      return
    }
    acompanhadoRef.current = { abertura: visto.abertura, estado, concluidos }
    void carregarVideo(videoId, visto.abertura)
    await carregarMiniaturas(videoId, visto.abertura)
    await recarregarEtapas(videoId, visto.abertura)
  }

  useEffect(() => {
    acompanharRef.current = acompanharAberta
  })

  async function escolherMiniatura(derivadoId: number): Promise<void> {
    if (!revisao) return
    const abertura = aberturaRef.current
    try {
      const lista = await window.youchannel.escolherMiniatura(revisao.item.id, derivadoId)
      if (abertura !== aberturaRef.current) return
      setMiniaturas(lista.items)
      setErroMiniaturas(false)
    } catch {
      if (abertura === aberturaRef.current) setErroMiniaturas(true)
    }
  }

  async function salvar(rede: string, edicao: EdicaoDeMetadados): Promise<void> {
    if (!revisao) return
    const abertura = aberturaRef.current
    try {
      const salva = await window.youchannel.editarMetadados(revisao.item.id, rede, edicao)
      if (abertura !== aberturaRef.current) return
      mostrar(salva)
      contarGravacao(rede)
      setErro(null)
    } catch (falha) {
      if (abertura === aberturaRef.current) setErro(mensagemDaFalha(falha))
    }
  }

  /** R12-47: a edição ainda não salva é gravada antes; só se aprova o que o motor guardou. */
  async function aprovar(): Promise<void> {
    if (!revisao || utc === null) return
    const abertura = aberturaRef.current
    const videoId = revisao.item.id
    const pendentes = [...pendentesRef.current]
    const invalidas = pendentes.filter(([, pendente]) => !pendente.salvavel)
    if (invalidas.length > 0) {
      setErro(TEXTOS.revisao.edicaoNaoSalvavel(invalidas.map(([rede]) => rotuloDaRede(rede))))
      return
    }
    // R12-48: o motor confere o texto exibido no clique. Do que for salvo agora, só a rede
    // editada muda: o resto da resposta ainda não foi visto.
    const impressoes = impressoesDe(revisao.metadata)
    setDecidindo(true)
    try {
      for (const [rede, { edicao }] of pendentes) {
        const salva = await window.youchannel.editarMetadados(videoId, rede, edicao)
        if (abertura === aberturaRef.current) {
          mostrar(salva)
          contarGravacao(rede)
        }
        Object.assign(impressoes, impressoesDe(salva.metadata.filter((m) => m.network === rede)))
      }
      const aprovada =
        Object.keys(impressoes).length > 0
          ? await window.youchannel.aprovarRevisao(videoId, utc, impressoes)
          : await window.youchannel.aprovarRevisao(videoId, utc)
      if (abertura !== aberturaRef.current) return
      mostrar(aprovada)
      setSemConta(aprovada.redesSemConta ?? [])
      setErro(null)
    } catch (falha) {
      if (foiRecusaPorConflito(falha)) await relerAposConflito(videoId, impressoes, abertura)
      else if (abertura === aberturaRef.current) setErro(mensagemDaFalha(falha))
    } finally {
      setDecidindo(false)
    }
  }

  /** R12-48: relê a revisão e, se o texto mudou, mostra o novo e pede para revisar. */
  async function relerAposConflito(
    videoId: number,
    enviadas: ImpressoesDoTexto,
    abertura: number,
  ): Promise<void> {
    try {
      const atual = await window.youchannel.lerRevisao(videoId)
      if (abertura !== aberturaRef.current) return
      mostrar(atual)
      const mudadas = atual.metadata
        .filter((m) => atual.redesDaRegra.includes(m.network))
        .filter((m) => m.fingerprint !== enviadas[m.network])
        .map((m) => rotuloDaRede(m.network))
      setErro(mudadas.length > 0 ? TEXTOS.revisao.textoMudou(mudadas) : TEXTOS.revisao.erroAcao)
    } catch {
      if (abertura === aberturaRef.current) setErro(TEXTOS.revisao.erroAcao)
    }
  }

  async function agendarFaltantes(): Promise<void> {
    if (!revisao || utc === null || agendandoFaltantes) return
    const abertura = aberturaRef.current
    setAgendandoFaltantes(true)
    try {
      const agendada = await window.youchannel.agendarRedesFaltantes(revisao.item.id, utc)
      if (abertura !== aberturaRef.current) return
      mostrar(agendada)
      setSemConta(agendada.redesSemConta ?? [])
      setErro(null)
    } catch (falha) {
      if (abertura === aberturaRef.current) setErro(mensagemDaFalha(falha))
    } finally {
      setAgendandoFaltantes(false)
    }
  }

  async function descartar(): Promise<void> {
    if (!revisao) return
    const abertura = aberturaRef.current
    setDecidindo(true)
    try {
      const descartada = await window.youchannel.descartarRevisao(revisao.item.id)
      if (abertura !== aberturaRef.current) return
      mostrar(descartada)
      setErro(null)
    } catch (falha) {
      if (abertura === aberturaRef.current) {
        setErro(
          foiRecusaPorConflito(falha) ? TEXTOS.revisao.descarteRecusado : TEXTOS.revisao.erroAcao,
        )
      }
    } finally {
      setDecidindo(false)
    }
  }

  // Um só fuso, o das Configurações, para sugerir e para agendar (o motor manda o instante).
  const sugeridoLocal = picoUtc && fuso ? utcParaHorarioLocal(picoUtc, fuso) : null
  const horarioLocal = horarioDigitado ?? sugeridoLocal ?? ''
  const utc = fuso === null ? null : horarioParaUtc(horarioLocal, fuso)

  // FL-01: rede da regra sem geração ganha formulário vazio, para escrever à mão.
  const formularios: MetadadosDaRede[] = revisao
    ? [
        ...revisao.metadata,
        ...(revisao.redesSemMetadados ?? []).map((rede) => ({
          ...rede,
          title: '',
          description: '',
          hashtags: [],
          tags: [],
          adjusted: false,
        })),
      ]
    : []

  // R12-43: só se aprova com texto salvo em todas as redes da regra.
  const redesSemTexto =
    revisao?.item.state === 'transcrito'
      ? (revisao.redesSemMetadados ?? []).map((rede) => rede.network)
      : []

  // RF-05: o motor só aceita edição antes da aprovação.
  const somenteLeitura = revisao !== null && revisao.item.state !== 'transcrito'

  const encerrado = revisao !== null && itemEncerrado(revisao.item.state)

  const textos = TEXTOS.revisao
  const motivoSemDescarte = revisao
    ? textos.descarteIndisponivel[revisao.item.state as keyof typeof textos.descarteIndisponivel]
    : undefined
  return (
    <section aria-labelledby="titulo-revisao" className="w-full max-w-2xl space-y-4">
      <h2 id="titulo-revisao" className="text-xl font-semibold">
        {textos.titulo}
      </h2>
      <p className="text-sm">{textos.instrucao}</p>
      {erroLista && <p role="alert">{textos.erroLista}</p>}
      {videos !== null && videos.length === 0 && <p>{textos.nenhumVideo}</p>}
      {videos !== null && videos.length > 0 && (
        <label className="block space-y-1">
          <span className="font-medium">{textos.escolher}</span>
          <select
            className="w-full rounded border border-neutral-400 p-2"
            value={revisao?.item.id ?? ''}
            onChange={(evento) => void abrir(Number(evento.target.value))}
          >
            <option value="" disabled>
              {textos.escolher}
            </option>
            {videos.map((video) => (
              <option key={video.id} value={video.id}>
                {video.sourcePath}
              </option>
            ))}
          </select>
        </label>
      )}
      {erro && <p role="alert">{erro}</p>}
      {semConta.length > 0 && (
        <p role="status">
          {TEXTOS.revisao.semConta(
            semConta.map(
              (rede) => (TEXTOS.revisao.redes as Record<string, string | undefined>)[rede] ?? rede,
            ),
          )}
        </p>
      )}
      {revisao && (
        <div className="space-y-4">
          <p className="text-sm font-medium">
            {textos.estados[revisao.item.state as keyof typeof textos.estados] ??
              revisao.item.state}
            {revisao.item.scheduledFor &&
              fuso &&
              ` · ${textos.agendadoPara(new Date(revisao.item.scheduledFor).toLocaleString('pt-BR', { timeZone: fuso }))}`}
          </p>
          <AvisosDoItem avisos={revisao.item.warnings} />
          {video && (
            <div>
              <h3 className="font-semibold">{textos.videoTitulo}</h3>
              <video
                key={video.carga}
                src={video.url}
                controls
                preload="metadata"
                aria-label={textos.videoRotulo}
                className="max-h-96 w-full rounded"
                onError={() => setErroVideo(true)}
              />
              {erroVideo && <p role="alert">{textos.erroVideo}</p>}
            </div>
          )}
          {etapas && (
            <div className="space-y-2">
              <h3 className="font-semibold">{textos.etapasTitulo}</h3>
              <p className="text-sm">{textos.etapasAjuda}</p>
              {ETAPAS.map((etapa) => (
                <div key={etapa} className="flex items-center justify-between gap-2 text-sm">
                  <span>{textos.etapaRotulos[etapa]}</span>
                  <select
                    aria-label={textos.etapaRotulos[etapa]}
                    className="rounded border border-neutral-400 p-1"
                    value={escolhasDeEtapa[etapa] ?? 'padrao'}
                    disabled={encerrado}
                    onChange={(evento) =>
                      setEscolhasDeEtapa((atual) => ({
                        ...atual,
                        [etapa]: evento.target.value as EscolhaDeEtapa,
                      }))
                    }
                  >
                    {(['padrao', 'ligada', 'desligada'] as const).map((opcao) => (
                      <option key={opcao} value={opcao}>
                        {textos.opcoesDeEtapa[opcao]}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
              <button
                type="button"
                className="rounded border border-neutral-400 px-3 py-1 disabled:opacity-50"
                disabled={encerrado}
                onClick={() => void salvarEtapas()}
              >
                {textos.salvarEtapas}
              </button>
              {encerrado && <p className="text-sm">{textos.etapasEncerradas}</p>}
              {mensagemEtapas && (
                <p role="status" className="text-sm">
                  {mensagemEtapas}
                </p>
              )}
            </div>
          )}
          <div>
            <h3 className="font-semibold">{textos.miniaturasTitulo}</h3>
            {erroMiniaturas && <p role="alert">{textos.erroMiniaturas}</p>}
            {miniaturas.length === 0 && !erroMiniaturas && (
              <p className="text-sm">{textos.miniaturasVazias}</p>
            )}
            <ul className="grid grid-cols-2 gap-3">
              {miniaturas.map((miniatura) => (
                <li
                  key={miniatura.id}
                  data-testid={`miniatura-${miniatura.id}`}
                  className={`space-y-1 rounded border p-2 ${miniatura.escolhida ? 'border-neutral-900' : 'border-neutral-300'}`}
                >
                  <img
                    src={miniatura.dataUrl}
                    alt={
                      miniatura.kind === 'capa'
                        ? textos.miniaturasTitulo
                        : textos.tempoMiniatura(miniatura.tempoS ?? 0)
                    }
                    className="w-full rounded"
                  />
                  <p className="text-xs">
                    {miniatura.kind === 'capa' ? 'Capa' : 'Quadro'}
                    {miniatura.tempoS !== null && ` · ${textos.tempoMiniatura(miniatura.tempoS)}`}
                  </p>
                  {miniatura.escolhida ? (
                    <p className="text-xs font-semibold">{textos.miniaturaEscolhida}</p>
                  ) : (
                    <button
                      type="button"
                      className="rounded border border-neutral-400 px-2 py-1 text-xs"
                      onClick={() => void escolherMiniatura(miniatura.id)}
                    >
                      {textos.usarMiniatura}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3 className="font-semibold">{textos.transcricao}</h3>
            {revisao.transcript ? (
              <>
                <p className="text-sm">{textos.idioma(revisao.transcript.language)}</p>
                <p className="whitespace-pre-wrap text-sm">{revisao.transcript.text}</p>
              </>
            ) : (
              <p className="text-sm">{textos.semTranscricao}</p>
            )}
          </div>
          <div className="space-y-4">
            <h3 className="font-semibold">{textos.metadados}</h3>
            {revisao.metadata.length === 0 && <p className="text-sm">{textos.semMetadados}</p>}
            {somenteLeitura && (
              <p className="text-sm">
                {revisao.item.state === 'aprovado'
                  ? textos.textoAprovadoBloqueado
                  : textos.textoBloqueado}
              </p>
            )}
            {formularios.map((linha) => (
              <FormularioDaRede
                key={`${versao}-${linha.network}-${somenteLeitura}-${gravacoes[linha.network] ?? 0}`}
                linha={linha}
                onSalvar={(edicao) => salvar(linha.network, edicao)}
                onPendente={registrarPendente}
                bloqueado={decidindo}
                somenteLeitura={somenteLeitura}
              />
            ))}
          </div>
          <div className="space-y-2 border-t border-neutral-400 pt-4">
            <div className="space-y-1">
              <label htmlFor="agendar-revisao" className="font-medium">
                {textos.agendamento}
              </label>
              <input
                id="agendar-revisao"
                type="datetime-local"
                className="rounded border border-neutral-400 p-2"
                value={horarioLocal}
                onChange={(evento) => setHorarioDigitado(evento.target.value)}
              />
              <p className="text-sm">{textos.agendamentoAjuda}</p>
              {fuso === null && <p className="text-sm">{textos.aguardandoFuso}</p>}
              {picoUtc && fuso && sugeridoLocal && (
                <p className="text-sm">
                  {textos.proximoHorarioSugerido(
                    new Date(picoUtc).toLocaleString('pt-BR', { timeZone: fuso }),
                  )}
                </p>
              )}
            </div>
            {revisao.item.state === 'aprovado' && (revisao.redesAAgendar ?? []).length > 0 && (
              <div className="space-y-1">
                <p className="text-sm">
                  {textos.faltantesAjuda((revisao.redesAAgendar ?? []).map(rotuloDaRede))}
                </p>
                <button
                  type="button"
                  className="rounded border border-neutral-400 px-3 py-1 disabled:opacity-50"
                  disabled={utc === null || agendandoFaltantes}
                  onClick={() => void agendarFaltantes()}
                >
                  {textos.agendarFaltantes}
                </button>
              </div>
            )}
            {redesSemTexto.length > 0 && (
              <p className="text-sm">{textos.faltaTexto(redesSemTexto.map(rotuloDaRede))}</p>
            )}
            <div className="flex gap-3">
              <button
                type="button"
                className="rounded border border-neutral-400 px-3 py-1 disabled:opacity-50"
                disabled={
                  decidindo ||
                  redesSemTexto.length > 0 ||
                  fuso === null ||
                  !podeAprovar(revisao.item.state, horarioLocal, fuso)
                }
                onClick={() => void aprovar()}
              >
                {textos.aprovar}
              </button>
              <button
                type="button"
                className="rounded border border-neutral-400 px-3 py-1 disabled:opacity-50"
                disabled={decidindo || !podeDescartar(revisao.item.state)}
                onClick={() => void descartar()}
              >
                {textos.descartar}
              </button>
            </div>
            {motivoSemDescarte && <p className="text-sm">{motivoSemDescarte}</p>}
          </div>
        </div>
      )}
    </section>
  )
}

function FormularioDaRede({
  linha,
  onSalvar,
  onPendente,
  bloqueado,
  somenteLeitura,
}: {
  linha: MetadadosDaRede
  onSalvar: (edicao: EdicaoDeMetadados) => Promise<void>
  /** Registra a edição ainda não salva (ou null), para a aprovação gravá-la. */
  onPendente: (rede: string, pendente: EdicaoPendente | null) => void
  bloqueado: boolean
  somenteLeitura: boolean
}) {
  const textos = TEXTOS.revisao
  const [titulo, setTitulo] = useState(linha.title)
  const [descricao, setDescricao] = useState(linha.description)
  const [hashtags, setHashtags] = useState(textoDaLista(linha.hashtags))
  const [tags, setTags] = useState(textoDaLista(linha.tags))
  const [salvando, setSalvando] = useState(false)
  // Texto do motor de que os campos partiram, e se outro chegou por cima de edição pendente.
  const [origem, setOrigem] = useState(() => edicaoDoFormulario(titulo, descricao, hashtags, tags))
  const [chegouTextoNovo, setChegouTextoNovo] = useState(false)

  const edicao = edicaoDoFormulario(titulo, descricao, hashtags, tags)
  const contadores = contadoresDaRede(edicao, linha.limits)
  const excedido = Object.values(contadores).some((c: Contador) => c.excedido)
  const rotulo = rotuloDaRede(linha.network)
  const salvavel = !excedido && titulo.trim() !== ''
  const original = edicaoDoFormulario(
    linha.title,
    linha.description,
    textoDaLista(linha.hashtags),
    textoDaLista(linha.tags),
  )
  const alterado = JSON.stringify(edicao) !== JSON.stringify(original)

  // Texto que muda no motor (LLM que terminou depois) aparece no campo sem edição pendente:
  // ninguém aprova o que não está na tela (R12-43). O que foi digitado fica, com aviso (R12-54).
  if (JSON.stringify(original) !== JSON.stringify(origem)) {
    setOrigem(original)
    if (JSON.stringify(edicao) === JSON.stringify(origem)) {
      setTitulo(linha.title)
      setDescricao(linha.description)
      setHashtags(textoDaLista(linha.hashtags))
      setTags(textoDaLista(linha.tags))
      setChegouTextoNovo(false)
    } else {
      setChegouTextoNovo(true)
    }
  }

  useEffect(() => {
    if (!alterado) return
    onPendente(linha.network, { edicao, salvavel })
    return () => onPendente(linha.network, null)
  })

  async function salvar(): Promise<void> {
    setSalvando(true)
    try {
      await onSalvar(edicao)
    } finally {
      setSalvando(false)
    }
  }

  return (
    // Enquanto salva ou aprova nada se digita: o que entrasse depois do envio se perderia.
    <fieldset
      className="space-y-3 rounded-lg border border-neutral-400 p-3"
      disabled={bloqueado || salvando}
    >
      <legend className="px-1 font-medium">{rotulo}</legend>
      {linha.adjusted && <p className="text-sm">{textos.ajustado}</p>}
      {chegouTextoNovo && alterado && (
        <p role="status" className="text-sm font-semibold">
          {textos.textoNovoDoLlm(rotulo)}
        </p>
      )}
      <ContadorDeCampo
        id={`titulo-${linha.network}`}
        rotulo={textos.tituloCampo}
        valor={titulo}
        onMudar={setTitulo}
        contador={contadores.titulo}
        somenteLeitura={somenteLeitura}
        multilinha={false}
      />
      <ContadorDeCampo
        id={`descricao-${linha.network}`}
        rotulo={textos.descricaoCampo}
        valor={descricao}
        onMudar={setDescricao}
        contador={contadores.descricao}
        somenteLeitura={somenteLeitura}
        multilinha
      />
      <label className="block space-y-1">
        <span className="text-sm">{textos.hashtagsCampo}</span>
        <input
          className="w-full rounded border border-neutral-400 p-2"
          value={hashtags}
          readOnly={somenteLeitura}
          onChange={(evento) => setHashtags(evento.target.value)}
        />
        <span className={`block text-sm ${contadores.hashtags.excedido ? 'font-semibold' : ''}`}>
          {textos.contadorHashtags(contadores.hashtags.usado, contadores.hashtags.maximo)}
        </span>
      </label>
      {contadores.mencoes.maximo !== null && (
        <span className={`block text-sm ${contadores.mencoes.excedido ? 'font-semibold' : ''}`}>
          {textos.contadorMencoes(contadores.mencoes.usado, contadores.mencoes.maximo)}
        </span>
      )}
      <ContadorDeCampo
        id={`tags-${linha.network}`}
        rotulo={textos.tagsCampo}
        valor={tags}
        onMudar={setTags}
        contador={contadores.tags}
        somenteLeitura={somenteLeitura}
        multilinha={false}
      />
      {excedido && (
        <p role="alert" className="text-sm">
          {textos.excedido}
        </p>
      )}
      <button
        type="button"
        className="rounded border border-neutral-400 px-3 py-1 disabled:opacity-50"
        disabled={somenteLeitura || !salvavel || salvando}
        onClick={() => void salvar()}
      >
        {salvando ? textos.salvando : textos.salvar}
      </button>
    </fieldset>
  )
}

function ContadorDeCampo({
  id,
  rotulo,
  valor,
  onMudar,
  contador,
  multilinha,
  somenteLeitura,
}: {
  id: string
  rotulo: string
  valor: string
  onMudar: (valor: string) => void
  contador: Contador
  multilinha: boolean
  somenteLeitura: boolean
}) {
  const classeCampo = 'w-full rounded border border-neutral-400 p-2'
  const campo = multilinha ? (
    <textarea
      id={id}
      className={classeCampo}
      rows={4}
      value={valor}
      readOnly={somenteLeitura}
      onChange={(evento) => onMudar(evento.target.value)}
    />
  ) : (
    <input
      id={id}
      className={classeCampo}
      value={valor}
      readOnly={somenteLeitura}
      onChange={(evento) => onMudar(evento.target.value)}
    />
  )
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="text-sm">
        {rotulo}
      </label>
      {campo}
      <p className={`text-sm ${contador.excedido ? 'font-semibold' : ''}`}>
        {TEXTOS.revisao.contador(contador.usado, contador.maximo)}
      </p>
    </div>
  )
}
