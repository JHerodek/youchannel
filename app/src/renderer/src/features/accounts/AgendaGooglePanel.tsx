import { useEffect, useState } from 'react'
import type { AgendaGoogle } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { SincronizacaoDaAgenda } from './SincronizacaoDaAgenda'

/** Conexão do Google Agenda (RF-31): cria a agenda "YouChannel" pelo botão, sem escolher nada ainda. */
export function AgendaGooglePanel() {
  const [agenda, setAgenda] = useState<AgendaGoogle | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  useEffect(() => {
    let ativo = true
    void (async () => {
      try {
        const estado = await window.youchannel.statusAgendaGoogle()
        if (ativo) setAgenda(estado)
      } catch {
        if (ativo) setAgenda(null)
      }
    })()
    return () => {
      ativo = false
    }
  }, [])

  async function conectar(): Promise<void> {
    setOcupado(true)
    setErro(null)
    try {
      setAgenda(await window.youchannel.conectarAgendaGoogle())
    } catch {
      setErro(TEXTOS.agendaGoogle.erroConectar)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section aria-labelledby="titulo-agenda-google" className="space-y-2 text-sm">
      <h3 id="titulo-agenda-google" className="font-semibold">
        {TEXTOS.agendaGoogle.titulo}
      </h3>
      {erro && <p role="alert">{erro}</p>}
      {agenda?.connected ? (
        <p>{TEXTOS.agendaGoogle.conectada(agenda.name)}</p>
      ) : (
        <button
          type="button"
          disabled={ocupado}
          onClick={() => void conectar()}
          className="rounded border border-neutral-300 px-3 py-1"
        >
          {TEXTOS.agendaGoogle.conectar}
        </button>
      )}
      <SincronizacaoDaAgenda />
    </section>
  )
}
