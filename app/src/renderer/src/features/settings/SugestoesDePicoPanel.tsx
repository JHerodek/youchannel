import { useCallback, useState } from 'react'
import type { SugestaoDePico } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { useLeituraPeriodica } from '../../hooks/useLeituraPeriodica'
import { ErroDeLeitura } from '../shared/ErroDeLeitura'
import { EVENTO_PICOS_MUDARAM } from './eventoDePicos'

/** Sugestões de ajuste dos horários de pico (RF-28). Nada muda sem o aceite do usuário. */
export function SugestoesDePicoPanel() {
  const ler = useCallback(async () => (await window.youchannel.listarSugestoesPico()).items, [])
  const { dados: itens, falhou, tentarDeNovo, alterar } = useLeituraPeriodica<SugestaoDePico[]>(ler)
  const [erro, setErro] = useState<string | null>(null)

  async function decidir(sugestao: SugestaoDePico, aceitar: boolean): Promise<void> {
    setErro(null)
    try {
      await window.youchannel.decidirSugestaoPico(sugestao.id, aceitar)
      alterar((atual) => atual.filter((linha) => linha.id !== sugestao.id))
      if (aceitar) window.dispatchEvent(new Event(EVENTO_PICOS_MUDARAM))
    } catch {
      setErro(TEXTOS.sugestoesPico.erroDecisao)
    }
  }

  return (
    <section aria-labelledby="titulo-sugestoes-pico" className="w-full max-w-xl space-y-3">
      <h2 id="titulo-sugestoes-pico" className="text-xl font-semibold">
        {TEXTOS.sugestoesPico.titulo}
      </h2>
      <p className="text-sm text-neutral-500">{TEXTOS.sugestoesPico.aviso}</p>
      {erro && <p role="alert">{erro}</p>}
      {falhou && (
        <ErroDeLeitura mensagem={TEXTOS.sugestoesPico.erroLista} aoTentarDeNovo={tentarDeNovo} />
      )}
      {itens !== null && itens.length === 0 && <p>{TEXTOS.sugestoesPico.vazio}</p>}
      {itens !== null && itens.length > 0 && (
        <ul className="space-y-3">
          {itens.map((sugestao) => (
            <li key={sugestao.id} className="space-y-2 rounded-lg border border-neutral-400 p-3">
              <p className="font-medium">
                {TEXTOS.sugestoesPico.horario(sugestao.dia, sugestao.hora)}
              </p>
              <p className="text-sm text-neutral-500">
                {TEXTOS.sugestoesPico.motivo(
                  Math.round(sugestao.mediaSlot),
                  Math.round(sugestao.mediaCanal),
                  sugestao.amostras,
                )}
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => void decidir(sugestao, true)}
                  className="rounded border border-neutral-300 px-3 py-1 text-sm"
                >
                  {TEXTOS.sugestoesPico.aceitar}
                </button>
                <button
                  type="button"
                  onClick={() => void decidir(sugestao, false)}
                  className="rounded border border-neutral-300 px-3 py-1 text-sm"
                >
                  {TEXTOS.sugestoesPico.recusar}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
