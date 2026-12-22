import { useCallback, useEffect, useState } from 'react'
import { useFusoDasConfiguracoes } from '../../hooks/useFusoDasConfiguracoes'
import { useLeituraPeriodica } from '../../hooks/useLeituraPeriodica'
import { TEXTOS } from '../../lib/strings'
import { chaveDoDia, horarioLocal } from '../calendar/calendarioLogica'
import { ErroDeLeitura } from '../shared/ErroDeLeitura'
import { SincronizacaoDaAgenda } from './SincronizacaoDaAgenda'

/** Conexão do Google Agenda (RF-31): cria a agenda "YouChannel" pelo botão, sem escolher nada ainda. */
export function AgendaGooglePanel() {
  const ler = useCallback(() => window.youchannel.statusAgendaGoogle(), [])
  const { dados: agenda, falhou, tentarDeNovo, alterar } = useLeituraPeriodica(ler)
  const [erro, setErro] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const fuso = useFusoDasConfiguracoes()

  // A agenda apagada é detectada em segundo plano: relê ao voltar para a janela.
  useEffect(() => {
    window.addEventListener('focus', tentarDeNovo)
    return () => window.removeEventListener('focus', tentarDeNovo)
  }, [tentarDeNovo])

  // Há um ID gravado mas a agenda não responde: ela foi apagada no Google.
  const ausente = agenda !== null && !agenda.connected && agenda.calendarId !== null
  const requerAcao = agenda?.requiresAction === true

  function rotuloDoBotao(): string {
    if (ausente) return TEXTOS.agendaGoogle.recriar
    return requerAcao ? TEXTOS.agendaGoogle.reconectar : TEXTOS.agendaGoogle.conectar
  }

  /** Data do último ciclo no fuso do usuário (RN-09); null enquanto o fuso não foi lido. */
  function ultimoCiclo(iso: string | undefined): string | null {
    if (iso === undefined) return TEXTOS.agendaGoogle.nuncaSincronizada
    if (fuso === null) return null
    const [ano, mes, dia] = chaveDoDia(new Date(iso), fuso).split('-')
    return `${dia}/${mes}/${ano} ${horarioLocal(iso, fuso)}`
  }
  const quando = agenda === null ? null : ultimoCiclo(agenda.lastSyncAt)

  async function conectar(): Promise<void> {
    setOcupado(true)
    setErro(null)
    try {
      const conectada = await window.youchannel.conectarAgendaGoogle()
      alterar(() => conectada)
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
      {falhou && (
        <ErroDeLeitura mensagem={TEXTOS.agendaGoogle.erroLer} aoTentarDeNovo={tentarDeNovo} />
      )}
      {erro && <p role="alert">{erro}</p>}
      {agenda === null && !falhou && <p>{TEXTOS.agendaGoogle.carregando}</p>}
      {ausente && <p>{TEXTOS.agendaGoogle.ausente(agenda.name)}</p>}
      {requerAcao && <p>{TEXTOS.agendaGoogle.requerAcao}</p>}
      {agenda !== null &&
        (agenda.connected && !requerAcao ? (
          <p>{TEXTOS.agendaGoogle.conectada(agenda.name)}</p>
        ) : (
          <button
            type="button"
            disabled={ocupado}
            onClick={() => void conectar()}
            className="rounded border border-neutral-300 px-3 py-1"
          >
            {rotuloDoBotao()}
          </button>
        ))}
      {quando !== null && <p>{TEXTOS.agendaGoogle.ultimoCiclo(quando)}</p>}
      {agenda?.recurring && agenda.recurring.length > 0 && (
        <p>{TEXTOS.agendaGoogle.recorrentes(agenda.recurring.join(', '))}</p>
      )}
      <SincronizacaoDaAgenda />
    </section>
  )
}
