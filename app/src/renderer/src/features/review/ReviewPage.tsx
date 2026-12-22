import { useEffect, useState } from 'react'
import type {
  EdicaoDeMetadados,
  EstadoDaEtapa,
  EtapasDoVideo,
  MetadadosDaRede,
  MiniaturaDaRevisao,
  RevisaoDoVideo,
  VideoResumo,
} from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import {
  contadoresDaRede,
  motivoDoMotor,
  type Contador,
  edicaoDoFormulario,
  horarioParaUtc,
  podeAprovar,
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

/** Fuso usado enquanto as Configurações não chegam (igual ao do Calendário). */
const FUSO_PADRAO = 'America/Sao_Paulo'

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
  const [agendandoFaltantes, setAgendandoFaltantes] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [semConta, setSemConta] = useState<string[]>([])
  const [horarioLocal, setHorarioLocal] = useState('')
  const [fuso, setFuso] = useState(FUSO_PADRAO)
  const [miniaturas, setMiniaturas] = useState<MiniaturaDaRevisao[]>([])
  const [erroMiniaturas, setErroMiniaturas] = useState(false)
  const [etapas, setEtapas] = useState<EtapasDoVideo | null>(null)
  const [escolhasDeEtapa, setEscolhasDeEtapa] = useState<Record<string, EscolhaDeEtapa>>({})
  const [mensagemEtapas, setMensagemEtapas] = useState<string | null>(null)
  const [decidindo, setDecidindo] = useState(false)
  const [sugestaoDePico, setSugestaoDePico] = useState<string | null>(null)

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

  useEffect(() => {
    // O horário de aprovação é lido no fuso das Configurações (RN-09); sem elas, vale o padrão.
    let ativo = true
    void (async () => {
      try {
        const configuracoes = await window.youchannel.lerConfiguracoes()
        if (ativo) setFuso(configuracoes.values.timezone || FUSO_PADRAO)
      } catch {
        // mantém o fuso padrão
      }
    })()
    return () => {
      ativo = false
    }
  }, [])

  async function abrir(videoId: number): Promise<void> {
    let carregada: RevisaoDoVideo
    try {
      const novaRevisao = await window.youchannel.lerRevisao(videoId)
      setRevisao(novaRevisao)
      setVersao((v) => v + 1)
      setHorarioLocal('')
      setSugestaoDePico(null)
      setSemConta([])
      setErro(null)
      carregada = novaRevisao
    } catch {
      setErro(TEXTOS.revisao.erroCarregar)
      return
    }
    await sugerirPico(carregada)
    await carregarMiniaturas(videoId)
    await carregarEtapas(videoId)
  }

  /** RF-11: sugere o próximo pico da primeira rede da regra e o usa como horário inicial. */
  async function sugerirPico(carregada: RevisaoDoVideo): Promise<void> {
    const rede = carregada.redesDaRegra[0]
    if (!rede) return
    try {
      // As publicações do próprio item não ocupam o horário dele (R12-11). Item em revisão
      // também pode tê-las, se voltou de aprovado (R12-30), então o id vai sempre (R12-32).
      const pico = await window.youchannel.lerProximoPico(rede, carregada.item.id)
      if (!pico.momentoUtc) return
      const local = utcParaHorarioLocal(pico.momentoUtc, pico.fuso)
      if (local === null) return
      setHorarioLocal(local)
      setSugestaoDePico(
        TEXTOS.revisao.proximoHorarioSugerido(
          new Date(pico.momentoUtc).toLocaleString('pt-BR', { timeZone: pico.fuso }),
        ),
      )
    } catch {
      // sem sugestão: o horário continua em branco para o usuário escolher
    }
  }

  async function carregarEtapas(videoId: number): Promise<void> {
    try {
      const estados = await window.youchannel.listarEtapas(videoId)
      setEtapas(estados)
      setEscolhasDeEtapa(
        Object.fromEntries(
          Object.entries(estados).map(([etapa, estado]) => [etapa, escolhaDaEtapa(estado)]),
        ),
      )
      setMensagemEtapas(null)
    } catch {
      setEtapas(null)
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
    try {
      const novas = await window.youchannel.salvarEtapas(revisao.item.id, mudancas)
      setEtapas(novas)
      setEscolhasDeEtapa(
        Object.fromEntries(
          Object.entries(novas).map(([etapa, estado]) => [etapa, escolhaDaEtapa(estado)]),
        ),
      )
      setMensagemEtapas(TEXTOS.revisao.etapasSalvas)
      // A edição roda de novo: os quadros e a capa podem ter mudado.
      await carregarMiniaturas(revisao.item.id)
    } catch {
      setMensagemEtapas(TEXTOS.revisao.erroEtapas)
    }
  }

  async function carregarMiniaturas(videoId: number): Promise<void> {
    try {
      setMiniaturas((await window.youchannel.listarMiniaturas(videoId)).items)
      setErroMiniaturas(false)
    } catch {
      setMiniaturas([])
      setErroMiniaturas(true)
    }
  }

  async function escolherMiniatura(derivadoId: number): Promise<void> {
    if (!revisao) return
    try {
      const lista = await window.youchannel.escolherMiniatura(revisao.item.id, derivadoId)
      setMiniaturas(lista.items)
      setErroMiniaturas(false)
    } catch {
      setErroMiniaturas(true)
    }
  }

  async function salvar(rede: string, edicao: EdicaoDeMetadados): Promise<void> {
    if (!revisao) return
    try {
      setRevisao(await window.youchannel.editarMetadados(revisao.item.id, rede, edicao))
      setErro(null)
    } catch (falha) {
      setErro(mensagemDaFalha(falha))
    }
  }

  async function aprovar(): Promise<void> {
    const utc = horarioParaUtc(horarioLocal, fuso)
    if (!revisao || utc === null) return
    setDecidindo(true)
    try {
      const aprovada = await window.youchannel.aprovarRevisao(revisao.item.id, utc)
      setRevisao(aprovada)
      setSemConta(aprovada.redesSemConta ?? [])
      setErro(null)
    } catch (falha) {
      setErro(mensagemDaFalha(falha))
    } finally {
      setDecidindo(false)
    }
  }

  async function agendarFaltantes(): Promise<void> {
    const utc = horarioParaUtc(horarioLocal, fuso)
    if (!revisao || utc === null || agendandoFaltantes) return
    setAgendandoFaltantes(true)
    try {
      const agendada = await window.youchannel.agendarRedesFaltantes(revisao.item.id, utc)
      setRevisao(agendada)
      setSemConta(agendada.redesSemConta ?? [])
      setErro(null)
    } catch (falha) {
      setErro(mensagemDaFalha(falha))
    } finally {
      setAgendandoFaltantes(false)
    }
  }

  async function descartar(): Promise<void> {
    if (!revisao) return
    setDecidindo(true)
    try {
      setRevisao(await window.youchannel.descartarRevisao(revisao.item.id))
      setErro(null)
    } catch {
      setErro(TEXTOS.revisao.erroAcao)
    } finally {
      setDecidindo(false)
    }
  }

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

  const textos = TEXTOS.revisao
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
              ` · ${textos.agendadoPara(new Date(revisao.item.scheduledFor).toLocaleString('pt-BR', { timeZone: fuso }))}`}
          </p>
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
                className="rounded border border-neutral-400 px-3 py-1"
                onClick={() => void salvarEtapas()}
              >
                {textos.salvarEtapas}
              </button>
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
            {formularios.map((linha) => (
              <FormularioDaRede
                // Texto que muda no motor (LLM que terminou depois) recria o formulário:
                // ninguém aprova o que não está na tela (R12-43).
                key={`${versao}-${linha.network}-${JSON.stringify([linha.title, linha.description, linha.hashtags, linha.tags])}`}
                linha={linha}
                onSalvar={(edicao) => salvar(linha.network, edicao)}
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
                onChange={(evento) => setHorarioLocal(evento.target.value)}
              />
              <p className="text-sm">{textos.agendamentoAjuda}</p>
              {sugestaoDePico && <p className="text-sm">{sugestaoDePico}</p>}
            </div>
            {revisao.item.state === 'aprovado' && (revisao.redesAAgendar ?? []).length > 0 && (
              <div className="space-y-1">
                <p className="text-sm">
                  {textos.faltantesAjuda((revisao.redesAAgendar ?? []).map(rotuloDaRede))}
                </p>
                <button
                  type="button"
                  className="rounded border border-neutral-400 px-3 py-1 disabled:opacity-50"
                  disabled={horarioParaUtc(horarioLocal, fuso) === null || agendandoFaltantes}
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
                  !podeAprovar(revisao.item.state, horarioLocal, fuso)
                }
                onClick={() => void aprovar()}
              >
                {textos.aprovar}
              </button>
              <button
                type="button"
                className="rounded border border-neutral-400 px-3 py-1 disabled:opacity-50"
                disabled={decidindo || revisao.item.state === 'descartado'}
                onClick={() => void descartar()}
              >
                {textos.descartar}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

function FormularioDaRede({
  linha,
  onSalvar,
}: {
  linha: MetadadosDaRede
  onSalvar: (edicao: EdicaoDeMetadados) => Promise<void>
}) {
  const textos = TEXTOS.revisao
  const [titulo, setTitulo] = useState(linha.title)
  const [descricao, setDescricao] = useState(linha.description)
  const [hashtags, setHashtags] = useState(textoDaLista(linha.hashtags))
  const [tags, setTags] = useState(textoDaLista(linha.tags))
  const [salvando, setSalvando] = useState(false)

  const edicao = edicaoDoFormulario(titulo, descricao, hashtags, tags)
  const contadores = contadoresDaRede(edicao, linha.limits)
  const excedido = Object.values(contadores).some((c: Contador) => c.excedido)
  const rotulo = rotuloDaRede(linha.network)

  async function salvar(): Promise<void> {
    setSalvando(true)
    try {
      await onSalvar(edicao)
    } finally {
      setSalvando(false)
    }
  }

  return (
    <fieldset className="space-y-3 rounded-lg border border-neutral-400 p-3">
      <legend className="px-1 font-medium">{rotulo}</legend>
      {linha.adjusted && <p className="text-sm">{textos.ajustado}</p>}
      <ContadorDeCampo
        id={`titulo-${linha.network}`}
        rotulo={textos.tituloCampo}
        valor={titulo}
        onMudar={setTitulo}
        contador={contadores.titulo}
        multilinha={false}
      />
      <ContadorDeCampo
        id={`descricao-${linha.network}`}
        rotulo={textos.descricaoCampo}
        valor={descricao}
        onMudar={setDescricao}
        contador={contadores.descricao}
        multilinha
      />
      <label className="block space-y-1">
        <span className="text-sm">{textos.hashtagsCampo}</span>
        <input
          className="w-full rounded border border-neutral-400 p-2"
          value={hashtags}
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
        disabled={excedido || salvando || titulo.trim() === ''}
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
}: {
  id: string
  rotulo: string
  valor: string
  onMudar: (valor: string) => void
  contador: Contador
  multilinha: boolean
}) {
  const classeCampo = 'w-full rounded border border-neutral-400 p-2'
  const campo = multilinha ? (
    <textarea
      id={id}
      className={classeCampo}
      rows={4}
      value={valor}
      onChange={(evento) => onMudar(evento.target.value)}
    />
  ) : (
    <input
      id={id}
      className={classeCampo}
      value={valor}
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
