import { type FormEvent, useState } from 'react'
import {
  type Compromisso,
  TIPOS_DE_COMPROMISSO,
  type TipoDeCompromisso,
} from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { diaSeguinte, instanteDoFuso } from './compromissosLogica'

const LEMBRETES = ['', '15', '30', '60', '1440'] as const

export interface CompromissoFormProps {
  dia: string
  fuso: string
  onSalvo: (compromisso: Compromisso) => void
  onFechar: () => void
}

/** Formulário de compromisso (RF-30): tipo, título, dia inteiro ou horário, local, link, notas e lembrete. */
export function CompromissoForm({ dia, fuso, onSalvo, onFechar }: CompromissoFormProps) {
  const [tipo, setTipo] = useState<TipoDeCompromisso>('gravacao')
  const [titulo, setTitulo] = useState('')
  const [diaInteiro, setDiaInteiro] = useState(false)
  const [inicio, setInicio] = useState('09:00')
  const [fim, setFim] = useState('10:00')
  const [local, setLocal] = useState('')
  const [link, setLink] = useState('')
  const [notas, setNotas] = useState('')
  const [lembrete, setLembrete] = useState<(typeof LEMBRETES)[number]>('')
  const [erro, setErro] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  async function salvar(evento: FormEvent<HTMLFormElement>): Promise<void> {
    evento.preventDefault()
    if (titulo.trim() === '') {
      setErro(TEXTOS.compromissos.erroTitulo)
      return
    }
    const startsAt = diaInteiro
      ? instanteDoFuso(dia, '00:00', fuso)
      : instanteDoFuso(dia, inicio, fuso)
    const endsAt = diaInteiro
      ? instanteDoFuso(diaSeguinte(dia), '00:00', fuso)
      : instanteDoFuso(dia, fim, fuso)
    if (Date.parse(endsAt) <= Date.parse(startsAt)) {
      setErro(TEXTOS.compromissos.erroFim)
      return
    }
    setEnviando(true)
    setErro(null)
    try {
      const criado = await window.youchannel.criarCompromisso({
        kind: tipo,
        title: titulo.trim(),
        allDay: diaInteiro,
        startsAt,
        endsAt,
        location: local.trim() || null,
        link: link.trim() || null,
        notes: notas.trim() || null,
        reminderMinutes: lembrete === '' ? null : Number(lembrete),
      })
      onSalvo(criado)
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
        {TEXTOS.compromissos.diaDoFormulario(dia)}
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
          onChange={(e) => setLembrete(e.target.value as (typeof LEMBRETES)[number])}
          className="rounded border border-neutral-300 px-2 py-1"
        >
          {LEMBRETES.map((valor) => (
            <option key={valor || 'nenhum'} value={valor}>
              {valor === ''
                ? TEXTOS.compromissos.semLembrete
                : TEXTOS.compromissos.lembretes[valor]}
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
