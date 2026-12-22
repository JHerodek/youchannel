import { useEffect, useRef, useState } from 'react'
import {
  type Compromisso,
  type PublicacaoResumo,
  TIPOS_DE_COMPROMISSO,
  type TipoDeCompromisso,
} from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { CompromissoForm } from '../appointments/CompromissoForm'
import { compromissosDoDia } from '../appointments/compromissosLogica'
import { INTERVALO_FILA_MS } from '../queue/QueuePage'
import { motivoDoMotor } from '../review/revisaoLogica'
import { HistoricoDaPublicacao } from './HistoricoDaPublicacao'
import {
  agruparPorDia,
  chaveDoDia,
  type DataCivil,
  deslocaAncora,
  filtrar,
  type FiltrosDaLista,
  gradeDoCalendario,
  horarioLocal,
  type ModoDoCalendario,
  podeCancelar,
  podeReagendar,
  reagendaParaDia,
  rotuloDaRede,
  rotuloDoEstadoDaPublicacao,
} from './calendarioLogica'

const FUSO_PADRAO = 'America/Sao_Paulo'
const MODOS: ModoDoCalendario[] = ['semana', 'mes', 'lista']

/** R10-16: o vídeo está no YouTube com o horário antigo; só o usuário pode ajustar. */
function AvisoDeHorarioAntigo({
  publicacao,
  fuso,
}: {
  publicacao: PublicacaoResumo
  fuso: string
}) {
  const antigo = publicacao.stalePublishAt
  if (!antigo) return null
  return (
    <p className="w-full text-amber-700">
      {TEXTOS.calendario.avisoHorarioAntigo(
        `${chaveDoDia(new Date(antigo), fuso)} ${horarioLocal(antigo, fuso)}`,
      )}
    </p>
  )
}

/** R12-4: o vídeo está no YouTube com a visibilidade antiga; só o usuário pode ajustar. */
function AvisoDeVisibilidadeAntiga({ publicacao }: { publicacao: PublicacaoResumo }) {
  const antiga = publicacao.staleVisibility
  if (!antiga) return null
  return (
    <p className="w-full text-amber-700">
      {TEXTOS.calendario.avisoVisibilidadeAntiga(TEXTOS.configuracoes.visibilidades[antiga])}
    </p>
  )
}

/** R12-36: a rede ficou com o texto antigo do vídeo; só o usuário pode ajustar. */
function AvisoDeTextoAntigo({ publicacao }: { publicacao: PublicacaoResumo }) {
  if (!publicacao.staleText) return null
  return (
    <p className="w-full text-amber-700">
      {TEXTOS.calendario.avisoTextoAntigo(rotuloDaRede(publicacao.network))}
    </p>
  )
}

