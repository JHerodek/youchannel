import { type FormEvent, useState } from 'react'
import {
  type Compromisso,
  TIPOS_DE_COMPROMISSO,
  type TipoDeCompromisso,
} from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { horarioLocal } from '../calendar/calendarioLogica'
import { diaSeguinte, instanteDoFuso, periodoDoCompromisso } from './compromissosLogica'

const LEMBRETES = ['', '15', '30', '60', '1440']

export interface CompromissoFormProps {
  dia: string
  fuso: string
  /** Presente: o formulário edita este compromisso em vez de criar outro. */
  compromisso?: Compromisso
  onSalvo: (compromisso: Compromisso) => void
  onFechar: () => void
}

/** Formulário de compromisso (RF-30): tipo, título, dia inteiro ou horário, local, link, notas e lembrete. */
export function CompromissoForm({
  dia,
  fuso,
  compromisso,
  onSalvo,
  onFechar,
}: CompromissoFormProps) {
  // Os horários são lidos e gravados no fuso de quando o formulário abriu: trocar o fuso das
  // Configurações com ele aberto não desloca o que está nos campos (RN-09).
  const [fusoDaAbertura] = useState(fuso)
  const periodo = compromisso ? periodoDoCompromisso(compromisso, fusoDaAbertura) : null
  const comHorario = compromisso && !compromisso.allDay ? compromisso : null
  const [tipo, setTipo] = useState<TipoDeCompromisso>(compromisso?.kind ?? 'gravacao')
  const [titulo, setTitulo] = useState(compromisso?.title ?? '')
  const [diaInteiro, setDiaInteiro] = useState(compromisso?.allDay ?? false)
  // Só a edição muda o dia; na criação ele é o dia clicado no calendário.
  const [datas, setDatas] = useState(periodo)
  const [inicio, setInicio] = useState(
    comHorario ? horarioLocal(comHorario.startsAt, fusoDaAbertura) : '09:00',
  )
  const [fim, setFim] = useState(
    comHorario ? horarioLocal(comHorario.endsAt, fusoDaAbertura) : '10:00',
  )
  const [local, setLocal] = useState(compromisso?.location ?? '')
  const [link, setLink] = useState(compromisso?.link ?? '')
  const [notas, setNotas] = useState(compromisso?.notes ?? '')
  const [lembrete, setLembrete] = useState(String(compromisso?.reminderMinutes ?? ''))
  const [erro, setErro] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  // Um lembrete fora da lista (vindo de fora do formulário) não pode sumir ao editar.
  const lembretes = LEMBRETES.includes(lembrete) ? LEMBRETES : [...LEMBRETES, lembrete]

  /** Mudar o dia inicial leva o final junto, mantendo a duração em dias. */
  function mudarDataInicial(novo: string): void {
    if (!novo || !datas) return
    const passo = Date.parse(novo) - Date.parse(datas.inicio)
    const final = new Date(Date.parse(datas.fim) + passo).toISOString().slice(0, 10)
    setDatas({ inicio: novo, fim: final })
  }

  async function salvar(evento: FormEvent<HTMLFormElement>): Promise<void> {
    evento.preventDefault()
    if (titulo.trim() === '') {
      setErro(TEXTOS.compromissos.erroTitulo)
      return
    }
    // Hora apagada ou incompleta chega como '' e não tem instante (R13-11).
    if (!diaInteiro && (!inicio || !fim)) {
      setErro(TEXTOS.compromissos.erroHorario)
      return
    }
    const { inicio: diaInicial, fim: diaFinal } = datas ?? { inicio: dia, fim: dia }
    // Dia inteiro é data civil: vale a meia-noite do fuso atual, o mesmo que o motor regrava.
    const startsAt = diaInteiro
      ? instanteDoFuso(diaInicial, '00:00', fuso)
      : instanteDoFuso(diaInicial, inicio, fusoDaAbertura)
    const endsAt = diaInteiro
      ? instanteDoFuso(diaSeguinte(diaFinal), '00:00', fuso)
      : instanteDoFuso(diaFinal, fim, fusoDaAbertura)
    if (Date.parse(endsAt) <= Date.parse(startsAt)) {
      setErro(TEXTOS.compromissos.erroFim)
      return
    }
    setEnviando(true)
    setErro(null)
    try {
      const dados = {
        kind: tipo,
        title: titulo.trim(),
        allDay: diaInteiro,
        startsAt,
        endsAt,
        location: local.trim() || null,
        link: link.trim() || null,
        notes: notas.trim() || null,
        reminderMinutes: lembrete === '' ? null : Number(lembrete),
      }
      const salvo = compromisso
        ? await window.youchannel.atualizarCompromisso(compromisso.id, dados)
        : await window.youchannel.criarCompromisso(dados)
      onSalvo(salvo)
    } catch {
      setErro(TEXTOS.compromissos.erroSalvar)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <form
      aria-labelledby="titulo-formulario-compromisso"
      onSubmit={(e) => void salvar(e)}
      className="space-y-2 rounded border border-neutral-400 p-3 text-sm"
    >
      <h3 id="titulo-formulario-compromisso" className="font-semibold">
        {compromisso ? TEXTOS.compromissos.tituloEdicao : TEXTOS.compromissos.diaDoFormulario(dia)}
      </h3>
      {erro && <p role="alert">{erro}</p>}
      <div className="flex flex-wrap gap-3">
        <label>
          {TEXTOS.compromissos.tipo}{' '}
          <select
            value={tipo}
            onChange={(e) => setTipo(e.target.value as TipoDeCompromisso)}
            className="rounded border border-neutral-300 px-2 py-1"
          >
            {TIPOS_DE_COMPROMISSO.map((t) => (
              <option key={t} value={t}>
                {TEXTOS.compromissos.tipos[t]}
              </option>
            ))}
          </select>
        </label>
        <label className="flex-1">
          {TEXTOS.compromissos.campoTitulo}{' '}
          <input
            value={titulo}
            onChange={(e) => setTitulo(e.target.value)}
            className="w-full rounded border border-neutral-300 px-2 py-1"
          />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <label>
          <input
            type="checkbox"
            checked={diaInteiro}
            onChange={(e) => setDiaInteiro(e.target.checked)}
          />{' '}
          {TEXTOS.compromissos.diaInteiro}
        </label>
        {datas && (
          <>
            <label>
              {TEXTOS.compromissos.data}{' '}
              <input
                type="date"
                value={datas.inicio}
                onChange={(e) => mudarDataInicial(e.target.value)}
                className="rounded border border-neutral-300 px-2 py-1"
              />
            </label>
            <label>
              {TEXTOS.compromissos.dataFinal}{' '}
              <input
                type="date"
                value={datas.fim}
                onChange={(e) => {
                  if (e.target.value) setDatas({ ...datas, fim: e.target.value })
                }}
                className="rounded border border-neutral-300 px-2 py-1"
              />
            </label>
          </>
        )}
        <label>
          {TEXTOS.compromissos.inicio}{' '}
          <input
            type="time"
            value={inicio}
            disabled={diaInteiro}
            onChange={(e) => setInicio(e.target.value)}
            className="rounded border border-neutral-300 px-2 py-1"
          />
        </label>
        <label>
          {TEXTOS.compromissos.fim}{' '}
          <input
            type="time"
            value={fim}
            disabled={diaInteiro}
            onChange={(e) => setFim(e.target.value)}
            className="rounded border border-neutral-300 px-2 py-1"
          />
        </label>
      </div>
      <div className="flex flex-wrap gap-3">
        <label className="flex-1">
          {TEXTOS.compromissos.local}{' '}
          <input
            value={local}
            onChange={(e) => setLocal(e.target.value)}
            className="w-full rounded border border-neutral-300 px-2 py-1"
          />
        </label>
        <label className="flex-1">
          {TEXTOS.compromissos.link}{' '}
          <input
            type="url"
            value={link}
            onChange={(e) => setLink(e.target.value)}
            className="w-full rounded border border-neutral-300 px-2 py-1"
          />
        </label>
      </div>
      <label className="block">
        {TEXTOS.compromissos.notas}{' '}
        <textarea
          value={notas}
          onChange={(e) => setNotas(e.target.value)}
          className="w-full rounded border border-neutral-300 px-2 py-1"
        />
      </label>
      <label>
        {TEXTOS.compromissos.lembrete}{' '}
        <select
          value={lembrete}
          onChange={(e) => setLembrete(e.target.value)}
          className="rounded border border-neutral-300 px-2 py-1"
        >
          {lembretes.map((valor) => (
            <option key={valor || 'nenhum'} value={valor}>
              {valor === ''
                ? TEXTOS.compromissos.semLembrete
                : (TEXTOS.compromissos.lembretes[valor] ??
                  TEXTOS.compromissos.lembreteEmMinutos(valor))}
            </option>
          ))}
        </select>
      </label>
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={enviando}
          className="rounded border border-neutral-300 px-3 py-1"
        >
          {TEXTOS.compromissos.salvar}
        </button>
        <button
          type="button"
          onClick={onFechar}
          className="rounded border border-neutral-300 px-3 py-1"
        >
          {TEXTOS.compromissos.fechar}
        </button>
      </div>
    </form>
  )
}
