import { useEffect, useState } from 'react'
import type { EngineStatus } from '../../shared/ipc'
import logoClaro from '../../../resources/brand/logo-fundo-claro.webp'
import logoEscuro from '../../../resources/brand/logo-fundo-escuro.webp'
import { TEXTOS } from './lib/strings'
import { useTemaEscuro } from './hooks/useTemaEscuro'
import { ImportPage } from './features/import/ImportPage'
import { QueuePage } from './features/queue/QueuePage'
import { ReviewPage } from './features/review/ReviewPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { SobrePanel } from './features/settings/SobrePanel'
import { ContasPanel } from './features/accounts/ContasPanel'
import { AgendaGooglePanel } from './features/accounts/AgendaGooglePanel'
import { CalendarioPage } from './features/calendar/CalendarioPage'
import { ComentariosPage } from './features/comments/ComentariosPage'
import { MetricsPage } from './features/metrics/MetricsPage'
import { RegraDeCrosspostPanel } from './features/settings/RegraDeCrosspostPanel'
import { SugestoesDePicoPanel } from './features/settings/SugestoesDePicoPanel'
import { TabelaDePicoPanel } from './features/settings/TabelaDePicoPanel'

const TEXTO_DO_MOTOR: Record<EngineStatus['state'], string> = {
  starting: TEXTOS.motorIniciando,
  ready: TEXTOS.motorPronto,
  failed: TEXTOS.motorFalhou,
}

export function App() {
  const [versao, setVersao] = useState<string | null>(null)
  const [falhou, setFalhou] = useState(false)
  const [motor, setMotor] = useState<EngineStatus>({ state: 'starting' })
  const [erroLogs, setErroLogs] = useState(false)
  const temaEscuro = useTemaEscuro()

  useEffect(() => {
    let ativo = true
    window.youchannel
      .getVersion()
      .then((resultado) => {
        if (ativo) setVersao(resultado.version)
      })
      .catch(() => {
        if (ativo) setFalhou(true)
      })
    window.youchannel
      .getEngineStatus()
      .then((status) => {
        if (ativo) setMotor(status)
      })
      .catch(() => {
        if (ativo) setMotor({ state: 'failed' })
      })
    const cancelar = window.youchannel.onEngineStatusChanged((status) => {
      if (ativo) setMotor(status)
    })
    return () => {
      ativo = false
      cancelar()
    }
  }, [])

  function abrirLogs() {
    setErroLogs(false)
    window.youchannel.openLogsFolder().catch(() => setErroLogs(true))
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-2 p-8">
      <img
        src={temaEscuro ? logoEscuro : logoClaro}
        alt={TEXTOS.logoAlt}
        className="mb-4 w-72 max-w-full"
      />
      <h1 className="text-2xl font-semibold">{TEXTOS.titulo}</h1>
      {versao !== null && <p className="text-sm text-neutral-500">{TEXTOS.versao(versao)}</p>}
      {falhou && <p className="text-sm text-red-600">{TEXTOS.erroVersao}</p>}
      <button
        type="button"
        onClick={abrirLogs}
        className="mt-4 rounded border border-neutral-300 px-3 py-1 text-sm"
      >
        {TEXTOS.abrirPastaDeLogs}
      </button>
      {erroLogs && <p className="text-sm text-red-600">{TEXTOS.erroAbrirPastaDeLogs}</p>}
      <p
        className={motor.state === 'failed' ? 'text-sm text-red-600' : 'text-sm text-neutral-500'}
        role="status"
      >
        {TEXTO_DO_MOTOR[motor.state]}
      </p>
      <ImportPage />
      <QueuePage />
      <ReviewPage />
      <CalendarioPage />
      <ComentariosPage />
      <MetricsPage />
      <ContasPanel />
      <AgendaGooglePanel />
      <SettingsPage />
      <RegraDeCrosspostPanel />
      <TabelaDePicoPanel />
      <SugestoesDePicoPanel />
      <SobrePanel versao={versao} />
    </main>
  )
}