/** Calendário (semana e mês) e Lista de publicações, com reagendar e cancelar (RF-13). */
export function CalendarioPage() {
  const [publicacoes, setPublicacoes] = useState<PublicacaoResumo[] | null>(null)
  const [fuso, setFuso] = useState(FUSO_PADRAO)
  const [ancora, setAncora] = useState<DataCivil | null>(null)
  const [modo, setModo] = useState<ModoDoCalendario>('semana')
  const [filtros, setFiltros] = useState<FiltrosDaLista>({ rede: '', estado: '' })
  const [arrastando, setArrastando] = useState<number | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  // Separado do erro de ação: a consulta periódica não pode apagar o motivo de uma recusa (R11-7).
  const [erroDaLista, setErroDaLista] = useState<string | null>(null)
  const [historicoAberto, setHistoricoAberto] = useState<number | null>(null)
  const [compromissos, setCompromissos] = useState<Compromisso[]>([])
  const [tipoCompromisso, setTipoCompromisso] = useState<TipoDeCompromisso | ''>('')
  const [formDia, setFormDia] = useState<DataCivil | null>(null)
  const [emEdicao, setEmEdicao] = useState<Compromisso | null>(null)
  const [cancelando, setCancelando] = useState<number | null>(null)
  // Muda a cada alteração feita aqui: a resposta de uma consulta iniciada antes é descartada.
  const versaoLocal = useRef(0)

  useEffect(() => {
    // Consulta periódica, como a tela Fila: o que muda fora daqui (aprovar, cancelar, publicar)
    // aparece sem recarregar a janela; também cobre o motor ainda não pronto (RF-13).
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const carregar = async (): Promise<void> => {
      try {
        const versaoDaLista = versaoLocal.current
        const [configuracoes, lista] = await Promise.all([
          window.youchannel.lerConfiguracoes(),
          window.youchannel.listarPublicacoes(),
        ])
        if (!ativo) return
        const fusoLido = configuracoes.values.timezone || FUSO_PADRAO
        setFuso(fusoLido)
        setAncora((atual) => atual ?? chaveDoDia(new Date(), fusoLido))
        if (versaoDaLista === versaoLocal.current) setPublicacoes(lista.items)
        setErroDaLista(null)
        // Compromissos são secundários: falha aqui não esconde o calendário de publicações (RF-30).
        try {
          const versaoDosCompromissos = versaoLocal.current
          const compromissosLidos = await window.youchannel.listarCompromissos()
          if (ativo && versaoDosCompromissos === versaoLocal.current) {
            setCompromissos(compromissosLidos.items)
          }
        } catch {
          // Mantém os últimos lidos; a próxima consulta tenta de novo.
        }
      } catch {
        if (ativo) setErroDaLista(TEXTOS.calendario.erroLista)
      }
      if (ativo) timer = setTimeout(() => void carregar(), INTERVALO_FILA_MS)
    }
    void carregar()
    return () => {
      ativo = false
      clearTimeout(timer)
    }
  }, [])

  async function mover(publicacao: PublicacaoResumo, dia: DataCivil): Promise<void> {
    if (!podeReagendar(publicacao.state)) return
    try {
      const nova = reagendaParaDia(publicacao, dia, fuso)
      const atualizada = await window.youchannel.reagendarPublicacao(publicacao.id, nova)
      versaoLocal.current += 1
      setPublicacoes(
        (atual) => atual?.map((p) => (p.id === atualizada.id ? atualizada : p)) ?? null,
      )
      setErro(null)
    } catch (falha) {
      // R11-7: o motor recusa horário passado com o motivo; a data antiga continua.
      const motivo = motivoDoMotor(falha)
      setErro(
        motivo === null ? TEXTOS.calendario.erroAcao : TEXTOS.calendario.recusadoPeloMotor(motivo),
      )
    }
  }

  async function atualizar(
    acao: (id: number) => Promise<PublicacaoResumo>,
    publicacao: PublicacaoResumo,
  ): Promise<void> {
    try {
      const atualizada = await acao(publicacao.id)
      versaoLocal.current += 1
      setPublicacoes(
        (atual) => atual?.map((p) => (p.id === atualizada.id ? atualizada : p)) ?? null,
      )
      setErro(null)
    } catch {
      setErro(TEXTOS.calendario.erroAcao)
    }
  }

  async function cancelar(publicacao: PublicacaoResumo): Promise<void> {
    try {
      const atualizada = await window.youchannel.cancelarPublicacao(publicacao.id)
      versaoLocal.current += 1
      setPublicacoes(
        (atual) => atual?.map((p) => (p.id === atualizada.id ? atualizada : p)) ?? null,
      )
      setErro(null)
    } catch {
      setErro(TEXTOS.calendario.erroAcao)
    }
  }

  /** R12-45: cancelar em dois passos, no próprio item (RF-30). */
  async function cancelarCompromisso(id: number): Promise<void> {
    setCancelando(null)
    try {
      await window.youchannel.cancelarCompromisso(id)
      versaoLocal.current += 1
      setCompromissos((atual) => atual.filter((c) => c.id !== id))
      setEmEdicao((aberto) => (aberto?.id === id ? null : aberto))
      setErro(null)
    } catch {
      setErro(TEXTOS.compromissos.erroCancelar)
    }
  }

  function soltarEm(dia: DataCivil): void {
    const publicacao = publicacoes?.find((p) => p.id === arrastando)
    setArrastando(null)
    if (!publicacao || publicacao.scheduledFor === null) return
    if (chaveDoDia(new Date(publicacao.scheduledFor), fuso) === dia) return
    void mover(publicacao, dia)
  }

  if (publicacoes === null || ancora === null) {
    return (
      <section aria-labelledby="titulo-calendario" className="w-full max-w-3xl space-y-4">
        <h2 id="titulo-calendario" className="text-xl font-semibold">
          {TEXTOS.calendario.titulo}
        </h2>
        {erroDaLista && <p role="alert">{erroDaLista}</p>}
      </section>
    )
  }

  const porDia = agruparPorDia(publicacoes, fuso)
  const compromissosPorDia = compromissosDoDia(compromissos, fuso, tipoCompromisso)
  const visiveis = filtrar(publicacoes, filtros, fuso)

  return (
    <section aria-labelledby="titulo-calendario" className="w-full max-w-4xl space-y-4">
      <h2 id="titulo-calendario" className="text-xl font-semibold">
        {TEXTOS.calendario.titulo}
      </h2>
      <div className="flex flex-wrap items-center gap-2">
        {MODOS.map((m) => (
          <button
            key={m}
            type="button"
            aria-pressed={modo === m}
            onClick={() => setModo(m)}
            className="rounded border border-neutral-300 px-3 py-1 text-sm aria-pressed:bg-neutral-200"
          >
            {TEXTOS.calendario[m]}
          </button>
        ))}
      </div>
      {erroDaLista && <p role="alert">{erroDaLista}</p>}
      {erro && <p role="alert">{erro}</p>}

      {modo === 'lista' ? (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-3">
            <label className="text-sm">
              {TEXTOS.calendario.filtroRede}{' '}
              <select
                value={filtros.rede}
                onChange={(e) => setFiltros({ ...filtros, rede: e.target.value })}
                className="rounded border border-neutral-300 px-2 py-1"
              >
                <option value="">{TEXTOS.calendario.todas}</option>
                {Object.keys(TEXTOS.calendario.redes).map((rede) => (
                  <option key={rede} value={rede}>
                    {rotuloDaRede(rede)}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              {TEXTOS.calendario.filtroEstado}{' '}
              <select
                value={filtros.estado}
                onChange={(e) => setFiltros({ ...filtros, estado: e.target.value })}
                className="rounded border border-neutral-300 px-2 py-1"
              >
                <option value="">{TEXTOS.calendario.todas}</option>
                {Object.keys(TEXTOS.calendario.estados).map((estado) => (
                  <option key={estado} value={estado}>
                    {rotuloDoEstadoDaPublicacao(estado)}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              {TEXTOS.calendario.filtroDataInicial}{' '}
              <input
                type="date"
                value={filtros.dataInicial ?? ''}
                onChange={(e) => setFiltros({ ...filtros, dataInicial: e.target.value })}
                className="rounded border border-neutral-300 px-2 py-1"
              />
            </label>
            <label className="text-sm">
              {TEXTOS.calendario.filtroDataFinal}{' '}
              <input
                type="date"
                value={filtros.dataFinal ?? ''}
                onChange={(e) => setFiltros({ ...filtros, dataFinal: e.target.value })}
                className="rounded border border-neutral-300 px-2 py-1"
              />
            </label>
          </div>
          {visiveis.length === 0 && (
            <p>
              {publicacoes.length === 0 ? TEXTOS.calendario.vazio : TEXTOS.calendario.vazioFiltro}
            </p>
          )}
          <ul className="space-y-2">
            {visiveis.map((p) => (
              <li
                key={p.id}
                className="flex flex-wrap items-center gap-2 rounded border border-neutral-400 p-2 text-sm"
              >
                <span className="font-medium">{rotuloDaRede(p.network)}</span>
                <span>{p.accountName}</span>
                <span>
                  {p.scheduledFor === null
                    ? '—'
                    : `${chaveDoDia(new Date(p.scheduledFor), fuso)} ${horarioLocal(p.scheduledFor, fuso)}`}
                </span>
                <span>{rotuloDoEstadoDaPublicacao(p.state)}</span>
                <AvisoDeHorarioAntigo publicacao={p} fuso={fuso} />
                <AvisoDeVisibilidadeAntiga publicacao={p} />
                <AvisoDeTextoAntigo publicacao={p} />
                <div className="ml-auto flex gap-2">
                  <button
                    type="button"
                    aria-expanded={historicoAberto === p.id}
                    onClick={() => setHistoricoAberto(historicoAberto === p.id ? null : p.id)}
                    className="rounded border border-neutral-300 px-2 py-0.5"
                  >
                    {historicoAberto === p.id
                      ? TEXTOS.calendario.ocultarHistorico
                      : TEXTOS.calendario.verHistorico}
                  </button>
                  {podeReagendar(p.state) && (
                    <>
                      <button
                        type="button"
                        onClick={() => void atualizar(window.youchannel.publicarAgora, p)}
                        className="rounded border border-neutral-300 px-2 py-0.5"
                      >
                        {TEXTOS.calendario.publicarAgora}
                      </button>
                      <button
                        type="button"
                        onClick={() => void atualizar(window.youchannel.remarcarParaProximoPico, p)}
                        className="rounded border border-neutral-300 px-2 py-0.5"
                      >
                        {TEXTOS.calendario.remarcarProximoPico}
                      </button>
                    </>
                  )}
                  {podeCancelar(p.state) && (
                    <button
                      type="button"
                      onClick={() => void cancelar(p)}
                      className="rounded border border-neutral-300 px-2 py-0.5"
                    >
                      {TEXTOS.calendario.cancelar}
                    </button>
                  )}
                </div>
                {historicoAberto === p.id && (
                  <div className="w-full">
                    <HistoricoDaPublicacao publicacaoId={p.id} fuso={fuso} />
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setAncora(deslocaAncora(modo, ancora, -1))}
              className="rounded border border-neutral-300 px-2 py-1 text-sm"
            >
              {TEXTOS.calendario.anterior}
            </button>
            <button
              type="button"
              onClick={() => setAncora(chaveDoDia(new Date(), fuso))}
              className="rounded border border-neutral-300 px-2 py-1 text-sm"
            >
              {TEXTOS.calendario.hoje}
            </button>
            <button
              type="button"
              onClick={() => setAncora(deslocaAncora(modo, ancora, 1))}
              className="rounded border border-neutral-300 px-2 py-1 text-sm"
            >
              {TEXTOS.calendario.proximo}
            </button>
            <label className="ml-auto text-sm">
              {TEXTOS.compromissos.filtroTipo}{' '}
              <select
                value={tipoCompromisso}
                onChange={(e) => setTipoCompromisso(e.target.value as TipoDeCompromisso | '')}
                className="rounded border border-neutral-300 px-2 py-1"
              >
                <option value="">{TEXTOS.compromissos.todos}</option>
                {TIPOS_DE_COMPROMISSO.map((t) => (
                  <option key={t} value={t}>
                    {TEXTOS.compromissos.tipos[t]}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {formDia !== null && (
            <CompromissoForm
              dia={formDia}
              fuso={fuso}
              onSalvo={(criado) => {
                versaoLocal.current += 1
                setCompromissos((atual) => [...atual, criado])
                setFormDia(null)
              }}
              onFechar={() => setFormDia(null)}
            />
          )}
          {emEdicao !== null && (
            <CompromissoForm
              key={emEdicao.id}
              dia={chaveDoDia(new Date(emEdicao.startsAt), fuso)}
              fuso={fuso}
              compromisso={emEdicao}
              onSalvo={(salvo) => {
                versaoLocal.current += 1
                setCompromissos((atual) => atual.map((c) => (c.id === salvo.id ? salvo : c)))
                setEmEdicao(null)
              }}
              onFechar={() => setEmEdicao(null)}
            />
          )}
          <div className={modo === 'semana' ? 'grid grid-cols-7 gap-2' : 'grid grid-cols-7 gap-1'}>
            {gradeDoCalendario(modo, ancora).map((dia) => (
              <div
                key={dia}
                data-dia={dia}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault()
                  soltarEm(dia)
                }}
                className="min-h-24 space-y-1 rounded border border-neutral-300 p-1"
              >
                <button
                  type="button"
                  aria-label={TEXTOS.compromissos.criarNoDia(dia)}
                  onClick={() => {
                    setEmEdicao(null)
                    setFormDia(dia)
                  }}
                  className="text-xs font-medium text-neutral-500 hover:underline"
                >
                  {dia.slice(8)}
                </button>
                <ul className="space-y-1">
                  {(compromissosPorDia.get(dia) ?? []).map((c) => (
                    <li
                      key={`compromisso-${c.id}`}
                      data-compromisso={c.id}
                      className="rounded border border-sky-300 bg-sky-50 p-1 text-xs"
                    >
                      <div className="flex flex-wrap items-start gap-1">
                        <button
                          type="button"
                          aria-label={TEXTOS.compromissos.editarItem(c.title)}
                          onClick={() => {
                            setFormDia(null)
                            setEmEdicao(c)
                          }}
                          className="min-w-0 flex-1 text-left hover:underline"
                        >
                          {c.allDay
                            ? TEXTOS.compromissos.diaInteiro
                            : horarioLocal(c.startsAt, fuso)}{' '}
                          · {TEXTOS.compromissos.tipos[c.kind]} · {c.title}
                        </button>
                        {cancelando === c.id ? (
                          <>
                            <button
                              type="button"
                              onClick={() => void cancelarCompromisso(c.id)}
                              className="rounded border border-neutral-300 px-1"
                            >
                              {TEXTOS.compromissos.confirmarCancelamento}
                            </button>
                            <button
                              type="button"
                              onClick={() => setCancelando(null)}
                              className="rounded border border-neutral-300 px-1"
                            >
                              {TEXTOS.compromissos.voltar}
                            </button>
                          </>
                        ) : (
                          <button
                            type="button"
                            aria-label={TEXTOS.compromissos.cancelarItem(c.title)}
                            onClick={() => setCancelando(c.id)}
                            className="rounded border border-neutral-300 px-1"
                          >
                            {TEXTOS.compromissos.cancelar}
                          </button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
                <ul className="space-y-1">
                  {(porDia.get(dia) ?? []).map((p) => (
                    <li
                      key={p.id}
                      draggable={podeReagendar(p.state)}
                      onDragStart={() => setArrastando(p.id)}
                      className="space-y-1 rounded bg-neutral-100 p-1 text-xs"
                    >
                      <p>
                        {horarioLocal(p.scheduledFor ?? '', fuso)} · {rotuloDaRede(p.network)} ·{' '}
                        {rotuloDoEstadoDaPublicacao(p.state)}
                      </p>
                      <AvisoDeHorarioAntigo publicacao={p} fuso={fuso} />
                      <AvisoDeVisibilidadeAntiga publicacao={p} />
                      <AvisoDeTextoAntigo publicacao={p} />
                      <label className="block">
                        <span className="sr-only">{TEXTOS.calendario.novaData}</span>
                        <input
                          type="date"
                          aria-label={TEXTOS.calendario.novaData}
                          value={dia}
                          disabled={!podeReagendar(p.state)}
                          onChange={(e) => {
                            if (e.target.value) void mover(p, e.target.value)
                          }}
                          className="w-full rounded border border-neutral-300 px-1"
                        />
                      </label>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}
