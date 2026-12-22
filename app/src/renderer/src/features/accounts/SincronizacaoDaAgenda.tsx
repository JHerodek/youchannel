import { useEffect, useState } from 'react'
import { MODOS_DE_SINCRONIZACAO, type ModoDeSincronizacao } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'

/** Intervalo entre novas tentativas enquanto o motor não responde. */
const INTERVALO_DE_LEITURA_MS = 1000

/** Escolha do que sincronizar com o Google Agenda (RF-31). A mesma escolha aparece em Contas e Configurações. */
export function SincronizacaoDaAgenda() {
  // `null` enquanto o motor não respondeu: a tela não supõe um padrão.
  const [modo, setModo] = useState<ModoDeSincronizacao | null>(null)
  const [falhouLeitura, setFalhouLeitura] = useState(false)
  const [tentativa, setTentativa] = useState(0)
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const ler = async (): Promise<void> => {
      try {
        const estado = await window.youchannel.statusAgendaGoogle()
        if (!ativo) return
        setModo(estado.sync)
        setFalhouLeitura(false)
      } catch {
        if (!ativo) return
        setFalhouLeitura(true)
        timer = setTimeout(() => void ler(), INTERVALO_DE_LEITURA_MS)
      }
    }
    void ler()
    return () => {
      ativo = false
      clearTimeout(timer)
    }
  }, [tentativa])

  function tentarDeNovo(): void {
    setFalhouLeitura(false)
    setTentativa((atual) => atual + 1)
  }

  async function escolher(novo: ModoDeSincronizacao): Promise<void> {
    const anterior = modo
    setModo(novo)
    setErro(null)
    try {
      const estado = await window.youchannel.definirSincronizacaoAgenda(novo)
      setModo(estado.sync)
    } catch {
      setModo(anterior)
      setErro(TEXTOS.agendaGoogle.erroSincronizar)
    }
  }

  return (
    <div className="space-y-1 text-sm">
      <label>
        {TEXTOS.agendaGoogle.sincronizar}{' '}
        <select
          value={modo ?? ''}
          disabled={modo === null}
          onChange={(e) => void escolher(e.target.value as ModoDeSincronizacao)}
          className="rounded border border-neutral-300 px-2 py-1"
        >
          {modo === null && <option value="">{TEXTOS.agendaGoogle.carregandoSincronizacao}</option>}
          {MODOS_DE_SINCRONIZACAO.map((m) => (
            <option key={m} value={m}>
              {TEXTOS.agendaGoogle.opcoesDeSincronizacao[m]}
            </option>
          ))}
        </select>
      </label>
      {falhouLeitura && (
        <div className="space-x-2">
          <span role="status">{TEXTOS.agendaGoogle.erroLerSincronizacao}</span>
          <button
            type="button"
            onClick={tentarDeNovo}
            className="rounded border border-neutral-300 px-3 py-1"
          >
            {TEXTOS.agendaGoogle.tentarDeNovo}
          </button>
        </div>
      )}
      {erro && <p role="alert">{erro}</p>}
    </div>
  )
}
