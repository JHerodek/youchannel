import { useEffect, useState } from 'react'
import { MODOS_DE_SINCRONIZACAO, type ModoDeSincronizacao } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'

/** Escolha do que sincronizar com o Google Agenda (RF-31). A mesma escolha aparece em Contas e Configurações. */
export function SincronizacaoDaAgenda() {
  const [modo, setModo] = useState<ModoDeSincronizacao>('tudo')
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    let ativo = true
    void (async () => {
      try {
        const estado = await window.youchannel.statusAgendaGoogle()
        if (ativo) setModo(estado.sync)
      } catch {
        // Sem motor, a tela mostra o padrão até a próxima tentativa.
      }
    })()
    return () => {
      ativo = false
    }
  }, [])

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
          value={modo}
          onChange={(e) => void escolher(e.target.value as ModoDeSincronizacao)}
          className="rounded border border-neutral-300 px-2 py-1"
        >
          {MODOS_DE_SINCRONIZACAO.map((m) => (
            <option key={m} value={m}>
              {TEXTOS.agendaGoogle.opcoesDeSincronizacao[m]}
            </option>
          ))}
        </select>
      </label>
      {erro && <p role="alert">{erro}</p>}
    </div>
  )
}
